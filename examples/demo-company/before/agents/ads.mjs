// Moves the ad budget to the ads that sell.
import Anthropic from "@anthropic-ai/sdk";

const client = new Anthropic();
const token = process.env.META_ACCESS_TOKEN;

export async function setBudget(adset, dollars) {
  return fetch(`https://graph.facebook.com/v25.0/${adset}`, {
    method: "POST",
    headers: { authorization: `Bearer ${token}` },
    body: new URLSearchParams({ daily_budget: dollars }),
  });
}

export const decide = (messages) =>
  client.messages.create({ model: "claude-opus-5-6", max_tokens: 2000, messages });
