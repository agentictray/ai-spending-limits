# The money: what agents in your code can spend

For projects with code that runs or calls AI. Find every place the agents can spend money, then put a limit on each one that really stops them. No code? Go back and open [no-code.md](no-code.md).

| # | Step | Done when |
|---|---|---|
| 1 | List what it can touch | Every agent is listed with everything it can pay for, delete and send, cards and ads included |
| 2 | See what it already cost | The last 30 days are added up, from logs or a bill |
| 3 | Swap alerts for hard stops | Every place stops by itself. An alert email never counts |
| 4 | Give each agent its own key | You can switch off one agent and the others keep working |
| 5 | Cap every run | No loop without an end, and one run has a limit in dollars |
| 6 | Decide who says yes | A person says yes to refunds, payouts, ad budgets, new cards, and anything it can't undo |
| 7 | Pull the switch once | Each agent hit its limit in a test, and stopped |

They ask only one thing ("cap my `claude -p` job", "is my OpenAI budget a hard limit?")? Do that part and stop. An agent is spending right now? Go to **Emergency** in SKILL.md first.

`SKILL_DIR` is the folder that holds SKILL.md. Run everything from the project's main folder. Results go to `ai-spending-limits/`. If this folder is a public repo, add that name to `.gitignore`.

## 1. List what it can touch

```
python3 SKILL_DIR/scripts/ai_spending_limits.py scan .
```

- Open each file it names before you repeat it. It matches text, so it can be wrong.
- A key written in a file? Say which file, never show the key. Tell them to replace it at the provider.
- **What it can break** and **No brakes** in the output: files, databases, servers, git history, emails, and runs that skip every question. Go through them with [what-it-can-break.md](what-it-can-break.md).
- Code shows only half. Ask this, in one message, and keep going with what you know while you wait:

> Which agents or automations run for your company, also in tools like Zapier, n8n or your CRM? Does any of them have a card, a Stripe login, an ad account or a cloud account? Who answers for each one? What's the most each may cost a month before you'd be angry?

## 2. See what it already cost

```
python3 SKILL_DIR/scripts/ai_spending_limits.py spend --days 30
python3 SKILL_DIR/scripts/ai_spending_limits.py spend --csv costs.csv
```

The first one reads the Claude Code and Codex logs on this computer. It only takes the numbers and never opens what people wrote. Ask before you run it on a shared machine. For everything else, ask for the file from the billing page's download button and use the second one.

One run far above the usual? Find out what it did before you pick a limit. Numbers from logs are API list prices: on a subscription, say it isn't their bill.

## 3. Pick the limits

Read [how-to-pick-limits.md](how-to-pick-limits.md). Then write `ai-spending-limits/limits.json`, one entry per agent:

```json
{
  "company": "Acme",
  "month": 600,
  "asked_about_cards_and_ads": true,
  "not_used": [],
  "agents": [{
    "name": "Support bot", "job": "Answers customer emails", "owner": "Ana",
    "run": 2, "day": 20, "month": 200,
    "own_key": false,
    "run_capped": false,
    "places": [
      {"place": "claude", "now": "alert", "evidence": "Ana, 28 Dec: only an email at $100"},
      {"place": "stripe", "now": "none"}
    ],
    "buttons": [{"what": "refund a customer", "asks_first": false}]
  }],
  "tests": []
}
```

- `place`: openai, claude, claude-code, gemini, google-cloud, aws-bedrock, aws, github-actions, openrouter, vercel, stripe, card, crypto-wallet, meta-ads, google-ads, twilio. Anything else: write its name, or the key name the scan printed.
- `now`: `hard` stops by itself. `alert` only tells you. `none` is nothing. `unknown` means nobody looked. `hard` needs `evidence`: who saw it and what it said. Code can't show you a billing page, so ask for the words or a screenshot.
- `limit` inside a place, if it differs from the agent's month. The money for ads always goes here: the agent's month is what it costs to run, the ads are extra.
- Something the scan found but nobody uses goes in `not_used`.
- Don't know who answers for it? Leave `owner` out. The report says ASK.

```
python3 SKILL_DIR/scripts/ai_spending_limits.py report
```

Show what it prints, exactly as printed.

## 4. Fix the code

Read [code-caps.md](code-caps.md). Show the diff and wait for a yes, then:

1. Copy the stop button in: `python3 SKILL_DIR/scripts/ai_spending_limits.py guard path/to/agent` (`--js` for JavaScript). Put it around every model call.
2. Add `--max-budget-usd` and `--max-turns` to every `claude -p`.
3. Add `timeout-minutes` and `cancel-in-progress` to every workflow that runs an agent.
4. Set the framework's own limit. In LangGraph the default is 10,007 steps.
5. Give each agent its own key name. The person makes the keys.
6. Money and delete buttons: change "do it" into "ask for it". See [cards-and-ads.md](cards-and-ads.md).

7. Claude Code at someone's desk: `hook --day 25 --ask-before-delete` as a hook, in [code-caps.md](code-caps.md). It stops at the daily limit and asks before it deletes.

Each limit in the code is the `run` and `day` from `limits.json`. Run the scan again: the list under "Nothing stops it" should be empty.

## 5. Hand over the boxes

`ai-spending-limits/set-these.md` has every click with their own amounts. Go through it with the person, the most dangerous first. **They click, you don't**, also if you have a browser with their login. Check [where-to-set-it.md](where-to-set-it.md) for what each setting really does, and open the provider's page if you can: menus move.

They changed one? Ask what the page says now, then write `hard` with that as evidence.

## 6. Pull the switch

First the free one. It runs a fake agent in a loop against the real stop button:

```
python3 SKILL_DIR/scripts/ai_spending_limits.py drill --run 2 --day 20
```

Then each real agent, one at a time, with a yes and never on live customers:

- **In the code:** set `run_usd=0.0001` and start it. It has to stop before the first call.
- **`claude -p`:** give it a job with a few steps and `--max-budget-usd 0.01`. It pays for the first answer, then it has to stop.
- **At the provider:** the person sets the limit on a test key to less than it already used. The next call has to fail. Then they set it back.

Write down what you saw, and only that: `{"agent": "Support bot", "result": "stopped", "how": "run_usd=0.0001, 0 calls sent"}`. Did it go on? `"went through"`. The drill alone doesn't count for a real agent.

Run `report` again. Finish with the score, what one bad night costs before and after, the boxes still open and who fills them. Give the path of `report.html` and a date next month to run it again.

It reads mail, invoices or web pages? Run the hidden-text test too: [cards-and-ads.md](cards-and-ads.md).
