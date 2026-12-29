import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "skills", "ai-spending-limits")
SCRIPT = os.path.join(SKILL, "scripts", "changes.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import changes as ship  # noqa: E402

NOW = int(time.time())


class Repo:
    """A throwaway git repo with commits on chosen days."""
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.realpath(self.tmp.name)
        self.git("init", "-q", "-b", "main")

    def git(self, *a, days_ago=0):
        when = f"{NOW - int(days_ago * 86400)} +0000"
        env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_AUTHOR_NAME="A", GIT_COMMITTER_NAME="A",
                   GIT_AUTHOR_EMAIL="a@example.com", GIT_COMMITTER_EMAIL="a@example.com", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(["git", "-C", self.dir, *a], env=env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, msg, files, days_ago):
        for path, text in files.items():
            full = os.path.join(self.dir, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as f:
                f.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", msg, days_ago=days_ago)
        return self.git("rev-parse", "HEAD")

    def run(self, *a, code=0):
        p = subprocess.run([sys.executable, SCRIPT, *a], cwd=self.dir, capture_output=True, text=True)
        if code is not None and p.returncode != code:
            raise AssertionError(f"{a} gave {p.returncode}\n{p.stdout}\n{p.stderr}")
        return p.stdout


def lines(*x):
    return "\n".join(x) + "\n"


class Broken(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def broke(self, days=14):
        ch = ship.history(self.r.dir, "main", 12)
        ship.mark_broken(self.r.dir, ch, days)
        return {c["title"]: (c["broke"] or {}).get("how") for c in ch}

    def test_quick_fix_marks_the_change_that_wrote_the_line(self):
        self.r.commit("start", {"src/a.py": lines("a = 1", "b = 2", "c = 3")}, 100)
        self.r.commit("add tax", {"src/a.py": lines("a = 1", "b = 2", "c = 3", "tax = 2")}, 50)
        self.r.commit("add tip", {"src/b.py": lines("tip = 1")}, 49)
        self.r.commit("fix: wrong tax", {"src/a.py": lines("a = 1", "b = 2", "c = 3", "tax = 0.2")}, 47)
        self.assertEqual(self.broke(), {"start": None, "add tax": "fixed", "add tip": None, "fix: wrong tax": None})

    def test_late_fix_and_typo_fix_dont_count(self):
        self.r.commit("start", {"src/a.py": lines("a = 1")}, 100)
        self.r.commit("add x", {"src/a.py": lines("a = 1", "x = 1")}, 90)
        self.r.commit("fix: x", {"src/a.py": lines("a = 1", "x = 2")}, 50)
        self.r.commit("add y", {"src/y.py": lines("y = 1")}, 40)
        self.r.commit("fix typo", {"src/y.py": lines("y = 3")}, 39)
        self.assertEqual({v for v in self.broke().values()}, {None})

    def test_revert_by_sha_and_by_title(self):
        self.r.commit("start", {"src/a.py": "1\n"}, 100)
        sha = self.r.commit("new login", {"src/a.py": "2\n"}, 60)
        self.r.commit("undo it", {"src/a.py": "1\n"}, 59)
        self.r.git("commit", "-q", "--allow-empty", "-m", f"Back out\n\nThis reverts commit {sha}.", days_ago=58)
        self.r.commit("new cart", {"src/c.py": "2\n"}, 50)
        self.r.commit('Revert "new cart"', {"src/c.py": "1\n"}, 49)
        b = self.broke()
        self.assertEqual((b["new login"], b["new cart"]), ("reverted", "reverted"))

    def test_clearing_one_pair_shows_the_next_real_one(self):
        self.r.commit("start", {"src/a.py": "z = 1\n"}, 100)
        a = self.r.commit("add cart", {"src/c.py": lines("a = 1", "b = 2", "c = 3")}, 50)
        b = self.r.commit("fix(ci): cart name", {"src/c.py": lines("aa = 1", "b = 2", "c = 3")}, 48)
        self.r.commit("fix: cart total", {"src/c.py": lines("aa = 1", "b = 2", "c = 4")}, 47)
        ch = ship.history(self.r.dir, "main", 12)
        ship.mark_broken(self.r.dir, ch, 14, {f"{a[:10]}-{b[:10]}"})
        cart = next(c for c in ch if c["title"] == "add cart")
        self.assertEqual((len(cart["pairs"]), cart["broke"]["by_title"]), (2, "fix: cart total"))

    def test_sharing_a_comment_or_import_proves_nothing(self):
        self.r.commit("start", {"src/a.go": lines("x := 1", "y := 2")}, 100)
        self.r.commit("add b", {"src/a.go": lines('"errors"', "// note", "x := 1", "y := 2")}, 50)
        self.r.commit("fix: y", {"src/a.go": lines('"fmt"', "// new note", "x := 1", "y := 3")}, 49)
        self.assertEqual({v for v in self.broke().values()}, {None})

    def test_revert_with_a_different_prefix_and_by_number(self):
        self.r.commit("start", {"src/a.py": "1\n"}, 100)
        self.r.commit("fix(mr): find the branch", {"src/a.py": "2\n"}, 50)
        self.r.commit("revert: find the branch", {"src/a.py": "1\n"}, 49)
        self.r.commit("New menu (#41)", {"src/m.py": "1\n"}, 48)
        self.r.git("commit", "-q", "--allow-empty", "-m", "Back out menu (#42)\n\nReverts acme/shop#41", days_ago=47)
        b = self.broke()
        self.assertEqual((b["fix(mr): find the branch"], b["New menu (#41)"]), ("reverted", "reverted"))

    def test_merge_commits_count_once_and_carry_the_agent(self):
        self.r.commit("start", {"src/a.py": "1\n"}, 100)
        self.r.git("checkout", "-q", "-b", "feature")
        self.r.commit("wip\n\nCo-Authored-By: Claude <x@example.com>", {"src/f.py": "1\n"}, 60)
        self.r.commit("more wip", {"src/f.py": "2\n"}, 59)
        self.r.git("checkout", "-q", "main")
        self.r.git("merge", "-q", "--no-ff", "-m", "Merge branch 'feature' into 'main'\n\nAdd the feature", "feature", days_ago=58)
        ch = ship.history(self.r.dir, "main", 12)
        self.assertEqual([c["title"] for c in ch], ["start", "Add the feature"])
        self.assertEqual((ch[1]["agent"], ch[1]["files"]), (True, ["src/f.py"]))


class Risk(unittest.TestCase):
    def test_globs(self):
        ok = [("docs/**", "docs/a/b.png"), ("**/*.md", "README.md"), ("**/*.md", "a/b.md"), ("src/*", "src/a.py"), ("a?.py", "ab.py")]
        no = [("docs/**", "src/docs/a"), ("src/*", "src/a/b.py"), ("a.py", "axpy")]
        for p, f in ok:
            self.assertTrue(ship.glob_re(p).match(f), (p, f))
        for p, f in no:
            self.assertFalse(ship.glob_re(p).match(f), (p, f))

    def test_the_change_sets_the_tier(self):
        m = ship.compile_map({"high": [{"name": "Money", "paths": ["src/billing/**"]}], "low": [{"paths": ["**/*.md"]}]})
        self.assertEqual(ship.tier(["README.md"], m)[0], "low")
        self.assertEqual(ship.tier(["README.md", "src/ui.py"], m)[0], "medium")
        self.assertEqual(ship.tier(["README.md", "src/billing/tax.py"], m)[0], "high")

    def test_medium_beats_low(self):
        m = ship.compile_map({"high": [], "medium": [{"paths": ["prompts/**"]}], "low": [{"paths": ["**/*.md"]}]})
        self.assertEqual((ship.tier(["prompts/a.md"], m)[0], ship.tier(["a.md"], m)[0]), ("medium", "low"))

    def test_owners(self):
        r = Repo()
        risk = {"high": [{"paths": ["src/billing/**", "src/login/**", ".github/workflows/ci.yml", "src/keys/**"]}]}
        r.commit("start", {".github/CODEOWNERS": lines("* @team", "/src/billing/ @ana", "/src/login/ @ana @my-bot", "/src/keys/")}, 5)
        self.assertEqual(ship.owners_cover(r.dir, risk), (".github/CODEOWNERS", ["src/login/**", "src/keys/**"]))

    def test_rule_files_are_never_low(self):
        m = ship.compile_map(ship.draft_map(["CLAUDE.md", "README.md", ".github/workflows/ci.yml"], []))
        self.assertEqual(ship.tier(["CLAUDE.md"], m)[0], "high")
        self.assertEqual(ship.tier(["README.md"], m)[0], "low")

    def test_a_change_cant_loosen_its_own_map(self):
        r = Repo()
        strict = {"high": [{"name": "Money", "paths": ["billing.py"]}], "low": []}
        r.commit("start", {"billing.py": "1\n", ".ai-spending-limits/risk.json": json.dumps(strict)}, 5)
        r.git("checkout", "-q", "-b", "sneaky")
        r.commit("cheaper", {"billing.py": "2\n", ".ai-spending-limits/risk.json": json.dumps({"high": [], "low": [{"paths": ["**"]}]})}, 4)
        out = json.loads(r.run("risk", "main", "--committed", "--json"))
        self.assertEqual((out["tier"], out["people"], out["map"]), ("high", 2, "from main"))

    def test_risk_sees_new_and_uncommitted_files(self):
        r = Repo()
        r.commit("start", {"a.py": "1\n", ".ai-spending-limits/risk.json": json.dumps({"high": [{"name": "Login", "paths": ["auth/**"]}], "low": []})}, 5)
        os.makedirs(os.path.join(r.dir, "auth"))
        with open(os.path.join(r.dir, "auth", "new.py"), "w") as f:
            f.write("x")
        self.assertIn("HIGH", r.run("risk", "main"))


class Tasks(unittest.TestCase):
    def test_twenty_agents_never_share_a_task(self):
        r = Repo()
        r.commit("start", {"a": "1"}, 1)
        r.run("task", "add", *[f"job {i}" for i in range(12)])
        with ThreadPoolExecutor(10) as pool:
            out = list(pool.map(lambda i: r.run("task", "claim", "--as", f"agent-{i}", code=None), range(20)))
        got = [re.search(r"minutes: (\d+)", o).group(1) for o in out if o.startswith("YOURS")]
        self.assertEqual((len(got), len(set(got))), (12, 12))

    def test_quiet_agent_loses_the_task_and_cant_finish_it(self):
        r = Repo()
        r.commit("start", {"a": "1"}, 1)
        r.run("task", "add", "job")
        r.run("task", "claim", "--as", "a", "--minutes", "0.0001")
        time.sleep(0.1)
        self.assertIn("YOURS", r.run("task", "claim", "--as", "b"))
        self.assertIn("Don't merge", r.run("task", "done", "1", "--as", "a", code=3))
        self.assertIn("Done", r.run("task", "done", "1", "--as", "b"))
        self.assertIn("NOTHING FREE", r.run("task", "claim", "--as", "a", code=3))

    def test_worktrees_share_the_list(self):
        r = Repo()
        r.commit("start", {"a": "1"}, 1)
        r.run("task", "add", "job")
        with tempfile.TemporaryDirectory() as t:
            r.git("worktree", "add", "-q", os.path.join(t, "w"))
            p = subprocess.run([sys.executable, SCRIPT, "task", "claim", "--as", "b"], cwd=os.path.join(t, "w"), capture_output=True, text=True)
        self.assertIn("YOURS", p.stdout)


class Compare(unittest.TestCase):
    def go(self, old, new, rows, code):
        r = Repo()
        for n, t in (("old.py", old), ("new.py", new), ("in.txt", "\n".join(rows))):
            with open(os.path.join(r.dir, n), "w") as f:
                f.write(t)
        return r.run("compare", f"{sys.executable} old.py", f"{sys.executable} new.py", "in.txt", code=code)

    def test_same_bug_lands_in_one_group(self):
        out = self.go("print(input().upper())", "s=input()\nprint(s.upper().replace('E','3'))", ["cat", "bed", "red", "dog"], 1)
        self.assertIn("2 of 4 inputs match (50%). 1 kind of difference.", out)

    def test_all_same(self):
        self.assertIn("(100%)", self.go("print(input())", "print(input())", ["a", "b"], 0))

    def test_random_old_version_is_left_out(self):
        out = self.go("import os;print(os.urandom(8))", "print(1)", ["a"], 0)
        self.assertIn("Left out 1", out)


class Rest(unittest.TestCase):
    def test_scale_factor(self):
        self.assertAlmostEqual(ship.scale_factor(60, 30), 0.5)
        self.assertAlmostEqual(ship.scale_factor(60, 15), 1.0)
        self.assertLess(ship.scale_factor(30, 60), 0)

    def full_repo(self):
        r = Repo()
        r.commit("start", {"src/app.py": lines("a = 1"), "CLAUDE.md": lines("# Rules", "- Never push to main directly.", "- Use tabs."),
                           "tests/test_app.py": "x", ".github/workflows/ci.yml": "on: pull_request\njobs:\n  t:\n    steps:\n      - run: pytest -q\n"}, 300)
        for i in range(24):
            n = 290 - i * 11
            r.commit(f"feature {i}", {f"src/login/f{i}.py": lines("a = 1", f"b = {i}")}, n)
            if i % 2:
                r.commit(f"fix: feature {i}", {f"src/login/f{i}.py": lines("a = 1", f"b = {i}0")}, n - 2)
        r.commit("rule\n\nCo-Authored-By: Claude <c@example.com>", {"CLAUDE.md": lines("# Rules", "- Never push to main directly.", "- Use tabs.", "- Always ask before a rename.")}, 20)
        return r

    def test_audit_blind_score_report(self):
        r = self.full_repo()
        r.run("audit")
        d = json.load(open(os.path.join(r.dir, "ai-spending-limits", "changes", "audit.json")))
        self.assertEqual((d["changes"], d["broke"]), (38, 12))
        self.assertEqual([(x["text"], x["agent"]) for x in d["rules"]["rules"]], [("Never push to main directly.", False), ("Always ask before a rename.", True)])
        self.assertEqual(d["points"]["3"]["status"], "fix")
        self.assertEqual(r.git("status", "--porcelain"), "")
        find = {"points": {"1": {"status": "skip", "evidence": "One agent"}, "2": {"status": "pass"}, "9": {"status": "pass", "evidence": "x"}},
                "fix_first": [{"title": "Name an owner for login", "why": "It breaks most"}],
                "delete_rules": [{"where": "CLAUDE.md:4", "rule": "Always ask before a rename", "why": "Nobody asked"}, {"where": "CLAUDE.md:99", "rule": "ghost"}],
                "files": [{"file": "files/none.md"}]}
        with open(os.path.join(r.dir, "ai-spending-limits", "changes", "findings.json"), "w") as f:
            json.dump(find, f)
        out = r.run("report")
        self.assertIn("of 6", out.splitlines()[0])
        self.assertIn("CLAUDE.md:4", out)
        for note in ("Ignored step 9", "Step 2 says pass with no evidence", "CLAUDE.md:99", "files/none.md"):
            self.assertIn(note, out)
        self.assertTrue(all(len(x) <= 50 for x in out.split("Report:")[0].splitlines()), out)

    def test_blind_never_shows_the_fix_next_to_the_change(self):
        r = Repo()
        r.commit("start", {"src/a.py": "a = 1\n"}, 360)
        for i in range(60):
            n = 350 - i * 5
            r.commit(f"feature {i}", {f"src/f{i}.py": lines("a = 1", f"b = {i}")}, n)
            if i % 3 == 0:
                r.commit(f"fix: feature {i}", {f"src/f{i}.py": lines("a = 1", f"b = {i}0")}, n - 2)
        r.run("audit")
        r.run("blind", "--count", "10")
        folder = os.path.join(r.dir, "ai-spending-limits", "changes", "blind")
        titles = [open(os.path.join(folder, f)).readline() for f in os.listdir(folder)]
        self.assertGreaterEqual(len(titles), 10)
        self.assertFalse([x for x in titles if x.startswith("fix")])

    def test_guessing_is_called_out(self):
        r = Repo()
        r.commit("start", {"a": "1"}, 1)
        os.makedirs(os.path.join(r.dir, "ai-spending-limits", "changes"))
        key = {f"{i:02d}": {"broke": i % 2 == 0, "sha": "x", "title": "t"} for i in range(1, 9)}
        for n, d in (("blind-key", key), ("blind-answers", {k: "HIGH" for k in key})):
            with open(os.path.join(r.dir, "ai-spending-limits", "changes", n + ".json"), "w") as f:
                json.dump(d, f)
        self.assertIn("no better than guessing", r.run("score"))

    def test_skill_files_agree(self):
        text = open(os.path.join(SKILL, "SKILL.md")).read()
        head = text.split("---")[1]
        name, desc = re.search(r"name: (.+)", head).group(1), re.search(r"description: (.+)", head).group(1)
        self.assertEqual(name, "ai-spending-limits")
        self.assertFalse(re.search("claude|anthropic", name))
        self.assertLessEqual(len(desc), 1024)
        self.assertNotRegex(desc, "[<>]")
        for k, v in ship.STEPS.items():
            self.assertIn(f"| {k} | {v} |", open(os.path.join(SKILL, "references", "code.md")).read())
        for link in set(re.findall(r"\((references/[^)]+)\)", text)):
            self.assertTrue(os.path.exists(os.path.join(SKILL, link)), link)
        plugin = json.load(open(os.path.join(HERE, "..", ".claude-plugin", "plugin.json")))
        self.assertEqual(plugin["version"], ship.VERSION)

    def test_the_map_is_written_before_the_newer_changes_are_read(self):
        """Read the newer changes first and the test proves nothing."""
        code = open(os.path.join(SKILL, "references", "code.md")).read()
        order = [code.index(x) for x in ("**Clean the older pairs.**", "**Fix the map.**", "**Describe the system.**", "**Clean the newer pairs.**", "**Read the result**")]
        self.assertEqual(order, sorted(order))


if __name__ == "__main__":
    unittest.main()
