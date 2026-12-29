# Boxes to fill

Only a person does this. Never give your agent the login of a billing page.

## 1. Facebook and Instagram ads, for Ads agent

Today: nothing stops it.

- [ ] Open Billing, then Payment settings
- [ ] Set an Account Spending Limit of $1,500
- [ ] Next month, add $1,500 to it yourself. The agent never does

**Watch out:** This limit never starts again by itself. It counts everything since the day you set it, not one month. In the API you type cents: 30000 is $300.

**When it works:** All ads stop, though they still say Active.

## 2. Stripe key, for Support bot

Today: nothing stops it.

- [ ] Open dashboard.stripe.com/apikeys and click Create secret key
- [ ] Choose custom permissions, not full access
- [ ] Leave Refunds, Payouts, Transfers and Issuing on None. Give Read to the rest it needs
- [ ] Swap the key, then expire the old one

**Watch out:** There's no amount limit on a key. Permission is the limit, so an agent with Write on refunds can refund everyone.

**When it works:** A permission error.

## 3. Claude Code, for Night test agent

Today: nothing stops it.

- [ ] In scripts, add --max-budget-usd 5 --max-turns 30 to every claude -p
- [ ] At your desk, add the daily hook with $15 (see code-caps.md)

**Watch out:** --max-budget-usd only works with -p. The answer that crosses the line still finishes, so leave room.

**When it works:** The run ends with error_max_budget_usd.

## 4. SEARCH_API_KEY, for Price research

Today: nobody looked.

- [ ] Find the limits page of this service
- [ ] Set $30 a month. If it can't stop by itself, use a prepaid balance

## 5. Claude API, for Support bot, Night test agent, Price research, Ads agent

Today: only an alert.

- [ ] Make a workspace for each agent and move its key there
- [ ] Open platform.claude.com/spending/spend-limits
- [ ] Under Workspace limits pick the workspace, click Set limit and type the amount a month: Support bot $200, Night test agent $150, Price research $100, Ads agent $50
- [ ] Add an email notification at half of it

**Watch out:** Don't leave the agent in the default workspace: a limit there can miss some usage.

**When it works:** Error 400, You have reached your specified workspace API usage limits.

## 6. GitHub Actions, for Night test agent

Today: only an alert.

- [ ] Open Settings, then Billing, then Budgets and alerts, then New budget
- [ ] Pick Actions and type $50
- [ ] Tick Stop usage when budget limit is reached (in an organization: Limit usage...)

**Watch out:** Without that tick you get emails at 75, 90 and 100% and the jobs keep running. It only counts from the day you make it.

**When it works:** New jobs don't start.
