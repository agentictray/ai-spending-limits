"""Builds this example: an example office with a sample card export, then the real script on top.

    python3 examples/no-code/make_demo.py

Paper & Pine doesn't exist. Every purchase in card.csv is invented here.
"""
import csv
import json
import pathlib
import random
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parents[1] / "skills" / "ai-spending-limits" / "scripts" / "ai_spending_limits.py"
MONTHLY = [("OPENAI *CHATGPT SUBSCR", 2, [25, 25, 25]), ("CANVASLY PRO", 4, [15, 15, 15]), ("MAILBIRDIE", 9, [29, 29, 39])]


def card():
    dice, rows = random.Random(4), []
    for name, day, amounts in MONTHLY:
        rows += [(f"2026-{m}-{day:02d}", name, a) for m, a in zip((9, 10, 11), amounts)]
    for month in (9, 10, 11):
        for _ in range(9):
            rows.append((f"2026-{month:02d}-{dice.randint(1, 28):02d}", dice.choice(["STAPLE BARN", "CORNER COFFEE CO", "PARCEL PLACE", "INK & TONER 24"]), round(dice.uniform(6, 58), 2)))
        rows += [(f"2026-{month:02d}-{d}", "FACEBK *ADS", 100) for d in (12, 26)]
    rows.append(("2026-11-19", "BULK CHAIRS DIRECT", 612))           # nobody asked for these
    with open(HERE / "card.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["Date", "Description", "Amount"])
        out.writerows((d if len(d) == 10 else d.replace("2026-9", "2026-09"), n, f"{a:.2f}") for d, n, a in sorted(rows))


def plan(after):
    now = lambda saw: {"now": "hard", "evidence": saw} if after else {"now": "none"}
    return {
        "company": "Paper & Pine (example)", "no_code": True, "month": 800, "asked_about_cards_and_ads": True,
        "agents": [
            {"name": "Office assistant", "job": "Orders supplies and renews software", "owner": "Mia", "alone": 20, "run": 60, "month": 400,
             "own_key": after, "run_capped": after, "places": [{"place": "card", **now("Mia, card page: $60 per purchase, $400 per month")},
                                                               {"place": "chat-plan", "now": "hard" if after else "unknown", **({"evidence": "Mia, Usage page: extra usage is off"} if after else {})}],
             "buttons": [{"what": "start a subscription", "asks_first": after}, {"what": "buy from a new seller", "asks_first": after}]},
            {"name": "Ads helper", "job": "Pauses weak ads and suggests budgets", "owner": "Leo", "run": 50, "month": 200,
             "own_key": after, "run_capped": after, "places": [{"place": "meta-ads", **now("Leo, Payment settings: spending limit $200")}],
             "buttons": [{"what": "change an ad budget", "asks_first": after}]},
        ],
        "tests": [{"agent": "Office assistant", "result": "stopped", "how": "$61 purchase declined"}] if after else []}


def main():
    card()
    for name in ("before", "after"):
        out = HERE / name / "ai-spending-limits"
        out.mkdir(parents=True, exist_ok=True)
        (out / "limits.json").write_text(json.dumps(plan(name == "after"), indent=2) + "\n")
        text = []
        for args in (["receipts", str(HERE / "card.csv")], ["report"]):
            done = subprocess.run([sys.executable, str(SCRIPT), *args, "--out", str(out)], capture_output=True, text=True)
            if done.returncode:
                sys.exit(done.stderr or done.stdout)
            text.append(done.stdout)
        (out / "output.txt").write_text("\n".join(text), encoding="utf-8")
        (out / "history.json").unlink(missing_ok=True)
        print("\n".join(text))


if __name__ == "__main__":
    main()
