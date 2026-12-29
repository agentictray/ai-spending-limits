#!/usr/bin/env python3
"""changes, the code half of ai-spending-limits: check if a repo is ready for AI agents to ship in it.

  python3 changes.py audit                    read the repo and its history, write ai-spending-limits/changes/
  python3 changes.py risk [base]              which tier is this change, and who has to look
  python3 changes.py backtest                 try risk.json on the changes you already shipped
  python3 changes.py blind                    hide the answers on 40 past changes for a fresh agent to sort
  python3 changes.py score                    count how that agent did
  python3 changes.py task add|claim|done|list one owner per task, and claims that expire
  python3 changes.py compare OLD NEW INPUTS   run two versions on the same inputs, group the differences
  python3 changes.py scale 60 30              will more agents help? one agent's time, then four agents' time
  python3 changes.py report                   merge it all with findings.json, write the report

Standard library and git only. It reads your history, writes in ai-spending-limits/changes/,
never commits, never pushes, never calls the network, sends no telemetry.
"""
import argparse
import collections
import concurrent.futures
import datetime
import html
import json
import math
import os
import random
import re
import shlex
import sqlite3
import statistics
import subprocess
import sys
import textwrap
import time

VERSION = "1.0.1"
OUT = "ai-spending-limits/changes"
STEPS = {
    1: "Give every task one owner",
    2: "Prove it runs",
    3: "Let the change pick its reviewer",
    4: "Stop the review after 3 rounds",
    5: "Break it before your users do",
    6: "Delete rules your agents wrote",
    7: "Add agents only if the job splits",
}
STATUSES = ("pass", "fix", "check", "skip")
PEOPLE = {"low": 0, "medium": 1, "high": 2}
DAY = 86400

# Names that usually mean "expensive to get wrong". A starting point, the owner edits it.
SENSITIVE = [
    ("Login and permissions", r"(^|[/_.-])(auth|authn|authz|oauth2?|login|signin|session|sessions|sso|saml|permissions?|rbac|acl)([/_.-]|$)"),
    ("Money", r"(^|[/_.-])(billing|payments?|invoices?|subscriptions?|stripe|pricing|refunds?)([/_.-]|$)"),
    ("Secrets and keys", r"(^|[/_.-])(secrets?|credentials?|crypto|encryption|keyring|vault|tokens?)([/_.-]|$)"),
    ("Database changes", r"(^|/)(migrations?|migrate)([/_.-]|$)|(^|/)db/|\.sql$|schema\.prisma$"),
    ("CI and releases", r"^\.github/workflows/|^\.gitlab-ci\.yml$|^\.gitlab/ci/|^\.circleci/|^Jenkinsfile$|^scripts/release/|(^|/)(\.?goreleaser[^/]*|release[^/]*\.(sh|ya?ml|js|py))$"),
    ("Install and update", r"(^|[/_.-])(installer|install|autoupdate|auto-update|updater|selfupdate)([/_.-]|$)"),
    ("The rules agents follow", r"(^|/)(CLAUDE|AGENTS|REVIEW|GEMINI)\.md$|(^|/)CODEOWNERS$|(^|/)\.claude/|(^|/)\.cursor/|(^|/)\.cursorrules$|^\.gitlab/duo/"),
]
LOW = ["docs/**", "doc/**", "**/*.md", "**/*.mdx", "**/*.txt", "**/*.png", "**/*.jpg", "**/*.svg", "**/*.gif", "LICENSE*", ".gitignore", ".editorconfig"]
NOT_CODE = re.compile(r"\.(md|mdx|txt|rst|png|jpe?g|svg|gif|ico|lock|sum|snap|golden|csv|po|pot|map|woff2?|pdf)$|"
                      r"(^|/)(docs?|docs-locale|locales?|i18n|vendor|node_modules|dist|testdata|fixtures|__snapshots__)/|"
                      r"(^|/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|CHANGELOG[^/]*|go\.mod|LICENSE[^/]*|NOTICE)$", re.I)
TESTS = re.compile(r"(^|/)(tests?|__tests__|spec|e2e|testing)/|(_test|_testing|\.test|\.spec|_spec)\.[a-z]+$|(^|/)test_[^/]+\.py$", re.I)
FIX = re.compile(r"^\W*(\w+[/:] ?)?(fix(es|ed)?|hot-?fix|bug-?fix)\b|\bregression\b", re.I)
# Lines that prove nothing when two changes share them: comments, imports, closing brackets.
NOISE = re.compile(r"^\s*(//|#|/?\*|--|<!--|import\b|from\b.*\bimport\b|use\b|require\b|package\b|(\w+ )?[\x22\x27][^\x22\x27]*[\x22\x27],?$|[\W_]*$|(else|end|return|break|try|pass)\W*$)")
NOT_A_FIX = re.compile(r"\b(typos?|lint(er|ing)?|flak[ey]|docs?|documentation|spelling|formatting|vale|markdown)\b", re.I)
AGENT = re.compile(r"co-authored-by:[^\n]*(claude|codex|cursor|copilot|devin|gemini|amp\b|jules|opencode|duo developer)|claude-session:|"
                   r"generated with \[?claude code|duo-developer|duo-agent", re.I)
AGENT_AUTHOR = re.compile(r"claude|codex|cursoragent|copilot|devin-ai|google-labs-jules|duo-developer", re.I)
RULE_FILES = re.compile(r"(^|/)(CLAUDE|AGENTS|GEMINI|REVIEW|CLAUDE\.local)\.md$|^\.gitlab/duo/.+\.(md|ya?ml)$|(^|/)\.claude/rules/.+\.md$|(^|/)\.cursor/rules/.+\.mdc?$|"
                        r"(^|/)\.cursorrules$|^\.github/(copilot-instructions\.md|instructions/.+\.md)$")
HARD_RULE = re.compile(r"\b(never|always|must|do not|don't|required?|forbidden|important|critical|only (use|run|edit|commit))\b", re.I)


# ---------- git ----------
def git(*args, repo=".", check=True):
    p = subprocess.run(["git", "-c", "core.quotepath=off", "-C", repo, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and p.returncode:
        raise SystemExit("git " + args[0] + " failed: " + p.stderr.decode("utf-8", "replace").strip()[:300])
    return p.stdout.decode("utf-8", "replace") if p.returncode == 0 else ""


def root():
    top = git("rev-parse", "--show-toplevel", check=False).strip()
    if not top:
        raise SystemExit("Not a git repo. Run this inside the project you want to check.")
    return top


def main_branch():
    ref = git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", check=False).strip()
    if ref:
        return ref
    for b in ("origin/main", "origin/master", "main", "master"):
        if git("rev-parse", "-q", "--verify", b, check=False).strip():
            return b
    return "HEAD"


def history(repo, ref, months):
    """One entry per change that landed on the main branch, oldest first."""
    since = f"--since={months} months ago"
    parents, agents = {}, set()
    for rec in git("log", ref, since, "--format=%x1e%H%x1f%P%x1f%an <%ae>%x1f%B", repo=repo).split("\x1e")[1:]:
        sha, par, who, body = rec.split("\x1f", 3)
        parents[sha] = par.split()
        if AGENT.search(body) or AGENT_AUTHOR.search(who):
            agents.add(sha)
    changes, claimed = [], set()
    raw = git("log", ref, since, "--first-parent", "--diff-merges=first-parent", "--numstat", "--no-renames", "--reverse",
              "--format=%x1e%H%x1f%ct%x1f%B%x1f", repo=repo)
    for rec in raw.split("\x1e")[1:]:
        sha, ts, body, stat = rec.split("\x1f", 3)
        lines = [x.strip() for x in body.splitlines() if x.strip()]
        title = lines[0] if lines else ""
        if title.lower().startswith("merge ") and len(lines) > 1 and not lines[1].lower().startswith("see merge"):
            title = lines[1]
        files, size = [], 0
        for row in stat.strip().splitlines():
            cells = row.split("\t")
            if len(cells) == 3:
                files.append(cells[2])
                size += sum(int(c) for c in cells[:2] if c.isdigit())
        own, stack = {sha}, parents.get(sha, [])[1:]
        while stack:
            s = stack.pop()
            if s in parents and s not in claimed and s not in own:
                own.add(s)
                stack += parents[s]
        claimed |= own
        changes.append({"sha": sha, "time": int(ts), "title": title, "names": {title, lines[0] if lines else ""}, "body": body, "files": files,
                        "size": size, "agent": bool(own & agents), "own": own, "pairs": [], "broke": None})
    return changes


def code_file(path):
    return not NOT_CODE.search(path) and not TESTS.search(path)


def fixed_lines(repo, change, oldest):
    """The earlier change that wrote most of the code this fix replaced, and those lines."""
    files = [f for f in change["files"] if code_file(f)][:12]
    if not files or change["size"] > 1500:
        return None
    diff = git("diff", "-U0", "--no-renames", "-w", change["sha"] + "^", change["sha"], "--", *files, repo=repo, check=False)
    spans, path = collections.defaultdict(list), None
    for line in diff.splitlines():
        if line.startswith("--- "):
            path = None if line == "--- /dev/null" else line[6:].rstrip("\t")
        elif line.startswith("@@") and path:
            m = re.match(r"@@ -(\d+)(?:,(\d+))?", line)
            n = int(m.group(2) or 1)
            if n:
                spans[path].append((int(m.group(1)), n))
    wrote, total = collections.defaultdict(list), 0
    for path, parts in spans.items():
        args = [a for s, n in parts[:40] for a in ("-L", f"{s},+{n}")]
        out = git("blame", "--first-parent", "-l", "-s", "-w", *args, f"{oldest}..{change['sha']}^", "--", path, repo=repo, check=False)
        for row in out.splitlines():
            m = re.match(r"(\^?[0-9a-f]+)\s.*?\d+\) ?(.*)", row)
            if not m or NOISE.search(m.group(2)):
                continue
            total += 1
            if row[0] != "^":
                wrote[m.group(1)].append(m.group(2).strip()[:140])
    if not wrote:
        return None
    sha, code = max(wrote.items(), key=lambda x: len(x[1]))
    # Two changes touching one line is chance. Most of the replaced code coming from one change is a repair.
    return (sha, code) if len(code) * 2 > total else None


def plain(title):
    """A title without its prefix, so "revert: X" finds "fix(cart): X"."""
    return re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", title).strip().strip('"').lower()


def mark_broken(repo, changes, days, cleared=()):
    """A change broke if it was reverted, or if a fix soon after replaced code it wrote.

    Every suspect pair goes in c["pairs"]. `cleared` holds the ids of the false alarms; c["broke"] is the first pair left."""
    if not changes:
        return
    owner = {s: c for c in changes for s in c["own"]}
    by_title, by_number = {}, {}

    def pair(hit, by, how, code=()):
        key = hit and f"{hit['sha'][:10]}-{by['sha'][:10]}"
        if hit and hit is not by and key not in {p["id"] for p in hit["pairs"]}:
            hit["pairs"].append({"id": key, "how": how, "by": by["sha"], "by_title": by["title"], "at": by["time"],
                                 "hours": max(0, by["time"] - hit["time"]) / 3600, "code": list(code)[:8]})
    for c in changes:
        text = c["title"] + "\n" + c["body"]
        for sha in re.findall(r"(?:reverts commit |branch 'revert-)([0-9a-f]{7,40})", text, re.I):
            pair(owner.get(sha) or next((o for s, o in owner.items() if s.startswith(sha)), None), c, "reverted")
        for num in re.findall(r"\breverts? (?:merge request |pull request |mr |pr |[\w./-]+)?[#!-](\d+)\b", text, re.I):
            pair(by_number.get(num), c, "reverted")
        m = re.search(r'^revert(?:\([^)]*\))?:? "?(.+?)"?$', text, re.I | re.M)
        if m:
            pair(by_title.get(plain(m.group(1))), c, "reverted")
        for name in c["names"]:
            by_title[plain(name)] = c
        num = re.search(r"\(#(\d+)\)$", c["title"]) or re.search(r"See merge request \S*(?:!|merge_requests/)(\d+)", c["body"]) or re.search(r"^Merge pull request #(\d+)", c["body"])
        if num:
            by_number[num.group(1)] = c
    oldest = changes[0]["sha"]
    fixes = [c for c in changes[1:] if FIX.search(c["title"]) and not NOT_A_FIX.search(c["title"])]
    with concurrent.futures.ThreadPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
        for fix, hit in zip(fixes, pool.map(lambda c: fixed_lines(repo, c, oldest), fixes)):
            c = owner.get(hit[0]) if hit else None
            if c and 0 <= fix["time"] - c["time"] <= days * DAY:
                pair(c, fix, "fixed", hit[1])
    for c in changes:
        c["pairs"].sort(key=lambda p: p["at"])
        c["broke"] = next((p for p in c["pairs"] if p["id"] not in cleared), None)


# ---------- risk ----------
def glob_re(pattern):
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile("^" + out + "$")


def compile_map(risk):
    def part(name):
        return [(g.get("name", ""), [glob_re(p) for p in g.get("paths", [])]) for g in risk.get(name, [])]
    return {"high": part("high"), "medium": part("medium"), "low": part("low")}


def tier(files, cmap):
    """The change picks the tier: any high path makes it high, only-low paths make it low."""
    why = []
    for name, pats in cmap["high"]:
        hit = next((f for f in files if any(p.match(f) for p in pats)), None)
        if hit:
            why.append((name, hit))
    if why:
        return "high", why
    low, medium = ([p for _, pats in cmap.get(k, []) for p in pats] for k in ("low", "medium"))
    if files and all(any(p.match(f) for p in low) and not any(p.match(f) for p in medium) for f in files):
        return "low", []
    return "medium", []


def folder_of(path):
    """The glob for the folder a file sits in, three levels deep at most."""
    parts = path.split("/")[:-1]
    return "/".join(parts[:3]) + "/**" if len(parts) >= 3 else "/".join(parts) + "/*" if parts else ""


def draft_map(tracked, train):
    """Sensitive names in this repo, plus the folders that broke most in the older part of history."""
    high = []
    for name, pat in SENSITIVE:
        rx, paths = re.compile(pat, re.I), []
        for f in tracked:
            if not rx.search(f) or (name != "The rules agents follow" and name != "CI and releases" and not code_file(f)):
                continue
            parts, keep = f.split("/"), f
            for i in range(1, len(parts)):
                if rx.search("/".join(parts[:i]) + "/"):
                    keep = "/".join(parts[:i]) + "/**"
                    break
            if keep not in paths:
                paths.append(keep)
        if paths:
            high.append({"name": name, "paths": paths[:40], "why": "Costly to get wrong"})
    seen, bad = collections.Counter(), collections.Counter()
    for c in train:
        for d in {folder_of(f) for f in c["files"] if code_file(f)} - {""}:
            seen[d] += 1
            bad[d] += bool(c["broke"])
    base = sum(bool(c["broke"]) for c in train) / max(1, len(train))
    hot = [d for d in seen if bad[d] >= 3 and seen[d] >= 8 and bad[d] / seen[d] >= 2 * base]
    for d in sorted(hot, key=lambda d: -bad[d] / seen[d])[:5]:
        high.append({"name": "Breaks often: " + d.rstrip("/*"), "paths": [d], "why": f"{bad[d]} of {seen[d]} changes here needed a fix"})
    return {"version": 1, "people": dict(PEOPLE), "high": high, "medium": [], "low": [{"name": "Docs and pictures", "paths": list(LOW)}]}


def run_backtest(changes, risk):
    cmap = compile_map(risk)
    tiers = {t: {"changes": 0, "broke": 0} for t in PEOPLE}
    slipped = []
    for c in changes:
        if not c["files"]:
            continue
        t, _ = tier(c["files"], cmap)
        tiers[t]["changes"] += 1
        if c["broke"]:
            tiers[t]["broke"] += 1
            if t == "low":
                slipped.append({"sha": c["sha"][:10], "title": c["title"]})
    return {"changes": sum(x["changes"] for x in tiers.values()), "broke": sum(x["broke"] for x in tiers.values()),
            "tiers": tiers, "slipped": slipped[:10],
            "from": day(changes[0]["time"]) if changes else None, "to": day(changes[-1]["time"]) if changes else None}


def day(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d")


# ---------- the rest of the repo ----------
def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def items(lines):
    """Bullets and paragraphs with their first line number. Headings and code are left out."""
    out, fence, start = [], False, None
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith("```"):
            fence, start = not fence, None
        elif fence or not s or s.startswith("#"):
            start = None
        else:
            bullet = re.match(r"([-*+]|\d+[.)])\s+", s)
            if bullet or start is None:
                start = len(out)
                out.append([i, s[bullet.end():] if bullet else s])
            else:
                out[start][1] += " " + s
    return out


def rules_report(repo, tracked, since_days=180):
    files, rules, seen_text, words = [], [], set(), 0
    now = time.time()
    for f in tracked:
        full = os.path.join(repo, f)
        if not RULE_FILES.search(f) or os.path.islink(full):
            continue
        text = read(full)
        if not text.strip() or text in seen_text:
            continue
        seen_text.add(text)
        n = len(text.split())
        words += n
        files.append({"file": f, "words": n})
        meta, fence = {}, False
        lines = text.splitlines()
        cur = None
        for row in git("blame", "--line-porcelain", "HEAD", "--", f, repo=repo, check=False).splitlines():
            m = re.match(r"^([0-9a-f]{40}) \d+ (\d+)", row)
            if m:
                cur = {"sha": m.group(1)}
                meta[int(m.group(2))] = cur
            elif cur is not None and row.startswith("author-time "):
                cur["time"] = int(row[12:])
        for i, t in items(lines):
            if len(t) < 12 or not HARD_RULE.search(t):
                continue
            m = meta.get(i, {})
            rules.append({"file": f, "line": i, "text": t[:220], "sha": m.get("sha", ""), "added": day(m["time"]) if "time" in m else None})
    shas = {r["sha"] for r in rules if r["sha"]}
    agent = {s for s in shas if AGENT.search(git("show", "-s", "--format=%B%n%an <%ae>", s, repo=repo, check=False)) or
             AGENT_AUTHOR.search(git("show", "-s", "--format=%an <%ae>", s, repo=repo, check=False))}
    for r in rules:
        r["agent"] = r.pop("sha") in agent
    added = removed = 0
    if files:
        diff = git("log", "-p", "-U0", "--no-merges", "--format=", f"--since={since_days} days ago", "--", *[x["file"] for x in files], repo=repo, check=False)
        for line in diff.splitlines():
            if line[:3] in ("+++", "---") or line[:1] not in "+-" or len(line) < 14:
                continue
            if HARD_RULE.search(line) and not line[1:].lstrip().startswith("#"):
                added += line[0] == "+"
                removed += line[0] == "-"
    return {"files": files, "words": words, "rules": rules, "by_agents": sum(r["agent"] for r in rules),
            "added": added, "deleted": removed, "days": since_days, "checked": day(now)}


def owners_cover(repo, risk):
    """Which high-risk paths have no person who must look. A bot on the line can approve alone, so it doesn't count."""
    for p in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS", ".gitlab/CODEOWNERS"):
        text = read(os.path.join(repo, p))
        if text:
            break
    else:
        return None, []
    sections, default, optional = [[]], [], False
    for line in text.splitlines():
        line = line.split(" #", 1)[0].strip()
        head = re.match(r"(\^?)\[[^\]]+\](?:\[\d+\])?\s*(.*)$", line)
        if head:
            sections.append([])
            optional, default = bool(head.group(1)), head.group(2).split()
            continue
        if not line or line[0] in "#!" or optional:
            continue
        g, *names = line.split()
        g = g[1:] if g.startswith("/") else g if "/" in g.rstrip("/") else "**/" + g
        rx = [glob_re(g + "**")] if g.endswith("/") else [glob_re(g), glob_re(g + "/**")]
        sections[-1].append((rx, names or default))
    missing = []
    for path in dict.fromkeys(p for group in risk["high"] for p in group["paths"]):
        probe, ok = re.sub(r"\*+$", "x", path), False
        for rows in sections:
            names = next((n for rx, n in reversed(rows) if any(r.match(probe) for r in rx)), [])
            ok = ok or bool(names) and not any(re.search(r"\bbot\b|\[bot\]", n, re.I) for n in names)
        if not ok:
            missing.append(path)
    return p, missing


def look(repo, tracked):
    """Facts about the setup, from file names and text. The agent confirms them."""
    ci = [f for f in tracked if re.search(r"^\.github/workflows/.+\.ya?ml$|^\.gitlab-ci\.yml$|^\.gitlab/ci/.+\.ya?ml$|^\.circleci/config\.yml$|^Jenkinsfile$|^azure-pipelines\.yml$|^\.buildkite/", f)]
    ci_text = "\n".join(read(os.path.join(repo, f)) for f in ci)
    test_cmd = re.search(r"[^\n]*\b(npm (run )?test|pnpm [^\n]*test|yarn [^\n]*test|bun test|pytest|unittest|go test|gotestsum|cargo (test|nextest)|make ([a-z]+-)*test|rspec|phpunit|mvn [^\n]*(test|verify)|gradle[^\n]*test|vitest|jest|playwright)\b[^\n]*", ci_text)
    on_pr = bool(re.search(r"\bpull_request\b|merge_request|merge_group|CI_MERGE_REQUEST", ci_text)) or any(".gitlab" in f or "circleci" in f for f in ci)
    review = {}
    for f in tracked:
        if re.search(r"(^|/)REVIEW(ING)?\.md$|(^|/)\.claude/(commands|agents|skills)/.*review.*\.md$|(^|/)CLAUDE\.md$|(^|/)AGENTS\.md$|\.gitlab/duo/", f, re.I) or f in ci:
            t = read(os.path.join(repo, f))
            m = re.search(r"[^\n]*(?:round|pass|iteration)s?\b[^\n]*\b(?:stop|max|maximum|cap|limit|at most)\b[^\n]*|[^\n]*\b(?:stop|max|maximum|cap|limit|at most)\b[^\n]*(?:review )?(?:round|iteration)s?\b[^\n]*", t, re.I)
            if m and re.search("review", t, re.I) and f not in ci:
                review["cap"] = {"file": f, "line": m.group(0).strip()[:160]}
            if re.search(r"(^|/)REVIEW(ING)?\.md$", f, re.I):
                review["file"] = f
    template = next((f for f in tracked if re.search(r"pull_request_template|merge_request_templates/", f, re.I)), None)
    ttext = read(os.path.join(repo, template)) if template else ""
    return {
        "ci": ci[:10], "ci_on_pr": on_pr, "ci_test": test_cmd.group(0).strip()[:140] if test_cmd else None,
        "ci_merge_queue": "merge_group" in ci_text or "merge_train" in ci_text.lower(),
        "tests": sum(bool(TESTS.search(f)) for f in tracked),
        "verify": next((f for f in tracked if re.search(r"(^|/)\.(claude|agents|cursor)/skills/(verify|run)[^/]*/SKILL\.md$", f)), None),
        "review": review,
        "template": template, "template_asks": [w for w, rx in (("testing", r"test"), ("risk", r"risk"), ("undo", r"revert|roll ?back|undo")) if re.search(rx, ttext, re.I)],
        "flags": sorted({m for f in tracked if f.endswith((".json", ".toml", ".mod", ".txt", ".yml", ".yaml", ".lock"))and "/" not in f
                         for m in re.findall(r"launchdarkly|statsig|unleash|flagsmith|posthog|growthbook|openfeature|flipper", read(os.path.join(repo, f)), re.I)}),
        "policy": next((f for f in tracked if f.endswith(".claude/approvals.yml")), None),
    }


def activity(changes, days=90):
    cut = time.time() - days * DAY
    recent = [c for c in changes if c["time"] >= cut]
    agent = [c for c in recent if c["agent"]]
    per_day = collections.Counter(day(c["time"]) for c in recent)
    busiest = per_day.most_common(1)[0] if per_day else (None, 0)
    hours = sorted(c["broke"]["hours"] for c in changes if c["broke"])
    return {"days": days, "changes": len(recent), "by_agents": len(agent), "busiest_day": busiest[0], "busiest": busiest[1],
            "hours_to_fix": round(statistics.median(hours), 1) if hours else None}


# ---------- commands ----------
def save(name, data):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return path


def load(name, default=None):
    path = os.path.join(OUT, name)
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except ValueError as e:
        raise SystemExit(f"{path} is not valid JSON: {e}")


def split(changes):
    """Older 70% to build the map, newest 30% to test it. Never test on what you learned from."""
    cut = int(len(changes) * 0.7)
    return changes[:cut], changes[cut:]


def settled(changes, days):
    """Drop changes too new to know if they broke."""
    end = time.time() - days * DAY
    return [c for c in changes if c["time"] <= end]


def load_history(a):
    # What you chose for audit carries over to backtest and blind.
    last = load("audit.json", {}) if a.cmd != "audit" else {}
    a.months, a.days = a.months or last.get("months", 12), a.days or last.get("days", 14)
    ref = a.ref or last.get("branch") or main_branch()
    changes = history(".", ref, a.months)
    mark_broken(".", changes, a.days, set(load("not-broken.json", [])))
    return ref, changes


def judge(facts, act, bt, rules, cover):
    p = {}
    owners, missing = cover
    p[1] = ("check", f"{act['by_agents']} of your last {act['changes']} changes are signed by an agent. Up to {act['busiest']} landed in one day. Ask how tasks get handed out.")
    if not facts["tests"]:
        p[2] = ("fix", "No tests found. An agent can say it's done and nothing checks.")
    elif not facts["ci"] or not facts["ci_on_pr"]:
        p[2] = ("fix", f"{facts['tests']} test files, but nothing runs them on every pull request.")
    elif not facts["ci_test"]:
        p[2] = ("check", f"CI runs on pull requests ({facts['ci'][0]}), but no test command was found in it.")
    elif not facts["verify"]:
        p[2] = ("fix", "CI runs your tests. Nothing tells an agent how to start the app and use it like a person.")
    else:
        p[2] = ("pass", f"CI runs your tests on every pull request, and {facts['verify']} tells agents how to run it.")
    if owners is None:
        p[3] = ("fix", "No CODEOWNERS file. A login change and a typo get the same review.")
    elif missing:
        p[3] = ("fix", f"{owners} lets {len(missing)} risky path{'s' * (len(missing) != 1)} through without a person, like {missing[0]}. No owner, or a bot can approve.")
    else:
        p[3] = ("pass", f"{owners} names an owner for every risky path we found.")
    cap = facts["review"].get("cap")
    p[4] = ("pass", f"{cap['file']} says: \"{cap['line']}\"") if cap else ("fix", "Nothing tells your AI reviewer when to stop.")
    p[5] = ("check", (f"When a change broke, the fix took {human_hours(act['hours_to_fix'])} (median). " if act["hours_to_fix"] is not None else "") +
            "Look for a drill in the last 90 days.")
    n = len(rules["rules"])
    if not rules["files"]:
        p[6] = ("skip", "No rules file yet, so nothing to clean up.")
    elif n > 25 or (rules["added"] >= 10 and rules["added"] >= 5 * max(1, rules["deleted"])):
        p[6] = ("fix", f"{n} hard rules, {rules['words']:,} words. In {rules['days']} days you added {rules['added']} and deleted {rules['deleted']}.")
    else:
        p[6] = ("pass", f"{n} hard rules, {rules['words']:,} words. In {rules['days']} days you added {rules['added']} and deleted {rules['deleted']}.")
    p[7] = ("check", "Time one real job with 1 agent, then with 4.")
    return {str(k): {"status": s, "evidence": e} for k, (s, e) in p.items()}


def human_hours(h):
    return "?" if h is None else f"{max(1, round(h * 60))} minutes" if h < 1 else f"{round(h)} hours" if h < 48 else f"{round(h / 24)} days"


def cmd_audit(a):
    repo = root()
    os.chdir(repo)
    print("Reading your history...", file=sys.stderr)
    ref, changes = load_history(a)
    tracked = [f for f in git("ls-files", "-z").split("\0") if f and not f.startswith("ai-spending-limits/")]
    old = settled(changes, a.days)
    train, test = split(old)
    existing, before = load("risk.json"), load("audit.json", {}).get("draft")
    edited = bool(existing) and existing != before
    draft = draft_map(tracked, train)
    risk = existing if edited else draft
    if not edited:
        save("risk.json", risk)
    bt = run_backtest(test, risk)
    # A map edited by hand may already know the newer changes. Say so in the report.
    bt["edited"] = edited
    rules = rules_report(".", tracked)
    facts = look(".", tracked)
    act = activity(changes)
    cover = owners_cover(".", risk)
    name = os.path.basename(repo)
    # Examples come from the older part only, so risk.md can use them without leaking the blind test.
    broke = [c for c in old if c["broke"]]
    by_agent = [c for c in old if c["agent"]]
    data = {"version": VERSION, "repo": name, "branch": ref, "checked": day(time.time()), "months": a.months, "days": a.days, "since": day(old[0]["time"]) if old else None,
            "changes": len(old), "broke": len(broke), "reverted": sum(c["broke"]["how"] == "reverted" for c in broke),
            "agent_changes": len(by_agent), "agent_broke": sum(bool(c["broke"]) for c in by_agent),
            "checked_pairs": os.path.exists(os.path.join(OUT, "not-broken.json")), "examples": [{"sha": c["sha"][:10], "title": c["title"], "how": c["broke"]["how"], "by": c["broke"]["by"][:10],
                          "hours": round(c["broke"]["hours"], 1)} for c in [c for c in train if c["broke"]][-15:]],
            "activity": act, "facts": facts, "owners": {"file": cover[0], "missing": cover[1]}, "rules": rules, "backtest": bt, "draft": draft,
            "points": judge(facts, act, bt, rules, cover)}
    save("audit.json", data)
    save("pairs-old.md", pairs_text(train, "Older"))
    save("pairs-new.md", pairs_text(test, "Newer"))
    ignore_self()
    print(f"{name}: {len(old)} changes read, {len(broke)} broke ({data['reverted']} reverted, the rest fixed within {a.days} days).")
    if len(old) < 50:
        print("Under 50 changes: treat every percentage as a hint.")
    if git("rev-parse", "--is-shallow-repository").strip() == "true":
        print(f"This clone is shallow: history starts on {day(changes[0]['time']) if changes else '?'}. Run git fetch --unshallow for the rest.")
    print(f"Wrote audit.json, risk.json, pairs-old.md and pairs-new.md in {OUT}/")
    for k, v in data["points"].items():
        print(f"{k}  {STEPS[int(k)]:<36}{v['status'].upper()}\n   {v['evidence']}")
    print_backtest(bt)


def pairs_text(changes, which):
    rows = [(c, p) for c in changes for p in c["pairs"]]
    o = [f"# Did these really break? {which} changes, {len(rows)} pairs", "",
         "Each change, and the fix that came after it. Did the fix repair something the change got wrong? If not, it's a false alarm.",
         "Add the id of every false alarm to ai-spending-limits/changes/not-broken.json, like [\"1234567890-abcdef1234\"].", ""]
    for c, p in reversed(rows):
        o += [f"## {p['id']}", f"Change: {c['title']}", f"{p['how'].capitalize()} after {human_hours(p['hours'])}: {p['by_title']}"]
        o += (["```", *p["code"], "```"] if p["code"] else []) + [""]
    return "\n".join(o)


def ignore_self():
    """Keep our own folder out of their commits without touching their .gitignore."""
    path = os.path.join(OUT, ".gitignore")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write("*\n")


def pct(a, b):
    return f"{round(100 * a / b)}%" if b else "0%"


def print_backtest(bt):
    print(f"\nRISK MAP, tried on {bt['changes']} changes it never saw ({bt['from']} to {bt['to']})" if not bt.get("edited")
          else f"\nRISK MAP, tried on {bt['changes']} newer changes ({bt['from']} to {bt['to']})")
    for t in ("high", "medium", "low"):
        x = bt["tiers"][t]
        print(f"   {t:<8}{PEOPLE[t]} people   {x['changes']:>5} changes ({pct(x['changes'], bt['changes'])})   {x['broke']:>4} of {bt['broke']} that broke")
    for s in bt["slipped"]:
        print(f"   Nobody would have looked at: {s['sha']} {s['title'][:70]}")


def cmd_backtest(a):
    os.chdir(root())
    risk = load("risk.json")
    if not risk:
        raise SystemExit("No risk.json yet. Run audit first.")
    _, changes = load_history(a)
    _, test = split(settled(changes, a.days))
    data = load("audit.json")
    bt = dict(run_backtest(test, risk), edited=not data or risk != data.get("draft"))
    if data:
        data["backtest"] = bt
        save("audit.json", data)
    print_backtest(bt)


def cmd_risk(a):
    os.chdir(root())
    base = a.base or main_branch()
    fork = git("merge-base", base, "HEAD", check=False).strip() or base
    # Read the map from the base branch when it lives there, so a change can't loosen its own check.
    text = next((t for p in (a.map, f"{OUT}/risk.json", ".ai-spending-limits/risk.json") if p
                 for t in [git("show", f"{base}:{p}", check=False)] if t), "")
    where = f"from {base}"
    if not text:
        text, where = read(a.map or os.path.join(OUT, "risk.json")), "from your working copy, not reviewed yet"
    if not text:
        raise SystemExit("No risk.json. Run audit first.")
    risk = json.loads(text)
    files = [f for f in git("diff", "--name-only", "--no-renames", "-z", fork, *(["HEAD"] if a.committed else [])).split("\0") if f]
    if not a.committed:
        files += [f for f in git("ls-files", "-o", "--exclude-standard", "-z").split("\0") if f]
    if not files:
        print("No changes against " + base)
        return
    t, why = tier(files, compile_map(risk))
    people = risk.get("people", PEOPLE).get(t, PEOPLE[t])
    if a.json:
        print(json.dumps({"tier": t, "people": people, "files": len(files), "why": [{"name": n, "file": f} for n, f in why], "map": where}))
        return
    who = {0: "Nobody, once every check is green", 1: "1 person. The author counts"}.get(people, f"{people} people. The author counts as one")
    print(f"{t.upper()}   {len(files)} file{'s' * (len(files) != 1)} against {base}\nWho looks: {who}")
    for n, f in why:
        print(f"  {n}: {f}")
    print(f"Map: {where}")


BLIND = "blind"


def cmd_blind(a):
    os.chdir(root())
    _, changes = load_history(a)
    _, test = split(settled(changes, a.days))
    pool = [c for c in test if any(code_file(f) for f in c["files"]) and c["size"] <= 1500]
    rng = random.Random(a.seed)
    bad = [c for c in pool if c["broke"]]
    huge = sum(bool(c["broke"]) for c in test) - len(bad)
    # A fix sitting next to the change it repairs gives the answer away, so fixes of picked changes stay out.
    fixes = {p["by"] for c in test for p in c["pairs"]}
    bad = [c for c in bad if c["sha"] not in fixes] if sum(c["sha"] not in fixes for c in bad) >= 5 else bad
    # Match each broken change with a clean one of about the same size, so size alone gives nothing away.
    bad = rng.sample(bad, min(len(bad), a.count // 2))
    good, left = [], [c for c in pool if not c["pairs"] and c["sha"] not in fixes]
    for c in bad:
        if left:
            m = min(left, key=lambda x: abs(x["size"] - c["size"]))
            left.remove(m)
            good.append(m)
    if len(bad) < 5:
        raise SystemExit(f"Only {len(bad)} changes broke in the test period. Too few to test on. Try --months 24 or --days 30.")
    picked = bad + good
    if len(picked) < a.count or huge:
        print(f"You asked for {a.count}. Only {len(bad)} broken changes could be used" + (f", and {huge} were too big to read" if huge else "") + ". Fewer than 10 is a hint, not proof.")
    rng.shuffle(picked)
    key = {}
    folder = os.path.join(OUT, BLIND)
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        if re.fullmatch(r"\d\d\.diff", old):
            os.remove(os.path.join(folder, old))
    for i, c in enumerate(picked, 1):
        diff = git("diff", "--no-renames", "--stat", "-p", c["sha"] + "^", c["sha"], check=False).splitlines()
        cut = "" if len(diff) <= 400 else f"\n[{len(diff) - 400} more lines]"
        save(f"{BLIND}/{i:02d}.diff", c["title"] + "\n\n" + "\n".join(diff[:400]) + cut + "\n")
        key[f"{i:02d}"] = {"broke": bool(c["broke"]), "sha": c["sha"][:10], "title": c["title"]}
    # The answers go outside the folder the agent reads.
    save("blind-key.json", key)
    print(f"{len(picked)} past changes in {folder}/, {len(bad)} of them broke. The answers are in {OUT}/blind-key.json: the agent that sorts them must not open it, or git log.\n"
          f"Save its answers in {OUT}/blind-answers.json as {{\"01\": \"HIGH\", \"02\": \"LOW\"}}, then run score.")


def cmd_score(a):
    os.chdir(root())
    key, ans = load("blind-key.json"), load("blind-answers.json")
    if not key or not ans:
        raise SystemExit("Run blind first, then save the answers in " + OUT + "/blind-answers.json")
    got = {k: str(v).strip().upper() for k, v in ans.items() if k in key}
    wrong = [k for k, v in got.items() if v not in ("LOW", "HIGH")]
    if wrong:
        raise SystemExit("Answers must be LOW or HIGH. Check " + ", ".join(sorted(wrong)[:10]))
    bad = [k for k in got if key[k]["broke"]]
    good = [k for k in got if not key[k]["broke"]]
    res = {"answered": len(got), "asked": len(key), "broke": len(bad), "caught": sum(got[k] == "HIGH" for k in bad),
           "clean": len(good), "flagged": sum(got[k] == "HIGH" for k in good),
           "missed": [key[k] for k in bad if got[k] == "LOW"]}
    save("blind.json", res)
    print(f"Caught {res['caught']} of {res['broke']} changes that broke. Sent {res['flagged']} of {res['clean']} clean ones to a person too.")
    if res["caught"] * res["clean"] <= res["flagged"] * res["broke"]:
        print("That's no better than guessing. Don't let this prompt wave anything through.")
    for m in res["missed"]:
        print(f"   Missed: {m['sha']} {m['title'][:70]}")
    if len(got) < len(key):
        print(f"{len(key) - len(got)} not answered.")


# ---------- one owner per task ----------
def db():
    os.makedirs(OUT, exist_ok=True)
    ignore_self()
    con = sqlite3.connect(os.path.join(OUT, "tasks.db"), timeout=30, isolation_level=None)
    con.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, owner TEXT, expires REAL, done REAL, tries INTEGER NOT NULL DEFAULT 0)")
    return con


def cmd_task(a):
    # Worktrees share one list: it lives next to the main checkout's .git.
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir", check=False).strip()
    if common:
        os.chdir(os.path.dirname(common) if common.endswith("/.git") else root())
    con, now = db(), time.time()
    if a.action == "add":
        if not a.words:
            raise SystemExit('Say what the task is: task add "Fix the login redirect"')
        for title in a.words:
            cur = con.execute("INSERT INTO tasks (title) VALUES (?)", (title,))
            print(f"{cur.lastrowid}  {title}")
    elif a.action == "claim":
        if not a.by:
            raise SystemExit("Say who you are: task claim --as agent-1")
        want = int(a.words[0]) if a.words else None
        row = con.execute(
            "UPDATE tasks SET owner = ?, expires = ?, tries = tries + 1 WHERE id = (SELECT id FROM tasks WHERE done IS NULL "
            "AND (owner IS NULL OR expires < ? OR owner = ?) AND (? IS NULL OR id = ?) ORDER BY owner IS NOT ?, id LIMIT 1) RETURNING id, title, tries",
            (a.by, now + a.minutes * 60, now, a.by, want, want, a.by)).fetchone()
        if not row:
            print("NOTHING FREE. Don't start work." if want is None else f"Task {want} is taken or done. Don't start it.")
            sys.exit(3)
        print(f"YOURS for {a.minutes} minutes: {row[0]}  {row[1]}" + ("\nClaim again before time runs out to keep it." if a.minutes < 60 else ""))
        if row[2] > 3:
            print(f"Claimed {row[2]} times and never finished. Stop and ask a person.")
    elif a.action == "done":
        if not a.words or not a.by:
            raise SystemExit("Say which task and who you are: task done 3 --as agent-1")
        n = con.execute("UPDATE tasks SET done = ? WHERE id = ? AND owner = ? AND done IS NULL", (now, int(a.words[0]), a.by)).rowcount
        if not n:
            print("Not yours any more. Someone else has it, or it's done. Don't merge your copy.")
            sys.exit(3)
        print("Done.")
    else:
        for i, title, owner, exp, done, _ in con.execute("SELECT * FROM tasks ORDER BY id"):
            state = "done" if done else "free" if not owner else f"{owner}, {round((exp - now) / 60)} min left" if exp > now else f"free again, {owner} went quiet"
            print(f"{i}  {title}   [{state}]")


# ---------- old next to new ----------
def first_diff(a, b):
    if a == b:
        return None
    n = min(len(a), len(b))
    return next((i for i in range(n) if a[i] != b[i]), n)


def run_one(cmd, data, limit):
    try:
        p = subprocess.run(shlex.split(cmd), input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=limit)
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired:
        return "timeout", b""


def cmd_compare(a):
    if os.path.isdir(a.inputs):
        cases = [(f, open(os.path.join(a.inputs, f), "rb").read()) for f in sorted(os.listdir(a.inputs)) if os.path.isfile(os.path.join(a.inputs, f))]
    else:
        with open(a.inputs, "rb") as f:
            cases = [(f"line {i}", x + b"\n") for i, x in enumerate(f.read().splitlines(), 1) if x.strip()]
    if not cases:
        raise SystemExit("No inputs found in " + a.inputs)
    groups, same, noisy = collections.OrderedDict(), 0, []

    def pair(case):
        old = run_one(a.old, case[1], a.timeout)
        new = run_one(a.new, case[1], a.timeout)
        # A program that disagrees with itself can't be used to judge the new one.
        shaky = old != new and run_one(a.old, case[1], a.timeout) != old
        return case[0], old, new, shaky
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for name, old, new, shaky in pool.map(pair, cases):
            if old == new:
                same += 1
            elif shaky:
                noisy.append(name)
            else:
                at = first_diff(old[1], new[1])
                if old[0] != new[0]:
                    print_key = f"exit code {old[0]} became {new[0]}"
                else:
                    line = old[1][:at].count(b"\n") + 1
                    print_key = f"line {line}, length {len(new[1]) - len(old[1]):+d}"
                groups.setdefault(print_key, []).append((name, at, old[1], new[1]))
    judged = len(cases) - len(noisy)
    print(f"{same} of {judged} inputs match ({pct(same, judged)}). {len(groups)} kind{'s' * (len(groups) != 1)} of difference.")
    for k, rows in sorted(groups.items(), key=lambda x: -len(x[1])):
        name, at, o, n = rows[0]
        print(f"\n{len(rows)}x  {k}\n   first seen on {name}")
        if at is not None:
            s = max(0, at - 20)
            print(f"   old: {o[s:at + 40]!r}\n   new: {n[s:at + 40]!r}")
    if noisy:
        print(f"\nLeft out {len(noisy)}: the old version gives a different answer each time ({', '.join(noisy[:5])}). Fix the clock, the seed or the order first.")
    sys.exit(1 if groups else 0)


# ---------- more agents? ----------
def scale_factor(t1, t2, n1=1, n2=4):
    return math.log(t1 / t2) / math.log(n2 / n1)


def cmd_scale(a):
    if min(a.one, a.many) <= 0 or a.agents[0] >= a.agents[1] or a.agents[0] < 1:
        raise SystemExit("Give two times above 0, and the smaller team first.")
    k = scale_factor(a.one, a.many, *a.agents)
    ten = 10 ** k
    cost = a.many * a.agents[1] / (a.one * a.agents[0])
    save("scale.json", {"one": a.one, "many": a.many, "agents": a.agents, "factor": round(k, 2), "ten": round(ten, 1), "cost": round(cost, 1)})
    print(f"Factor {k:.2f}. 10x the agents would be about {ten:.1f}x faster, if it keeps scaling like this.\nYou used {cost:.1f}x the agent time to get there.")
    print("Splits well. Add agents." if k >= 0.8 else "Adding agents helps a bit. Split the job better first." if k >= 0.4 else
          "Stay small. Agents are waiting on each other." if k > 0 else "More agents made it slower. Go back.")
    print("One try each is noisy. Repeat it before you spend real money.")


# ---------- report ----------
def merged():
    data = load("audit.json")
    if not data:
        raise SystemExit("Run audit first.")
    f, notes = load("findings.json", {}), []
    points = data["points"]
    for k, v in (f.get("points") or {}).items():
        if k not in points or v.get("status") not in STATUSES:
            notes.append(f"Ignored step {k}: not a step from 1 to 7, or the status isn't pass, fix, check or skip.")
        elif v["status"] in ("pass", "fix") and not v.get("evidence"):
            notes.append(f"Step {k} says {v['status']} with no evidence, so it stays {points[k]['status']}.")
        else:
            points[k] = {**points[k], **v}
    first = [x for x in f.get("fix_first") or [] if x.get("title")][:3]
    dele = []
    for r in f.get("delete_rules") or []:
        path, _, line = str(r.get("where", "")).rpartition(":")
        if path and line.isdigit() and os.path.exists(path) and int(line) <= len(read(path).splitlines()):
            dele.append(r)
        else:
            notes.append(f"Dropped a rule to delete: {r.get('where')!r} doesn't point to a line that exists.")
    files = []
    for path in f.get("files") or []:
        if os.path.exists(os.path.join(OUT, path.get("file", ""))):
            files.append(path)
        else:
            notes.append(f"Dropped {path.get('file')}: the file isn't there.")
    return data, points, first, dele, files, notes


def wrap(text, indent, width=46):
    return textwrap.wrap(text, width - indent, break_long_words=False, break_on_hyphens=False) or [""]


def cmd_report(a):
    os.chdir(root())
    d, points, first, dele, files, notes = merged()
    bt, blind, scale, rules = d["backtest"], load("blind.json"), load("scale.json"), d["rules"]
    counts = [p["status"] for p in points.values() if p["status"] != "skip"]
    score = f"{counts.count('pass')} of {len(counts)}"
    t = [f"YOUR CHANGES   {d['repo']}   {score}", ""]
    for k, v in points.items():
        t.append(f"{k}  {STEPS[int(k)]:<36}{'-' if v['status'] == 'skip' else v['status'].upper()}")
    if first:
        t += ["", "FIX FIRST"]
        for i, x in enumerate(first, 1):
            rows = wrap(x["title"], 3)
            t += [f"{i}  {rows[0]}"] + ["   " + r for r in rows[1:]]
    t += ["", f"WHAT BROKE, since {d['since']}" + ("" if d.get("checked_pairs") else " (not checked)"), f"{d['broke']} of {d['changes']} changes ({pct(d['broke'], d['changes'])})",
          f"   {'Reverted':<18}{d['reverted']}", f"   {'Fixed in ' + str(d['days']) + ' days':<18}{d['broke'] - d['reverted']}"]
    if d["activity"]["hours_to_fix"] is not None:
        t.append(f"   Median time to the fix: {human_hours(d['activity']['hours_to_fix'])}")
    if d["agent_changes"] >= 100:
        other, ob = d["changes"] - d["agent_changes"], d["broke"] - d["agent_broke"]
        t += [f"   Signed by an agent   {pct(d['agent_broke'], d['agent_changes'])} of {d['agent_changes']}", f"   All the others       {pct(ob, other)} of {other}"]
    t += ["", "WHO HAS TO LOOK, if you used this map", f"Tried on {bt['changes']} past changes" + ("" if bt.get("edited") else " it never saw"),
          "         People  Changes   Broke"]
    for name in ("high", "medium", "low"):
        x = bt["tiers"][name]
        t.append(f"{name.capitalize():<9}{PEOPLE[name]:<8}{x['changes']} ({pct(x['changes'], bt['changes'])})".ljust(27) + f"{x['broke']} of {bt['broke']}")
    if blind:
        t += ["", "BLIND TEST, an agent sorts old changes",
              f"Broken ones it caught      {blind['caught']} of {blind['broke']}", f"Clean ones it held up      {blind['flagged']} of {blind['clean']}"]
    if rules["files"]:
        t += ["", "YOUR RULES", f"{len(rules['rules'])} hard rules in {len(rules['files'])} file{'s' * (len(rules['files']) != 1)}, {rules['words']:,} words",
              f"   Written with an agent   {rules['by_agents']}", f"   Added in {rules['days']} days       {rules['added']}", f"   Deleted in {rules['days']} days     {rules['deleted']}"]
    if dele:
        t += ["", "RULES TO DELETE"]
        for r in dele[:8]:
            rows = wrap(r.get("rule", ""), 3)
            t += [f"-  {rows[0]}"] + ["   " + x for x in rows[1:]] + [f"   {r['where']}"] + ["   " + x for x in wrap(r.get("why", ""), 3)]
    if scale:
        t += ["", "MORE AGENTS?", f"{scale['agents'][0]} agent: {scale['one']:g} min. {scale['agents'][1]} agents: {scale['many']:g} min.", f"Factor {scale['factor']}. 10x agents, about {scale['ten']}x faster"]
    if files:
        t += ["", "READY TO USE"]
        for x in files:
            t += [x["file"]] + ["   " + r for r in wrap(x.get("what", ""), 3)]
    text = "\n".join(t)
    save("report.md", markdown(d, points, score, first, dele, files, blind, scale))
    save("report.html", page(d, points, score, text, first))
    print(text + f"\n\nReport: {OUT}/report.html")
    for n in notes:
        print("Note: " + n)


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def markdown(d, points, score, first, dele, files, blind, scale):
    bt, o = d["backtest"], []
    o += [f"# {d['repo']}: {score}", "", f"Checked on {d['checked']} with ai-spending-limits, on `{d['branch']}`.", ""]
    if first:
        o += ["## Fix these first", ""] + [f"{i}. **{x['title']}** {x.get('why', '')}" for i, x in enumerate(first, 1)] + [""]
    o += ["## The 7 steps", "", "| | Step | Result | What we saw |", "|---|---|---|---|"]
    o += [f"| {k} | {STEPS[int(k)]} | {'Not needed' if v['status'] == 'skip' else v['status'].upper()} | {cell(v['evidence'])} |" for k, v in points.items()]
    o += ["", "## What broke", "", f"{d['broke']} of {d['changes']} changes since {d['since']}: {d['reverted']} reverted, {d['broke'] - d['reverted']} repaired by a fix within {d['days']} days. " +
          ("Each pair was read and the false alarms taken out. " if d.get("checked_pairs") else "Nobody has read the pairs yet, so expect false alarms. ") + "A quick fix is not always a disaster, so read this as \"needed a second look\". Some examples, from the older part of your history:", "", "| Change | What happened | After |", "|---|---|---|"]
    o += [f"| {e['sha']} {cell(e['title'])} | {e['how']} by {e['by']} | {human_hours(e['hours'])} |" for e in d["examples"]]
    o += ["", "## Who has to look, if you used this map", "",
          f"[risk.json](risk.json), tried on {bt['changes']} changes from {bt['from']} to {bt['to']}. " +
          ("You edited the map, so this shows how it fits your past, not how it will do next." if bt.get("edited") else "The map was built on older changes only."),
          "", "| Risk | People | Changes | Of the ones that broke |", "|---|---|---|---|"]
    o += [f"| {n.capitalize()} | {PEOPLE[n]} | {bt['tiers'][n]['changes']} ({pct(bt['tiers'][n]['changes'], bt['changes'])}) | {bt['tiers'][n]['broke']} of {bt['broke']} |" for n in ("high", "medium", "low")]
    if bt["slipped"]:
        o += ["", "Broke, and nobody would have looked:", ""] + [f"- {s['sha']} {s['title']}" for s in bt["slipped"]]
    if blind:
        o += ["", "## Blind test", "", f"A fresh agent sorted {blind['answered']} past changes without knowing which broke. It caught {blind['caught']} of {blind['broke']} and held up {blind['flagged']} of {blind['clean']} clean ones.", ""]
        o += [f"- Missed: {m['sha']} {m['title']}" for m in blind["missed"]]
    r = d["rules"]
    if r["rules"]:
        o += ["", "## Your rules", "", f"{len(r['rules'])} hard rules, {r['words']:,} words. Added in {r['days']} days: {r['added']}. Deleted: {r['deleted']}.", "", "| Rule | Where | Since | Written with an agent |", "|---|---|---|---|"]
        o += [f"| {cell(x['text'])} | {x['file']}:{x['line']} | {x['added']} | {'Yes' if x['agent'] else 'No'} |" for x in r["rules"]]
    if dele:
        o += ["", "## Rules to delete", ""] + [f"- `{x['where']}` {x.get('rule', '')}. {x.get('why', '')}" for x in dele]
    if scale:
        o += ["", "## More agents?", "", f"Factor {scale['factor']}: ten times the agents would be about {scale['ten']} times faster."]
    if files:
        o += ["", "## Ready to use", ""] + [f"- [{x['file']}]({x['file']}) {x.get('what', '')}" for x in files]
    return "\n".join(o) + "\n"


CSS = """:root{--l:#dfe2ee;--g:#0b6b3f;--r:#c3271b}*{box-sizing:border-box}body{margin:0;font-size:17px;line-height:1.5}h1{font-size:60px;line-height:1.05;letter-spacing:-.03em;margin:0}h2{font-size:26px;margin:40px 0 8px;letter-spacing:-.015em}p{margin:2px 0}
table{border-collapse:collapse;width:100%}td{border-top:1px solid var(--l);padding:12px 8px 12px 0;vertical-align:top;overflow-wrap:anywhere}td:last-child{text-align:right;white-space:nowrap}i{font-style:normal;font-weight:600;text-transform:capitalize}.pass i{color:var(--g)}.fix i{color:var(--r)}
li{margin:0 0 12px}pre{white-space:pre-wrap;font:15px/1.55 ui-monospace,Menlo,monospace;border-top:1px solid var(--l);padding-top:20px}
:root{color-scheme:light}body{background:#e6cfba linear-gradient(180deg,#344b9e 150px,#8f94bd 620px,#e6cfba 1100px) no-repeat;color:#14161f;padding:0 16px;font-family:"SF Pro Text",-apple-system,BlinkMacSystemFont,Inter,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
h1,h2,h3{font-family:"SF Pro Display",-apple-system,BlinkMacSystemFont,Inter,"Segoe UI",sans-serif}main{background:#fff;position:relative;max-width:900px;margin:136px auto 64px;padding:48px 52px}a{color:#2b3ae6}
.bot{position:absolute;left:36px;top:-94px;width:104px;height:104px;transform:rotate(-4deg)}
@media(max-width:600px){body{padding:0 10px}main{margin-top:108px;padding:30px 20px}.bot{left:16px;top:-75px;width:84px;height:84px}}
@media print{body{background:#fff}.bot{display:none}main{margin:0;padding:0}}
"""
BOT = '''<svg class=bot viewBox="0 0 18 18" aria-hidden=true><defs><linearGradient id=g x1=".2" x2=".75" y2="1"><stop stop-color="#ff9892"/><stop offset=".52" stop-color="#f45e59"/><stop offset="1" stop-color="#cc373e"/></linearGradient></defs><g fill="url(#g)"><path d="M9 1.15 16.3 3.8V9.4c0 3.9-3 6.6-7.3 7.6C4.8 16 1.7 13.3 1.7 9.4V3.8Z"/></g><g fill="#15131c"><circle cx="6.4" cy="8.35" r="1.29"/><circle cx="11.6" cy="8.35" r="1.29"/></g></svg>'''


def page(d, points, score, text, first):
    e = html.escape
    rows = "".join(f"<tr class={v['status']}><td>{k}<td><b>{e(STEPS[int(k)])}</b><p>{e(v['evidence'])}<td><i>{'n/a' if v['status'] == 'skip' else v['status']}</i>" for k, v in points.items())
    fix = "".join(f"<li><b>{e(x['title'])}</b><p>{e(x.get('why', ''))}" for x in first)
    body = text.split("\n\n", 2)[2] if first and text.count("\n\n") > 1 else text.split("\n\n", 1)[1]
    body = body[body.index("WHAT BROKE"):] if "WHAT BROKE" in body else body
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>{e(d['repo'])}: {score}</title>
<style>{CSS}</style>
<main>{BOT}<p>{e(d['repo'])}, {d['checked']}<h1>{score}</h1>{'<h2>Fix first</h2><ol>' + fix + '</ol>' if fix else ''}<h2>The 7 steps</h2><table>{rows}</table><h2>The numbers</h2><pre>{e(body)}</pre></main>
"""


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    def hist(name, fn):
        s = sub.add_parser(name)
        s.add_argument("--ref", help="branch to read, default is your main branch")
        s.add_argument("--months", type=int, help="how far back, default 12")
        s.add_argument("--days", type=int, help="a fix this soon after a change counts as broken, default 14")
        s.set_defaults(fn=fn)
        return s
    hist("audit", cmd_audit)
    hist("backtest", cmd_backtest)
    s = hist("blind", cmd_blind)
    s.add_argument("--count", type=int, default=40)
    s.add_argument("--seed", type=int, default=1)
    sub.add_parser("score").set_defaults(fn=cmd_score)
    s = sub.add_parser("risk")
    s.add_argument("base", nargs="?")
    s.add_argument("--map", help="path of risk.json inside the repo")
    s.add_argument("--committed", action="store_true", help="ignore uncommitted files")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_risk)
    s = sub.add_parser("task")
    s.add_argument("action", choices=("add", "claim", "done", "list"))
    s.add_argument("words", nargs="*")
    s.add_argument("--as", dest="by")
    s.add_argument("--minutes", type=float, default=30)
    s.set_defaults(fn=cmd_task)
    s = sub.add_parser("compare")
    s.add_argument("old")
    s.add_argument("new")
    s.add_argument("inputs", help="a folder with one input per file, or a file with one input per line")
    s.add_argument("--timeout", type=float, default=20)
    s.add_argument("--jobs", type=int, default=4)
    s.set_defaults(fn=cmd_compare)
    s = sub.add_parser("scale")
    s.add_argument("one", type=float)
    s.add_argument("many", type=float)
    s.add_argument("--agents", type=int, nargs=2, default=[1, 4])
    s.set_defaults(fn=cmd_scale)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:              # someone piped it into head
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
