"""Builds this example: an example shop with a sample history, then the real script on top.

    python3 examples/code-history/make_demo.py

Lamp Shop doesn't exist. We decided which changes break, so the numbers say nothing about real projects.
They only show what you get to read.
"""
import datetime
import json
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parents[1] / "skills" / "ai-spending-limits" / "scripts" / "changes.py"
#        folder              file          how often it changes, how often that breaks
PARTS = [("src/billing", "charge.py", 14, .35), ("src/auth", "login.py", 10, .3), ("src/search", "query.py", 26, .06),
         ("src/ui", "cart.py", 34, .04), ("src/email", "receipt.py", 14, .1), ("docs", "guide.md", 22, 0)]
WORDS = {"src/billing": ["Round tax per line", "Charge in euros", "Retry failed cards", "Add yearly plan", "Split refunds"], "src/auth": ["Keep people signed in", "Add Google sign-in", "Shorter session", "Reset by email"],
         "src/search": ["Faster search", "Search by color", "Sort by price", "Typo help"], "src/ui": ["Bigger buttons", "New cart page", "Dark mode", "Show stock", "Move the menu"],
         "src/email": ["New receipt text", "Add order link", "Send in German"], "docs": ["Explain shipping", "Update the guide", "Add a question"]}


def main():
    dice = random.Random(11)
    with tempfile.TemporaryDirectory() as tmp:
        shop = pathlib.Path(tmp) / "lamp-shop"
        shop.mkdir()

        def git(*args, when=None):
            env = {**os.environ, "GIT_AUTHOR_NAME": "Demo", "GIT_AUTHOR_EMAIL": "demo@example.com", "GIT_COMMITTER_NAME": "Demo", "GIT_COMMITTER_EMAIL": "demo@example.com", "GIT_CONFIG_GLOBAL": os.devnull}
            if when:
                env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when.isoformat()
            subprocess.run(["git", "-C", str(shop), *args], check=True, env=env, capture_output=True)

        def save(message, when):
            git("add", "-A")
            git("commit", "-q", "-m", message, when=when)

        git("init", "-q", "-b", "main")
        now = datetime.datetime.now().astimezone().replace(microsecond=0)
        start = now - datetime.timedelta(days=330)
        for folder, name, _, _ in PARTS:
            (shop / folder).mkdir(parents=True)
            (shop / folder / name).write_text("# start\n")
        (shop / "tests").mkdir()
        (shop / "tests" / "test_cart.py").write_text("def test_cart():\n    assert True\n")
        (shop / ".github" / "workflows").mkdir(parents=True)
        (shop / ".github" / "workflows" / "test.yml").write_text("name: test\non: pull_request\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v6\n      - run: pytest\n")
        (shop / "CLAUDE.md").write_text("# Rules\n" + "".join(f"- Always {x}.\n" for x in ("run the tests", "use the auth helper", "write small changes")))
        save("Start the shop", start)
        todo = [p for p in PARTS for _ in range(p[2])]
        dice.shuffle(todo)
        for i, (folder, name, _, risk) in enumerate(todo):
            when = start + datetime.timedelta(days=2 + i * 2.5, hours=dice.randint(8, 17))
            title, file = dice.choice(WORDS[folder]), shop / folder / name
            lines = [f"step_{i}_{n} = prepare(order, {dice.randint(1, 999)}, 'v{i}')" for n in range(4)]
            file.write_text(file.read_text() + "\n".join(lines) + "\n")
            agent = "\n\nCo-Authored-By: Claude <noreply@anthropic.com>" if dice.random() < .5 else ""
            save(title + agent, when)
            if dice.random() < risk:
                file.write_text(file.read_text().replace("\n".join(lines), "\n".join(x.replace("prepare(order", "prepare(order or empty") for x in lines)))
                save(f"Fix: {title[0].lower() + title[1:]} broke for some orders", when + datetime.timedelta(hours=dice.randint(3, 40)))
        out = shop / "ai-spending-limits" / "changes"

        def run(*args):
            done = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=shop, capture_output=True, text=True)
            if done.returncode:
                sys.exit(done.stderr or done.stdout)
            return done.stdout
        text = run("audit")
        (out / "findings.json").write_text(json.dumps({"fix_first": [
            {"title": "Put a person on billing and login", "why": "Most of what broke was there, and nobody has to look."},
            {"title": "Tell the AI reviewer when to stop", "why": "Copy REVIEW.md: all bugs in round 1, stop after round 3."}]}))
        text += "\n" + run("report")
        (HERE / "output.txt").write_text(text, encoding="utf-8")
        for name in ("report.md", "report.html", "risk.json"):
            shutil.copy(out / name, HERE / name)
        print(text)


if __name__ == "__main__":
    main()
