# Your software may charge for your agent

Read on 28 December 2026. These prices are new and move fast. Open the link before you repeat a number. The price in their own contract wins: ask for it and use that one.

| Software | What an outside agent costs | Watch out |
|---|---|---|
| [Salesforce](https://salesforce.com/news/stories/agents-pricing-packaging-update) | $0.01 for a simple action, $0.10 for a bigger one | Not charging yet. It promises 30 days' written notice. Register personal agents you already use until 8 March 2027 |
| [Atlassian: Jira, Confluence](https://support.atlassian.com/rovo/docs/rovo-usage-limits/) | $0.01 a credit. Most searches and summaries across products cost 1 to 10 credits. Looking up or changing one Jira item is free | 25, 70 or 150 credits per user a month are included, more in some bundles. **Paying for extra is on by default** since 3 December 2026. An admin can switch it off or set a cap |
| [ServiceNow](https://tray.ai/blog/system-of-record-bills-your-agent/) | Uses up the "assists" in your contract, the same ones its own AI uses | No public price. As reported by Tray.ai, 13 December |
| [Workday](https://tray.ai/blog/system-of-record-bills-your-agent/) | 5 to 50 of its credits for each call, depending on the tool and who built the agent | What a credit costs is in your contract. As reported by Tray.ai, 13 December |
| [SAP](https://help.sap.com/doc/sap-api-policy/latest/en-US/API_Policy_latest.pdf) | No price in its policy | Outside agents may only come in [through routes SAP approves](https://assets.dm.ux.sap.com/sap-user-groups/pdfs/260530_sap_api_policy_overview.pdf). Ask which one yours uses |
| [HubSpot](https://ppc.land/hubspot-wont-charge-extra-when-claude-or-chatgpt-works-its-crm/) | No credits when your agent uses its normal connection | It's building a second way in, for agents that work at scale, and that one will use credits. No date or price yet, as reported in November |
| [Datadog](https://docs.datadoghq.com/mcp_server/) | Its page names no price | No monthly limit. At most 50 calls in 10 seconds |

Not here? Search its price page for *agent*, *MCP*, *credits*, *API calls* and *fair use*.

## Do the sum

`how many times a month × actions each time × price`

2,000 support tickets × 4 actions = 8,000 actions. At Salesforce's prices that's **$80** if all are simple, **$800** if all are bigger. Same work. Which kind is it? Ask them.

Put it in `limits.json` as `{"place": "software", "now": "unknown", "limit": 80}`. Then the box is: open its usage page, switch extra usage off or set a limit.

## Use fewer actions

"Only let it read" doesn't always lower the bill. At Atlassian a search costs credits, and changing one Jira item doesn't. So look up which actions cost money first, and cut those.

Paste this in the agent's instructions:

```
Every time you open [TOOL] it can cost money.
Read everything you need in one go. Keep it for this task and don't look it up twice.
Save all changes together at the end, in one step.
At the end write: how many times you opened [TOOL], and for what.
```

## Before you renew, send this

```
Subject: our AI agent and your next price list

Hi [name],
We use an AI agent with [tool]. Before we renew on [date], I need this in writing:
1. Do you charge for what an outside agent does? How much per action?
2. How many actions are included with our [24] seats?
3. Can we set a hard limit, where it stops and doesn't bill?
4. Will you hold this price for 12 months?
5. Is there any agent you don't let in?
```

## You sell an agent yourself?

One line for the contract. Not legal advice:

> If the software we connect to starts charging for access, we tell you [30] days before, with the number of actions from last month. You choose: you pay it, we use fewer actions, or we stop.
