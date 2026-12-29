// spend_guard: stops an AI agent before it goes over its limit. One file, no packages, Node 18+.
//
//   import { SpendGuard, StopSpending } from "./spend_guard.mjs";
//
//   const guard = new SpendGuard("support-bot", { runUsd: 2, dayUsd: 20 });
//   const reply = await guard.call((r) => client.messages.create(r), { model: "claude-opus-5-6", max_tokens: 2000, messages });
//   guard.tool("search_orders", { email });      // right before you run a tool
//
// It adds up the most a call can cost BEFORE sending it. Over the limit? It throws StopSpending
// and the call never leaves. It uses list prices, so your bill can differ. Keep the hard limit on
// the provider's page too: this file runs next to your agent, that one doesn't.
// From https://github.com/agentictray/ai-spending-limits (MIT).
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { randomUUID } from "node:crypto";

// US dollars per million tokens: input, output, cached input, cache write. Read 28 December 2026.
export const PRICES = {
  "claude-fable-5-2": [8, 40, 0.2, 10], "claude-opus-5-6": [4, 20, 0.2, 5], "claude-opus-5-5": [4, 20, 0.2, 5],
  "claude-sonnet-5-6": [2, 10, 0.1, 2.5], "claude-sonnet-5-5": [2, 10, 0.1, 2.5],
  "claude-haiku-5-5": [0.1, 0.5, 0.01, 0.125], "claude-haiku-4-5": [1, 5, 0.1, 1.25],
  "gpt-6.3-astra": [8, 40, 0.4, 10], "gpt-6.2-sol": [2, 10, 0.1, 2.5],
  "gpt-6.1-terra": [1, 5, 0.05, 1.25], "gpt-6-luna": [0.1, 0.5, 0.01, 0.125],
};
// Above this many input tokens the whole request costs more: [tokens, times input, times output].
const LONG = { "claude-haiku-5-5": [100000, 5, 5], "gpt-6.3-astra": [272000, 2, 1.5], "gpt-6.2-sol": [272000, 2, 1.5],
  "gpt-6.1-terra": [272000, 2, 1.5], "gpt-6-luna": [272000, 2, 1.5] };

// The agent hit a limit. Don't catch it and carry on: tell a person.
export class StopSpending extends Error {}

const usd = (n) => "$" + n.toFixed(2);
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

export class SpendGuard {
  constructor(job, { runUsd, dayUsd = null, calls = 50, sameCall = 3, minutes = 10, prices = {}, folder } = {}) {
    for (const [name, value] of Object.entries({ runUsd, dayUsd, calls, sameCall, minutes })) {
      if (name === "dayUsd" && value === null) continue;
      if (typeof value !== "number" || !(value > 0)) throw new TypeError(`${name} must be a number above 0, not ${value}. An empty limit is no limit.`);
    }
    Object.assign(this, { job, runUsd, dayUsd, maxCalls: calls, sameCall, minutes });
    this.own = prices;
    this.prices = { ...PRICES, ...prices };
    this.spent = 0;
    this.calls = 0;
    this.started = Date.now();
    this.last = null;
    this.repeats = 0;
    this.folder = folder || process.env.SPEND_GUARD_FOLDER || path.join(os.homedir(), ".spend-guard");
  }

  // Run one model call, inside the limits.
  async call(send, request) {
    const cap = request.max_tokens || request.max_output_tokens || request.max_completion_tokens;
    if (!cap) throw new TypeError("Set max_tokens (Claude) or max_output_tokens (OpenAI). Without it one answer has no ceiling.");
    // 1 token is at least 2 characters in almost any text, so this counts high on purpose.
    const held = await this.reserve(request.model, Math.floor(JSON.stringify({ ...request, model: undefined }).length / 2), cap);
    let reply;
    try {
      reply = await send(request);
    } catch (error) {
      if (error?.status >= 400 && error.status < 500) await this.settle(held, 0); // refused before it ran, so not billed
      throw error; // anything else may be billed: the money stays counted
    }
    if (reply?.usage) await this.settle(held, this.cost(request.model, reply.usage));
    return reply;
  }

  // Call this before you run a tool. The same call again and again means it's stuck.
  tool(name, args = null) {
    this.checkTime();
    const key = JSON.stringify([name, args]);
    this.repeats = key === this.last ? this.repeats + 1 : 1;
    this.last = key;
    if (this.repeats >= this.sameCall) throw new StopSpending(`${this.job} stopped: it called ${name} with the same input ${this.repeats} times in a row.`);
  }

  // Set aside the most this call can cost. Throws StopSpending if that doesn't fit.
  async reserve(model, inputTokens, maxOutputTokens) {
    this.checkTime();
    if (this.calls >= this.maxCalls) throw new StopSpending(`${this.job} stopped: ${this.maxCalls} model calls in one run.`);
    const price = this.price(model, inputTokens);
    const most = (inputTokens * Math.max(price[0], price[3]) + maxOutputTokens * price[1]) / 1e6;
    if (this.spent + most > this.runUsd) {
      throw new StopSpending(`${this.job} stopped: ${usd(this.spent)} spent, the next call could cost ${usd(most)}, the limit for one run is ${usd(this.runUsd)}.`);
    }
    const held = { id: randomUUID(), usd: most };
    this.spent += most; // counted before any await, so parallel calls can't slip past
    this.calls += 1;
    if (this.dayUsd !== null) {
      try {
        await this.locked(() => {
          const today = this.today();
          if (today + most > this.dayUsd) {
            throw new StopSpending(`${this.job} stopped: ${usd(today)} spent today, the next call could cost ${usd(most)}, the limit for one day is ${usd(this.dayUsd)}.`);
          }
          this.write(held.id, most);
        });
      } catch (error) {
        this.spent -= most;
        this.calls -= 1;
        throw error;
      }
    }
    return held;
  }

  // Swap the reserved money for what the call really cost.
  record(held, model, usage) {
    return this.settle(held, this.cost(model, usage));
  }

  cost(model, u) {
    let cached = u.cache_read_input_tokens || 0;
    let written = u.cache_creation_input_tokens || 0;
    let fresh = u.input_tokens || u.prompt_tokens || 0;
    const output = u.output_tokens || u.completion_tokens || 0;
    const details = u.input_tokens_details || u.prompt_tokens_details;
    if (details) { // OpenAI counts cached tokens inside the input
      cached = details.cached_tokens || 0;
      written = details.cache_write_tokens || 0;
      fresh = Math.max(0, fresh - cached - written);
    }
    const p = this.price(model, fresh + cached + written);
    return (fresh * p[0] + output * p[1] + cached * p[2] + written * p[3]) / 1e6;
  }

  // What this job spent today (UTC), over every run on this computer.
  today() {
    if (!fs.existsSync(this.file())) return 0;
    const total = {};
    for (const line of fs.readFileSync(this.file(), "utf8").split("\n")) {
      if (!line) continue;
      const row = JSON.parse(line); // a broken file throws: no guessing with money
      total[row.id] = row.usd;
    }
    return Object.values(total).reduce((a, b) => a + b, 0);
  }

  price(model, inputTokens) {
    const name = Object.keys(this.prices).filter((m) => model === m || String(model).startsWith(m + "-20")).sort((a, b) => b.length - a.length)[0];
    if (!name) throw new TypeError(`No price for ${model}. Pass prices: { "${model}": [input, output, cached, cacheWrite] } in dollars per million tokens.`);
    const p = this.prices[name];
    const over = LONG[name];
    if (over && inputTokens > over[0] && !(name in this.own)) return [p[0] * over[1], p[1] * over[2], p[2] * over[1], p[3] * over[1]];
    return p;
  }

  checkTime() {
    if (Date.now() - this.started > this.minutes * 60000) throw new StopSpending(`${this.job} stopped: it ran longer than ${this.minutes} minutes.`);
  }

  async settle(held, amount) {
    this.spent += amount - held.usd;
    held.usd = amount;
    if (this.dayUsd !== null) await this.locked(() => this.write(held.id, amount));
  }

  file() {
    return path.join(this.folder, `${this.job.replace(/[^\p{L}\p{N}_-]/gu, "-")}-${new Date().toISOString().slice(0, 10)}.jsonl`);
  }

  write(id, amount) {
    fs.appendFileSync(this.file(), JSON.stringify({ id, usd: Number(amount.toFixed(8)) }) + "\n");
  }

  // One run at a time may count the day's money. A folder can only be made once, on any system.
  async locked(work) {
    fs.mkdirSync(this.folder, { recursive: true });
    const lock = path.join(this.folder, ".lock");
    const end = Date.now() + 15000;
    for (;;) {
      try {
        fs.mkdirSync(lock);
        break;
      } catch (error) {
        if (error.code !== "EEXIST") throw error;
        const made = fs.statSync(lock, { throwIfNoEntry: false })?.mtimeMs;
        if (made && Date.now() - made > 60000) { // left behind by a crash
          fs.rmSync(lock, { recursive: true, force: true });
          continue;
        }
        if (Date.now() > end) throw new StopSpending(`Can't count today's spending: ${lock} is locked.`);
        await wait(10);
      }
    }
    try {
      return work();
    } finally {
      fs.rmSync(lock, { recursive: true, force: true });
    }
  }
}
