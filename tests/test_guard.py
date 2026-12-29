"""The stop button, in Python and in JavaScript. No network, no real money."""
import concurrent.futures
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "skills" / "ai-spending-limits" / "assets"
spec = importlib.util.spec_from_file_location("spend_guard", ASSETS / "spend_guard.py")
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)
Guard, Stop = lib.SpendGuard, lib.StopSpending
OPUS = "claude-opus-5-6"


class Refused(Exception):
    def __init__(self, status):
        self.status_code = status


def reply(tokens_in=1000, tokens_out=1000):
    return lambda **request: {"usage": {"input_tokens": tokens_in, "output_tokens": tokens_out}}


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def guard(self, **options):
        return Guard("test", folder=self.tmp.name, **{"run_usd": 1, **options})

    def test_the_call_over_the_limit_never_leaves(self):
        sent = []
        guard = self.guard(run_usd=0.05)
        with self.assertRaises(Stop):
            guard.call(lambda **r: sent.append(r), model=OPUS, max_tokens=4000, messages=[])
        self.assertEqual(sent, [])

    def test_never_over_the_run_limit(self):
        guard = self.guard(run_usd=0.5, calls=1000)
        with self.assertRaises(Stop):
            for _ in range(1000):
                guard.call(reply(100, 1000), model=OPUS, max_tokens=1000, messages=["hi"])
        self.assertLessEqual(guard.spent, 0.5)
        self.assertGreater(guard.spent, 0.4)

    def test_empty_and_zero_limits_are_refused(self):
        for bad in (0, -1, None, True, "5", float("nan")):
            with self.assertRaises(ValueError):
                Guard("test", run_usd=bad)
        with self.assertRaises(ValueError):
            Guard("test", run_usd=1, day_usd=0)

    def test_unknown_model_and_missing_ceiling_are_refused(self):
        with self.assertRaises(ValueError):
            self.guard().call(reply(), model="new-model", max_tokens=10)
        with self.assertRaises(ValueError):
            self.guard().call(reply(), model=OPUS)
        guard = self.guard(prices={"new-model": (1, 1, 1, 1)})
        guard.call(reply(1_000, 1_000), model="new-model", max_tokens=1000)
        self.assertAlmostEqual(guard.spent, 0.002)

    def test_refused_calls_are_free_and_lost_calls_are_not(self):
        guard = self.guard()
        for status, free in ((400, True), (429, True), (500, False), (None, False)):
            before = guard.spent
            with self.assertRaises(Refused):
                def fail(**request):
                    raise Refused(status)
                guard.call(fail, model=OPUS, max_tokens=1000)
            self.assertEqual(guard.spent == before, free, status)

    def test_day_limit_counts_every_run(self):
        runs = 0
        with self.assertRaisesRegex(Stop, "one day"):
            for runs in range(100):
                self.guard(day_usd=0.2).call(reply(100, 1000), model=OPUS, max_tokens=1000, messages=[])
        self.assertLessEqual(self.guard(day_usd=0.2).today(), 0.2)
        self.assertGreater(runs, 5)

    def test_parallel_runs_share_one_day(self):
        def one(_):
            try:
                self.guard(day_usd=0.5).call(reply(100, 1000), model=OPUS, max_tokens=1000, messages=[])
                return 1
            except Stop:
                return 0
        with concurrent.futures.ThreadPoolExecutor(16) as pool:
            went = sum(pool.map(one, range(80)))
        self.assertLessEqual(self.guard(day_usd=0.5).today(), 0.5)
        self.assertGreater(went, 15)

    def test_parallel_calls_in_one_run(self):
        guard = self.guard(run_usd=0.5, calls=1000)
        seen = []

        def one(_):
            try:
                guard.call(reply(100, 1000), model=OPUS, max_tokens=1000, messages=[])
            except Stop:
                pass
            seen.append(guard.spent)
        with concurrent.futures.ThreadPoolExecutor(16) as pool:
            list(pool.map(one, range(200)))
        self.assertLessEqual(max(seen), 0.5 + 1e-9)

    def test_stuck_on_one_tool(self):
        guard = self.guard()
        guard.tool("read", {"a": 1})
        guard.tool("read", {"a": 2})
        guard.tool("read", {"a": 2})
        with self.assertRaises(Stop):
            guard.tool("read", {"a": 2})

    def test_calls_and_minutes(self):
        guard = self.guard(calls=2)
        for _ in range(2):
            guard.call(reply(), model=OPUS, max_tokens=10)
        with self.assertRaises(Stop):
            guard.call(reply(), model=OPUS, max_tokens=10)
        late = self.guard()
        late.started -= 601
        with self.assertRaises(Stop):
            late.tool("read")

    def test_prices(self):
        guard = self.guard()
        self.assertAlmostEqual(guard.cost(OPUS, {"input_tokens": 1e6, "output_tokens": 1e6, "cache_read_input_tokens": 1e6, "cache_creation_input_tokens": 1e6}), 29.2)
        openai = {"input_tokens": 100_000, "output_tokens": 0, "input_tokens_details": {"cached_tokens": 90_000}}
        self.assertAlmostEqual(guard.cost("gpt-6.2-sol", openai), 0.029)
        self.assertAlmostEqual(guard.cost("claude-haiku-5-5", {"input_tokens": 200_000, "output_tokens": 0}), 0.1)
        self.assertAlmostEqual(guard.cost("claude-opus-5-6-20261101", {"input_tokens": 1e6}), 4)

    def test_a_broken_day_file_stops_it(self):
        guard = self.guard(day_usd=1)
        guard.folder.mkdir(exist_ok=True)
        guard._file().write_text("not json\n")
        with self.assertRaises(ValueError):
            guard.call(reply(), model=OPUS, max_tokens=10)

    def test_same_prices_everywhere(self):
        table = json.loads((ASSETS / "prices.json").read_text())["models"]
        for name, (fresh, out, cached, written) in lib.PRICES.items():
            row = table[name]
            self.assertEqual((fresh, out, cached, written), (row["in"], row["out"], row["cache_read"], row["cache_write"]), name)
            self.assertEqual(name in lib.LONG, bool(row.get("over")), name)
            if row.get("over"):
                over, times_in, times_out = lib.LONG[name]
                self.assertEqual(over, row["over"])
                self.assertAlmostEqual(fresh * times_in, row["long"]["in"])
                self.assertAlmostEqual(out * times_out, row["long"]["out"])


JS = """
import { SpendGuard, StopSpending } from %s;
const folder = %s, model = "claude-opus-5-6", out = {};
const reply = (i, o) => async () => ({ usage: { input_tokens: i, output_tokens: o } });
const stops = async (f) => { try { await f(); return "no"; } catch (e) { return e instanceof StopSpending ? "stop" : e.constructor.name; } };
let g = new SpendGuard("js", { runUsd: 0.5, calls: 1000, folder });
out.run = await stops(async () => { for (let i = 0; i < 1000; i++) await g.call(reply(100, 1000), { model, max_tokens: 1000, messages: [] }); });
out.spent = g.spent;
out.zero = await stops(async () => new SpendGuard("js", { runUsd: 0 }));
out.unknown = await stops(() => new SpendGuard("js", { runUsd: 1, folder }).call(reply(1, 1), { model: "new", max_tokens: 1 }));
g = new SpendGuard("js", { runUsd: 1, folder });
out.refused = await stops(() => g.call(async () => { throw Object.assign(new Error("x"), { status: 400 }); }, { model, max_tokens: 1000 }));
out.free = g.spent;
await stops(() => g.call(async () => { throw new Error("lost"); }, { model, max_tokens: 1000 }));
out.lost = g.spent;
g.tool("read", { a: 1 }); g.tool("read", { a: 1 });
out.tool = await stops(async () => g.tool("read", { a: 1 }));
const went = await Promise.all(Array.from({ length: 60 }, () => stops(() => new SpendGuard("jsday", { runUsd: 1, dayUsd: 0.5, folder }).call(reply(100, 1000), { model, max_tokens: 1000, messages: [] }))));
out.went = went.filter((x) => x === "no").length;
out.today = await new SpendGuard("jsday", { runUsd: 1, dayUsd: 0.5, folder }).today();
out.long = new SpendGuard("js", { runUsd: 1 }).cost("claude-haiku-5-5", { input_tokens: 200000, output_tokens: 0 });
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "needs Node")
class JavaScriptTest(unittest.TestCase):
    def test_same_behaviour(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = pathlib.Path(tmp) / "t.mjs"
            script.write_text(JS % (json.dumps((ASSETS / "spend_guard.mjs").as_uri()), json.dumps(tmp + "/ledger")))
            done = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            out = json.loads(done.stdout)
        self.assertEqual((out["run"], out["tool"]), ("stop", "stop"))
        self.assertLessEqual(out["spent"], 0.5)
        self.assertNotIn(out["zero"], ("no", "stop"))
        self.assertNotIn(out["unknown"], ("no", "stop"))
        self.assertEqual(out["free"], 0)
        self.assertGreater(out["lost"], 0)
        self.assertLessEqual(out["today"], 0.5)
        self.assertGreater(out["went"], 15)
        self.assertAlmostEqual(out["long"], 0.1)


if __name__ == "__main__":
    unittest.main()
