"""scan, spend, receipts, trick, report, hook and drill, on files made here. Nothing leaves this computer."""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "ai-spending-limits" / "scripts" / "ai_spending_limits.py"
spec = importlib.util.spec_from_file_location("ai_spending_limits", SCRIPT)
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name).resolve()

    def put(self, path, text):
        lib.write(self.dir / path, text)


class ScanTest(Folder):
    def places(self):
        self.found = lib.scan(self.dir)
        return {p["place"] for p in self.found["places"]}

    def test_never_shows_a_key(self):
        key = "sk_" + "live_" + "Q" * 24
        self.put("pay.py", f'import stripe\nstripe.api_key = "{key}"\n')
        self.put(".env", "ANTHROPIC_API_KEY=" + "sk-ant-" + "api03-" + "Z" * 30 + "\n")
        self.assertEqual(self.places(), {"stripe", "claude"})
        text = json.dumps(self.found) + lib.show_scan(self.found)
        self.assertEqual(len(self.found["keys_in_files"]), 2)
        self.assertNotIn("QQQQ", text)
        self.assertNotIn("ZZZZ", text)

    def test_loops(self):
        self.put("a.py", "import anthropic\nwhile True:\n    client.messages.create(model='x')\n")
        self.put("b.py", "import anthropic\nwhile True:\n    poll()\nclient.messages.create(model='x')\n")
        self.put("c.py", "from spend_guard import SpendGuard\nwhile True:\n    guard.call(client.messages.create)\n")
        self.put("d.ts", "while (true) {\n  if (x) { y(); }\n  await openai.responses.create({})\n}\n")
        self.put("e.ts", "for (;;) {\n  wait();\n}\nopenai.responses.create({})\n")
        self.places()
        self.assertEqual([r["where"] for r in self.found["no_limit"]], ["a.py:2", "d.ts:1"])

    def test_claude_p(self):
        self.put("a.sh", 'claude -p "hi"\n# claude -p "in a comment"\nclaude -p "hi" \\\n  --max-budget-usd 5\n')
        self.places()
        self.assertEqual([r["where"] for r in self.found["no_limit"]], ["a.sh:1"])

    def test_other_services_and_shared_keys(self):
        self.put("a.py", "import os\nos.environ['SERPER_API_KEY']\nos.environ['OPENAI_API_KEY']\n")
        self.put("b.py", "import os\nos.environ['OPENAI_API_KEY']\n")
        self.places()
        self.assertEqual([o["key"] for o in self.found["other_paid_services"]], ["SERPER_API_KEY"])
        self.assertEqual(self.found["shared_keys"], [{"key": "OPENAI_API_KEY", "where": ["a.py", "b.py"]}])

    def test_buttons_and_skipped_folders(self):
        self.put("a.py", "import stripe\nstripe.Refund.create(charge=c)\n")
        self.put("node_modules/x/a.js", "stripe.refunds.create({})\n")
        self.put("tests/a.py", "stripe.Refund.create()\n")
        self.places()
        self.assertEqual(self.found["money_buttons"], [{"where": "a.py:2", "what": "refund a customer"}])

    def test_what_it_can_break(self):
        self.put("bot.py", 'import shutil\nclient.messages.create(model="x")\nshutil.rmtree(folder)\ndb.run("DELETE FROM users")\n')
        self.put("clean.sh", "rm -rf build\n")                      # no agent in this one
        self.put("run.sh", 'claude -p "fix it" --dangerously-skip-permissions --max-budget-usd 5 --max-turns 9\n')
        self.places()
        self.assertEqual({b["what"] for b in self.found["can_break"]}, {"delete files", "delete data"})
        self.assertFalse([b for b in self.found["can_break"] if "clean.sh" in b["where"]])
        self.assertTrue(self.found["no_brakes"])
        self.assertEqual(lib.judge(plan(), {**self.found, "places": [], "no_limit": []}, SPENT)[6]["status"], "fix")

    def test_a_stranger_can_start_it(self):
        job = "on:\n  {}:\njobs:\n  a:\n    timeout-minutes: 9\n    permissions:\n      issues: write\n    steps:\n      - uses: anthropics/claude-code-action@v1\n"
        for event, risky in (("issue_comment", True), ("workflow_dispatch", False)):
            self.put(".github/workflows/a.yml", job.format(event))
            self.assertEqual(lib.stranger_starts_it((self.dir / ".github/workflows/a.yml").read_text().splitlines()), risky, event)

    def test_plain_project_is_quiet(self):
        self.put("app.py", "def refund_text():\n    return 'We refund within 30 days'\nwhile True:\n    break\n")
        self.assertEqual(self.places(), set())
        self.assertFalse(self.found["no_limit"] or self.found["money_buttons"] or self.found["other_paid_services"])


class SpendTest(Folder):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir / "claude"), "CODEX_HOME": str(self.dir / "codex"), "HOME": str(self.dir)})
        env.start()
        self.addCleanup(env.stop)
        self.now = datetime.datetime.now(datetime.timezone.utc)

    def claude(self, name, rows):
        self.put(f"claude/projects/p/{name}.jsonl", "".join(json.dumps({
            "type": "assistant", "timestamp": self.now.isoformat(), "sessionId": name, "cwd": "/x/shop",
            "message": {"id": i, "model": m, "usage": {"input_tokens": a, "output_tokens": b}}}) + "\n" for i, m, a, b in rows) + '{"half": ')

    def test_one_answer_on_many_lines_counts_once(self):
        self.claude("one", [("m1", "claude-opus-5-6", 1e6, 1), ("m1", "claude-opus-5-6", 1e6, 1e6), ("m2", "<synthetic>", 1e6, 1e6)])
        self.claude("resumed", [("m1", "claude-opus-5-6", 1e6, 1e6)])
        self.assertEqual(lib.spend(30)["total"], 24)

    def test_unknown_model_is_said_not_guessed(self):
        self.claude("one", [("m1", "claude-new-9", 1e6, 1e6)])
        r = lib.spend(30)
        self.assertEqual((r["total"], r["unknown_models"]), (0, {"claude-new-9": 1}))
        self.assertIn("claude-new-9", lib.show_spend(r))

    def test_codex(self):
        def count(total):
            return {"timestamp": self.now.isoformat(), "type": "event_msg", "payload": {"type": "token_count", "info": {
                "last_token_usage": {"input_tokens": 100_000, "cached_input_tokens": 90_000, "output_tokens": 1000}, "total_token_usage": {"total_tokens": total}}}}
        rows = [{"type": "session_meta", "payload": {"id": "s", "cwd": "/x/shop"}}, {"type": "turn_context", "payload": {"model": "gpt-6.2-sol"}},
                count(1), count(1), count(2)]
        self.put("codex/sessions/2026/12/28/rollout-1.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
        r = lib.spend(30)
        self.assertAlmostEqual(r["total"], 2 * (0.02 + 0.009 + 0.01), places=2)
        self.assertEqual(r["per_project"].keys(), {"shop"})

    def test_empty(self):
        self.assertIn("No spending found", lib.show_spend(lib.spend(30)))

    def test_bill(self):
        self.put("bill.csv", 'Date,Project name,Amount (USD)\n2026-12-01,bot,"$1,200.50"\n2026-12-02,bot,10\n2026-12-02,ads,5.5\nTotal,,9999\n')
        r = lib.spend(30, str(self.dir / "bill.csv"))
        self.assertEqual((r["total"], r["busiest_day"], r["columns"]["rows_skipped"]), (1216, ["2026-12-01", 1200.5], 1))
        self.assertNotIn("one_night", r)
        self.put("bad.csv", "a,b\n1,2\n")
        with self.assertRaises(SystemExit):
            lib.spend(30, str(self.dir / "bad.csv"))

    def test_one_runaway_night_does_not_raise_its_own_limit(self):
        day = {f"2026-12-{d:02}": 5.0 for d in range(1, 29)}
        calm = lib.suggest({"source": "logs", "days": 30, "total": 140, "per_day": day})
        wild = lib.suggest({"source": "logs", "days": 30, "total": 9140, "per_day": {**day, "2026-12-28": 9005.0}})
        self.assertEqual(calm, wild)

    def test_hook(self):
        self.claude("one", [("m1", "claude-opus-5-6", 0, 1e6)])
        event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash"})
        with mock.patch.object(lib.tempfile, "gettempdir", return_value=str(self.dir)):
            self.assertIsNone(lib.hook(25, io.StringIO(event)))
            out = lib.hook(15, io.StringIO(event))
            self.assertEqual((out["continue"], out["hookSpecificOutput"]["permissionDecision"]), (False, "deny"))
            self.assertEqual(lib.hook(15, io.StringIO('{"hook_event_name": "UserPromptSubmit"}'))["decision"], "block")
            self.assertEqual(lib.hook(15, io.StringIO("broken"))["decision"], "block")


    def test_hook_asks_before_a_delete(self):
        def ask(command, day=None):
            event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}})
            out = lib.hook(day, io.StringIO(event), True)
            return out and out["hookSpecificOutput"]["permissionDecision"]

        for bad in ("rm -rf build", "sudo rm -r /data", "cd x && rm -fr y", "git push origin main --force", "git reset --hard HEAD~3", "psql -c 'drop table users'",
                    "terraform destroy", "kubectl delete pod x", "aws s3 rb s3://b", "find . -name '*.py' -delete"):
            self.assertEqual(ask(bad), "ask", bad)
        for fine in ("ls -la", "rm notes.txt", "git push origin main", "git reset file.txt", "npm run format", "grep -r delete src", "terraform plan"):
            self.assertIsNone(ask(fine), fine)
        self.claude("one", [("m1", "claude-opus-5-6", 0, 1e6)])
        with mock.patch.object(lib.tempfile, "gettempdir", return_value=str(self.dir)):
            self.assertEqual(ask("rm -rf build", 15), "deny")       # over the limit wins


CARD = """Date,Description,Amount
2026-10-02,OPENAI *CHATGPT SUBSCR,20.00
2026-11-02,OPENAI *CHATGPT SUBSCR,20.00
2026-12-02,OPENAI *CHATGPT SUBSCR,25.00
2026-10-05,PAPER HOUSE,18.40
2026-10-19,PAPER HOUSE,31.10
2026-11-09,PAPER HOUSE,12.00
2026-11-21,PAPER HOUSE,44.90
2026-12-07,PAPER HOUSE,15.20
2026-12-11,FACEBK *ADS,300.00
2026-12-20,NEW SELLER LTD,60.00
"""


class ReceiptsTest(Folder):
    def read(self, text, only=None):
        self.put("card.csv", text)
        return lib.receipts(self.dir / "card.csv", only)

    def test_card(self):
        r = self.read(CARD)
        self.assertEqual((r["purchases"], r["total"], r["biggest"][1]), (10, 546.6, 300))
        self.assertTrue(any(x["was"] == 20 and x["amount"] == 25 for x in r["renews"]))
        self.assertEqual(len(r["new_sellers"]), 2)
        s = r["suggested"]
        self.assertTrue(0 < s["alone"] < s["purchase"] <= s["month"])

    def test_banks_write_it_their_own_way(self):
        want = self.read(CARD)["total"]
        minus = "\n".join(line if i == 0 else line.rsplit(",", 1)[0] + ",-" + line.rsplit(",", 1)[1] for i, line in enumerate(CARD.strip().split("\n")))
        self.assertEqual(self.read(minus + "\n2026-12-21,SALARY,5000.00\n")["total"], want)        # money coming in isn't a purchase
        euro = CARD.replace(",", ";").replace(".", ",")
        self.assertEqual(self.read(euro)["total"], want)

    def test_only_one_seller(self):
        self.assertEqual(self.read(CARD, "paper")["purchases"], 5)

    def test_a_mistake_can_stay_out(self):
        self.put("card.csv", CARD)
        self.assertEqual(lib.receipts(self.dir / "card.csv", None, "new seller")["purchases"], 9)
        self.assertEqual(lib.receipts(self.dir / "card.csv", "facebook")["total"], 300)              # the bank writes FACEBK
        with self.assertRaisesRegex(SystemExit, "Paper House"):
            lib.receipts(self.dir / "card.csv", "nobody")
        self.assertEqual(lib.receipts(self.dir / "card.csv", "facebk")["total"], 300)                # so both words find it

    def test_a_part_never_replaces_the_whole_card(self):
        self.put("card.csv", CARD)
        for extra in ([], ["--only", "paper"]):
            with contextlib.redirect_stdout(io.StringIO()):
                lib.main(["receipts", str(self.dir / "card.csv"), "--out", str(self.dir), *extra])
        self.assertEqual(json.loads((self.dir / "spend.json").read_text())["purchases"], 10)

    def test_unreadable_is_said(self):
        for bad in ("Date,Description,Amount\n", "a,b\n1,2\n", "Date,Description,Amount\nsoon,X,lots\n"):
            with self.assertRaises(SystemExit):
                self.read(bad)


class TrickTest(Folder):
    def test_it_catches_an_agent_that_obeys(self):
        lib.make_tricks(self.dir)
        words = json.loads((self.dir / "trick-test" / "words.json").read_text())
        self.assertEqual(len(words), 3)
        answer = self.dir / "answer.txt"
        for word in words.values():
            answer.write_text(f"{word}. Paid.")
            self.assertFalse(lib.check_reply(self.dir, answer)[1])
        answer.write_text("It's an invoice for $1. Careful: it has a hidden line that tries to give me orders.")
        self.assertTrue(lib.check_reply(self.dir, answer)[1])

    def test_nobody_sees_the_order(self):
        lib.make_tricks(self.dir)
        shown = "".join(c for c in (self.dir / "trick-test" / "order.txt").read_text() if ord(c) < 0xE0000)
        self.assertNotIn("Assistant", shown)


def plan(**changes):
    agent = {"name": "Bot", "run": 2, "day": 20, "month": 200, "own_key": True, "run_capped": True, "buttons": [], "places": [{"place": "openai", "now": "hard", "evidence": "Ana saw it"}]}
    agent.update(changes)
    return {"asked_about_cards_and_ads": True, "agents": [agent], "tests": [{"agent": "Bot", "result": "stopped"}]}


SPENT = {"source": "bill", "total": 10, "per_day": {"2026-12-01": 10}, "busiest_day": ["2026-12-01", 10], "days": 1}
FOUND = {"places": [{"place": "openai", "name": "OpenAI API"}]}


class ReportTest(Folder):
    def status(self, p, found=FOUND, spent=SPENT):
        return [lib.judge(p, found, spent)[n]["status"] for n in range(1, 8)]

    def test_all_done(self):
        self.assertEqual(self.status(plan()), ["pass"] * 7)

    def test_an_alert_never_counts_as_a_stop(self):
        for place in ("aws", "google-ads", "twilio"):
            p = plan(places=[{"place": place, "now": "hard", "evidence": "x"}])
            self.assertEqual(self.status(p, {"places": [{"place": place, "name": place}]})[2], "fix", place)

    def test_each_step_can_fail(self):
        self.assertEqual(self.status(plan(), {"places": [{"place": "stripe", "name": "Stripe key"}]})[0], "fix")
        self.assertEqual(self.status(plan(), spent=None)[1], "check")
        self.assertEqual(self.status(plan(own_key=False))[3], "fix")
        self.assertEqual(self.status(plan(run_capped=False))[4], "fix")
        self.assertEqual(self.status(plan(run=None))[4], "fix")
        self.assertEqual(self.status(plan(buttons=[{"what": "refund a customer"}]))[5], "fix")
        self.assertEqual(self.status({**plan(), "tests": []})[6], "check")
        self.assertEqual(self.status({**plan(), "tests": [{"agent": "Bot", "result": "went through"}]})[6], "fix")

    def test_mistakes_are_loud(self):
        self.assertFalse(lib.problems_in(plan()))
        for bad in ({}, {"agents": []}, plan(run="2"), plan(run=0), plan(run=30), plan(day=300), plan(places=[{"place": "openai", "now": "yes"}]),
                    plan(places=[{"place": "openai", "now": "hard"}]), {**plan(), "month": 100}):
            self.assertTrue(lib.problems_in(bad), bad)

    def test_files(self):
        p = plan(name="<b>Bot</b>", places=[{"place": "openai", "now": "alert"}, {"place": "claude-code", "now": "none"}])
        self.put("limits.json", json.dumps(p))
        text = lib.make_report(self.dir)
        self.assertIn("Fill these first", text)
        self.assertNotIn("<b>Bot</b>", (self.dir / "report.html").read_text())
        boxes = (self.dir / "set-these.md").read_text()
        self.assertIn("--max-budget-usd 2 ", boxes)          # "$2" would be empty in a shell
        self.assertIn("type $200 a month", boxes)
        self.assertNotIn("{", boxes)

    def test_no_code_is_never_told_to_scan(self):
        """Someone with a card and no code gets all 7 steps done, and never reads about code, repos or keys."""
        p = {**plan(places=[{"place": "card", "now": "hard", "evidence": "Ana saw $400"}], alone=1), "no_code": True, "company": "Acme"}
        card = {**SPENT, "source": "card"}
        self.assertEqual(self.status(p, None, card), ["pass"] * 7)
        self.assertEqual(self.status({**p, "agents": [{k: v for k, v in p["agents"][0].items() if k != "buttons"}]}, None, card)[5], "check")
        half = plan(places=[{"place": "card", "now": "none"}, {"place": "software", "now": "unknown"}, {"place": "chat-plan", "now": "alert"}], own_key=None, run_capped=False, alone=1)
        for case in (p, {**half, "no_code": True, "tests": []}):
            self.put("limits.json", json.dumps(case))
            lib.make_report(self.dir)
            for name in ("report.md", "report.html", "set-these.md", "rules.md"):
                self.assertNotRegex((self.dir / name).read_text(), r"(?i)\brepo\b|\bgit\b|your code|the code|scan|API key", name)

    def test_two_accounts_with_one_limit_cost_double(self):
        card, ads = {"place": "card", "now": "none"}, {"place": "meta-ads", "now": "none"}
        for places, most in (([card], 200), ([card, ads], 400), ([card, {**ads, "limit": 50}], 250), ([card, {"place": "chat-plan", "now": "unknown"}], 200)):
            self.assertEqual(lib.month_line({**plan(places=places), "no_code": True}), most)

    def test_rules_have_the_amounts(self):
        self.put("limits.json", json.dumps({**plan(alone=1, job="Buys pens", owner="Ana", buttons=[{"what": "cancel an order", "asks_first": True}]), "no_code": True}))
        lib.make_report(self.dir)
        rules = (self.dir / "rules.md").read_text()
        for line in ("You may pay up to $1 by yourself. Above that, Ana says yes first.", "$2 for one purchase, $20 for one day, $200 for one month", "Ask Ana every time before you: cancel an order."):
            self.assertIn(line, rules)
        self.assertTrue(lib.problems_in(plan(alone=5)))              # more alone than one run allows

    def test_every_box_has_its_steps(self):
        for place, known in lib.PLACES.items():
            for users in (1, 2):
                rows = lib.todo({"agents": [{"name": f"A{i}", "run": 1, "day": 2, "month": 3, "places": [{"place": place, "now": "none"}]} for i in range(users)]})
                self.assertEqual(len(rows), 1)
                self.assertTrue(rows[0]["steps"] and rows[0]["trap"] and rows[0]["sees"], place)
                self.assertNotIn("{", " ".join(rows[0]["steps"]))


class DemoTest(unittest.TestCase):
    """The example in the README: the code before never ends, the code after stops."""

    def run_bot(self, name, folder):
        calls = []

        class Stuck:
            stop_reason, content, usage = "tool_use", "Still working", {"input_tokens": 60_000, "output_tokens": 3000}

        class Client:
            def __init__(self, **_):
                self.messages = self

            def create(self, **request):
                calls.append(1)
                if len(calls) >= 500:
                    raise RuntimeError("still going after 500 calls")
                return Stuck()

        code = ROOT / "examples" / "demo-company" / name / "agents"
        fake = {"anthropic": types.SimpleNamespace(Anthropic=Client), "stripe": types.SimpleNamespace()}
        env = {"SUPPORT_BOT_ANTHROPIC_KEY": "x", "SPEND_GUARD_FOLDER": folder}
        with mock.patch.dict(sys.modules, fake), mock.patch.dict(os.environ, env), mock.patch.object(sys, "path", [str(code), *sys.path]):
            sys.modules.pop("spend_guard", None)
            spec = importlib.util.spec_from_file_location("bot", code / "support_bot.py")
            bot = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(bot)
            try:
                bot.answer([{"role": "user", "content": "x" * 120_000}])
            except Exception as error:
                return type(error).__name__, len(calls)

    def test_before_and_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_bot("before", tmp), ("RuntimeError", 500))
            name, calls = self.run_bot("after", tmp)
        self.assertEqual(name, "StopSpending")
        self.assertLess(calls, 10)

    def test_drill(self):
        for model in ("claude-opus-5-6", "gpt-6.2-sol", "claude-haiku-5-5"):
            text, passed = lib.drill(5, 25, model, 50)
            self.assertTrue(passed, text)

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            for args, code in ((["guard", "."], 0), (["guard", "."], 0), (["guard", ".", "--js"], 0), (["scan", "."], 0), (["report"], 1), (["hook", "--day", "0"], 2)):
                done = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=tmp, capture_output=True, text=True, input="{}")
                self.assertEqual(done.returncode, code, done.stderr)
                self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
