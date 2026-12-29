# Where to set each limit

Checked on 28 December 2026. Pages move, so open the page and read it before you tell someone where to click. `report` writes the same clicks into `set-these.md` with this company's amounts filled in.

## Does it stop, or does it only tell you?

| Place | What a normal budget does | What really stops it | How late |
|---|---|---|---|
| OpenAI API | Emails you | **Enforce a hard limit**, per organization, project or key | Not instant |
| Claude API | Emails you | Monthly spend limit, per workspace | Not stated |
| Gemini API | | Monthly spend cap in AI Studio (experimental) | About 10 minutes |
| Google Cloud | Emails you | **Spend cap enforcement**, one project and one service | Delay, and you pay for it |
| Amazon Bedrock | Emails you | AI cost budget with **Block Bedrock requests** | Minutes in one test |
| Rest of AWS | Emails you, updated about daily | Permissions (IAM). The new Spend limits pause a whole project | Up to a day |
| GitHub Actions | Emails you | **Stop usage when budget limit is reached** | New jobs only |
| OpenRouter | | Credit limit on the key, resets each day, week or month | |
| Vercel | Notifies you | **Pause production deployments**, takes the site offline | A few minutes |
| Vercel AI Gateway | | Its own budget under AI Gateway, then Budgets | |
| Twilio | Calls your server | Prepaid balance with auto-recharge off | |
| Meta ads | | Account Spending Limit, for life, not per month | |
| Google Ads | Up to 2 times the daily budget in one day | 30.4 times the daily budget in a month | |
| Stripe key | | Permissions: Refunds, Payouts, Transfers and Issuing on None | At once |

Not here? Look on its billing page for the words *hard*, *enforce*, *stop*, *pause* or *block*. You only find *alert*, *notify* or *threshold*? Then it's an alert. Use a prepaid balance with auto top-up off.

## The four mistakes

1. **An alert called a budget.** Most budgets only send emails. Nobody reads them at 3 a.m.
2. **An empty box.** At OpenRouter and Coinbase empty means no limit. At Coinbase 0 means stop.
3. **One limit for everything.** The test agent burns it and your customer chat goes down with it. One key per agent, each with its own limit.
4. **Only a monthly limit.** A loop can burn a month's money in one night. Add the daily and the per-run limit in your code: [code-caps.md](code-caps.md).

## Things that surprise people

- **AWS Spend limits can delete data.** They pause the project. Do nothing for 90 days and AWS permanently deletes the project's data. Put a date in your calendar.
- **Bedrock blocking skips the management account.** Never run agents there.
- **A Claude limit on the default workspace can miss usage** from the Console, Managed Agents and Claude Code sign-ins. Make a workspace per agent.
- **Vercel's pause takes the site down for customers** and doesn't switch itself back on. And it can't stop AI Gateway.
- **A new GitHub budget counts from the day you make it,** not from the start of the month.
- **Subscriptions:** on a ChatGPT or Claude plan the plan's own limits stop you, unless extra usage is on. Check that box and its limit too.
- **Cursor and others:** we couldn't confirm the current settings. Open the billing page and look.

## Sources

[OpenAI](https://developers.openai.com/api/docs/guides/spend-limits.md) · [Claude limits](https://platform.claude.com/docs/en/api/rate-limits) and [workspaces](https://platform.claude.com/docs/en/manage-claude/workspaces) · [Gemini](https://ai.google.dev/gemini-api/docs/billing) · [Google Cloud](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps) · [AWS AI cost budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/create-ai-cost-budget.html) and [blocking](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-action-block-bedrock.html) · [GitHub](https://docs.github.com/en/billing) · [OpenRouter](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys) · [Vercel](https://vercel.com/docs/spend-management) · [Stripe keys](https://docs.stripe.com/keys)
