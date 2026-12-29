"""spend_guard: stops an AI agent before it goes over its limit. One file, no packages.

    from spend_guard import SpendGuard, StopSpending

    guard = SpendGuard("support-bot", run_usd=2, day_usd=20)
    reply = guard.call(client.messages.create, model="claude-opus-5-6", max_tokens=2000, messages=messages)
    guard.tool("search_orders", {"email": email})      # right before you run a tool

It adds up the most a call can cost BEFORE sending it. Over the limit? It raises
StopSpending and the call never leaves. Works with the Claude and OpenAI Python SDKs.

It uses list prices, so your bill can differ. Keep the hard limit on the provider's
page too: this file runs next to your agent, that one doesn't.
From https://github.com/agentictray/ai-spending-limits (MIT).
"""
import datetime
import json
import os
import pathlib
import threading
import time
import uuid

# US dollars per million tokens: input, output, cached input, cache write. Read 28 December 2026.
PRICES = {
    "claude-fable-5-2": (8, 40, 0.20, 10), "claude-opus-5-6": (4, 20, 0.20, 5), "claude-opus-5-5": (4, 20, 0.20, 5),
    "claude-sonnet-5-6": (2, 10, 0.10, 2.5), "claude-sonnet-5-5": (2, 10, 0.10, 2.5),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125), "claude-haiku-4-5": (1, 5, 0.10, 1.25),
    "gpt-6.3-astra": (8, 40, 0.40, 10), "gpt-6.2-sol": (2, 10, 0.10, 2.5),
    "gpt-6.1-terra": (1, 5, 0.05, 1.25), "gpt-6-luna": (0.10, 0.50, 0.01, 0.125),
}
# Above this many input tokens the whole request costs more: (tokens, times input, times output).
LONG = {"claude-haiku-5-5": (100_000, 5, 5), "gpt-6.3-astra": (272_000, 2, 1.5), "gpt-6.2-sol": (272_000, 2, 1.5),
        "gpt-6.1-terra": (272_000, 2, 1.5), "gpt-6-luna": (272_000, 2, 1.5)}


class StopSpending(Exception):
    """The agent hit a limit. Don't catch it and carry on: tell a person."""


def _get(obj, name, default=0):
    value = obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)
    return default if value is None else value


class SpendGuard:
    def __init__(self, job, run_usd, day_usd=None, calls=50, same_call=3, minutes=10, prices=None, folder=None):
        for name, value in (("run_usd", run_usd), ("day_usd", day_usd), ("calls", calls), ("same_call", same_call), ("minutes", minutes)):
            if value is None and name == "day_usd":
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
                raise ValueError(f"{name} must be a number above 0, not {value!r}. An empty limit is no limit.")
        self.job, self.run_usd, self.day_usd = job, run_usd, day_usd
        self.max_calls, self.same_call, self.minutes = calls, same_call, minutes
        self.prices = {**PRICES, **(prices or {})}
        self.spent, self.calls, self.started = 0.0, 0, time.monotonic()
        self._last, self._repeats, self._mine = None, 0, threading.RLock()
        self.folder = pathlib.Path(folder or os.environ.get("SPEND_GUARD_FOLDER") or pathlib.Path.home() / ".spend-guard")

    # what you use

    def call(self, function, **request):
        """Run one model call, inside the limits."""
        model = request.get("model")
        cap = next((request[k] for k in ("max_tokens", "max_output_tokens", "max_completion_tokens") if request.get(k)), None)
        if not cap:
            raise ValueError("Set max_tokens (Claude) or max_output_tokens (OpenAI). Without it one answer has no ceiling.")
        # 1 token is at least 2 characters in almost any text, so this counts high on purpose.
        size = len(json.dumps({k: v for k, v in request.items() if k != "model"}, default=str)) // 2
        held = self.reserve(model, size, cap)
        try:
            reply = function(**request)
        except Exception as error:
            status = getattr(error, "status_code", None)
            if isinstance(status, int) and 400 <= status < 500:
                self._settle(held, 0.0)        # refused before it ran, so not billed
            raise                              # anything else may be billed: the money stays counted
        usage = _get(reply, "usage", None)
        if usage is not None:
            self._settle(held, self.cost(model, usage))
        return reply

    def tool(self, name, arguments=None):
        """Call this before you run a tool. The same call again and again means it's stuck."""
        self._check_time()
        key = json.dumps([name, arguments], sort_keys=True, default=str)
        self._repeats = self._repeats + 1 if key == self._last else 1
        self._last = key
        if self._repeats >= self.same_call:
            raise StopSpending(f"{self.job} stopped: it called {name} with the same input {self._repeats} times in a row.")

    # the parts, if you stream or use another SDK

    def reserve(self, model, input_tokens, max_output_tokens):
        """Set aside the most this call can cost. Raises StopSpending if that doesn't fit."""
        with self._mine:                       # parallel calls take turns, so they can't slip past together
            return self._reserve(model, input_tokens, max_output_tokens)

    def _reserve(self, model, input_tokens, max_output_tokens):
        self._check_time()
        if self.calls >= self.max_calls:
            raise StopSpending(f"{self.job} stopped: {self.max_calls} model calls in one run.")
        price = self._price(model, input_tokens)
        most = (input_tokens * max(price[0], price[3]) + max_output_tokens * price[1]) / 1e6
        if self.spent + most > self.run_usd:
            raise StopSpending(f"{self.job} stopped: ${self.spent:.2f} spent, the next call could cost ${most:.2f}, "
                               f"the limit for one run is ${self.run_usd:.2f}.")
        held = {"id": uuid.uuid4().hex, "usd": most}
        if self.day_usd is not None:
            with _Lock(self.folder):
                today = self.today()
                if today + most > self.day_usd:
                    raise StopSpending(f"{self.job} stopped: ${today:.2f} spent today, the next call could cost ${most:.2f}, "
                                       f"the limit for one day is ${self.day_usd:.2f}.")
                self._write(held["id"], most)
        self.spent += most
        self.calls += 1
        return held

    def record(self, held, model, usage):
        """Swap the reserved money for what the call really cost."""
        self._settle(held, self.cost(model, usage))

    def cost(self, model, usage):
        cached = _get(usage, "cache_read_input_tokens")
        written = _get(usage, "cache_creation_input_tokens")
        fresh = _get(usage, "input_tokens") or _get(usage, "prompt_tokens")
        output = _get(usage, "output_tokens") or _get(usage, "completion_tokens")
        details = _get(usage, "input_tokens_details", None) or _get(usage, "prompt_tokens_details", None)
        if details is not None:                # OpenAI counts cached tokens inside the input
            cached = _get(details, "cached_tokens")
            written = _get(details, "cache_write_tokens")
            fresh = max(0, fresh - cached - written)
        price = self._price(model, fresh + cached + written)
        return (fresh * price[0] + output * price[1] + cached * price[2] + written * price[3]) / 1e6

    def today(self):
        """What this job spent today (UTC), over every run on this computer."""
        total = {}
        try:
            lines = self._file().read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return 0.0
        for line in lines:
            row = json.loads(line)             # a broken file raises: no guessing with money
            total[row["id"]] = row["usd"]
        return sum(total.values())

    # inside

    def _price(self, model, input_tokens):
        name = max((m for m in self.prices if str(model) == m or str(model).startswith(m + "-20")), key=len, default=None)
        if name is None:
            raise ValueError(f"No price for {model}. Pass prices={{'{model}': (input, output, cached, cache_write)}} in dollars per million tokens.")
        price = self.prices[name]
        over = LONG.get(name)
        if over and input_tokens > over[0] and name in PRICES and price == PRICES[name]:
            price = (price[0] * over[1], price[1] * over[2], price[2] * over[1], price[3] * over[1])
        return price

    def _check_time(self):
        if time.monotonic() - self.started > self.minutes * 60:
            raise StopSpending(f"{self.job} stopped: it ran longer than {self.minutes} minutes.")

    def _settle(self, held, usd):
        with self._mine:
            self.spent += usd - held["usd"]
            held["usd"] = usd
        if self.day_usd is not None:
            with _Lock(self.folder):
                self._write(held["id"], usd)

    def _file(self):
        day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in self.job)
        return self.folder / f"{safe}-{day}.jsonl"

    def _write(self, key, usd):
        with open(self._file(), "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": key, "usd": round(usd, 8)}) + "\n")


class _Lock:
    """One run at a time may count the day's money. A folder can only be made once, on any system."""

    def __init__(self, folder):
        self.folder, self.path = folder, folder / ".lock"

    def __enter__(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        end = time.monotonic() + 15
        while True:
            try:
                self.path.mkdir()
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 60:   # left behind by a crash
                        self.path.rmdir()
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > end:
                    raise StopSpending(f"Can't count today's spending: {self.path} is locked.") from None
                time.sleep(0.01)

    def __exit__(self, *_):
        try:
            self.path.rmdir()
        except FileNotFoundError:
            pass
