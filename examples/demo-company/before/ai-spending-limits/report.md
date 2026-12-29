# Demo Lamp Co (example): 2 of 7

2026-12-28

| | Step | What I found |
|---|---|---|
| Done | 1. List what it can touch | 4 agents, 6 places to spend. |
| Done | 2. See what it already cost | $381 at API prices, worst day $218. |
| Fix | 3. Swap alerts for hard stops | 8 of 9 places can't stop the spending: Support bot (Claude API), Support bot (Stripe key), Night test agent (Claude API), Night test agent (Claude Code) and more. |
| Fix | 4. Give each agent its own key | No key of their own: Support bot, Night test agent, Price research, Ads agent. You can't stop one without stopping the others. |
| Fix | 5. Cap every run | 5 places in the code with no end. First: .github/workflows/nightly.yml:1. |
| Fix | 6. Decide who says yes | Support bot can refund a customer; Ads agent can change an ad budget. Nobody has to say yes. |
| Check | 7. Pull the switch once | Nobody has seen it stop yet: Support bot, Night test agent, Price research, Ads agent. |

## Your limits

| Agent | Who answers for it | One run | One day | One month |
|---|---|---|---|---|
| Support bot | Ana | $2 | $20 | $200 |
| Night test agent | Ben | $5 | $15 | $150 |
| Price research | Ana | $3 | $10 | $100 |
| Ads agent | Cleo | $1 | $5 | $50 |

## One bad night

- Your worst hour, repeated from 11 to 8: $400
- The most your day limits allow, once every box is filled: $100

## No end in the code

- `.github/workflows/nightly.yml:1`: This job can run for 6 hours. GitHub's default is 360 minutes. Add timeout-minutes: 15 to the job.
- `.github/workflows/nightly.yml:1`: Every push starts another paid run. Add a concurrency group with cancel-in-progress: true, so a new push stops the old run.
- `agents/nightly.sh:2`: claude -p with no money limit. Add --max-budget-usd 5 --max-turns 30. Both have no limit by default.
- `agents/research.py:5`: LangGraph with its default limit. In Python the default is 10,007 steps. Pass recursion_limit: 25 in the config.
- `agents/support_bot.py:13`: A loop that calls the model with no end. Put SpendGuard around the call, or count the turns and stop.
