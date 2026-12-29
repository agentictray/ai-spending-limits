// Picks the ads that sell. A person moves the budget.
import Anthropic from "@anthropic-ai/sdk";
import { SpendGuard } from "./spend_guard.mjs";

const client = new Anthropic({ apiKey: process.env.ADS_ANTHROPIC_KEY });
const guard = new SpendGuard("ads", { runUsd: 1, dayUsd: 5 });

export const suggestBudget = (adset, dollars) =>
  console.log(`Suggested: ${adset} at $${dollars} a day. Open Ads Manager to say yes.`);

export const decide = (messages) =>
  guard.call((r) => client.messages.create(r), { model: "claude-opus-5-6", max_tokens: 2000, messages });
