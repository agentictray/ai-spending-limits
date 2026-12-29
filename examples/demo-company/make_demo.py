"""Builds this example: example agents and sample logs, then the real script on top.

    python3 examples/demo-company/make_demo.py

Demo Lamp Co doesn't exist. Every dollar in this folder comes from the logs invented below.
"""
import datetime
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parents[1] / "skills" / "ai-spending-limits" / "scripts" / "ai_spending_limits.py"
AGENTS = [("support-bot", 5, 14), ("research", 1, 22), ("ads", 2, 8), ("nightly-tests", 1, 30)]


def logs(folder, now):
    """30 normal days, and one night when the test agent got stuck."""
    dice, answers = random.Random(7), 0

    def session(agent, start, turns, minutes, output):
        nonlocal answers
        rows, context = [], 20_000
        for turn in range(turns):
            answers += 1
            written = dice.randint(800, 3500)
            t = start + datetime.timedelta(minutes=turn * minutes)
            if t < now:
                rows.append({"type": "assistant", "timestamp": t.isoformat(), "sessionId": f"{agent}-{start:%m%d%H%M}", "cwd": f"/demo/{agent}",
                             "message": {"id": f"msg_demo_{answers}", "model": "claude-opus-5-6",
                                         "usage": {"input_tokens": dice.randint(50, 900), "output_tokens": dice.randint(output // 2, output),
                                                   "cache_read_input_tokens": context, "cache_creation_input_tokens": written}}})
            context = min(context + written, 180_000)
        path = folder / "projects" / agent / f"{start:%Y%m%d%H%M}-{answers}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))

    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for back in range(1, 30):
        day = midnight - datetime.timedelta(days=back)
        for agent, times, turns in AGENTS:
            for i in range(times):
                hour = 2 if agent == "nightly-tests" else 9 + i * 2
                session(agent, day + datetime.timedelta(hours=hour, minutes=dice.randint(0, 40)), dice.randint(turns // 2, turns), 1, 2500)
    stuck = midnight - datetime.timedelta(days=9)
    for i in range(4):                                     # four copies, one push each
        session("nightly-tests", stuck + datetime.timedelta(hours=2, minutes=i * 4), 300, 1, 9000)


def run(*args, out, env):
    done = subprocess.run([sys.executable, str(SCRIPT), *args, "--out", str(out)], capture_output=True, text=True, env=env)
    if done.returncode:
        sys.exit(done.stderr or done.stdout)
    return done.stdout


def main():
    with tempfile.TemporaryDirectory() as tmp:
        logs(pathlib.Path(tmp), datetime.datetime.now().astimezone())
        env = {**os.environ, "CLAUDE_CONFIG_DIR": tmp, "CODEX_HOME": tmp + "/none"}
        for name in ("before", "after"):
            out = HERE / name / "ai-spending-limits"
            text = [run("scan", str(HERE / name), out=out, env=env), run("spend", out=out, env=env), run("report", out=out, env=env)]
            (out / "output.txt").write_text("\n".join(text), encoding="utf-8")
            (out / "history.json").unlink()
            print(text[-1])


if __name__ == "__main__":
    main()
