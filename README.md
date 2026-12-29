# ai-spending-limits

**Finds everything your AI agents can spend or delete, and gives you the limit to set on each.**

![A card for the office agent, $400 a month. It can pay $20 without asking, $60 for one purchase, and has to ask before it buys from a new seller](assets/ai-spending-limits.jpg)

## Install

Paste this to your AI agent:

```
Install the skill from https://github.com/agentictray/ai-spending-limits and run it for my company
```

Or in your terminal:

```bash
npx skills add agentictray/ai-spending-limits
```

Free. Works in Claude Code, Codex and Cursor.

## What you get

- Every card, key and ad account your agents can use, and what they already cost.
- The limit to set on each one: per purchase, per day, per month.
- Where to click, for cards, Meta and Google ads, Stripe, ChatGPT and Claude.
- Rules to paste into each agent, with who has to say yes.
- In a code project: the loops that never end, and a stop button for them.
- A fake invoice, to see if your agent can be tricked.

## Ask it

- `Run ai-spending-limits. Here's my card export`
- `Run ai-spending-limits on this project`
- `Is my OpenAI budget a hard limit or only an alert?`
- `Can a fake invoice trick my agent? Test it`
- `An agent is spending right now, help me stop it`

## Good to know

- Most AI budgets only send you an email. The agent keeps spending.
- You don't need code. A card export is enough.
- It never touches your cards or accounts. It writes the list, you click.
- Many limits react a few minutes late, so set them lower than what would hurt.

See a full run: [only a card](examples/no-code), [agents in code](examples/demo-company), [code written by agents](examples/code-history). [Real bills, and what stops each one](skills/ai-spending-limits/references/evidence.md).

MIT license. Made by [Traiano](https://github.com/agentictray).
