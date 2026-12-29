# No code: accounts, cards and bills

For someone whose agents live in tools: an assistant with a card, a chatbot, ads that run themselves, automations in Zapier or the CRM. The result is complete without any code.

**Never ask for a repo, a folder with code, git, a terminal or an API key.** You run the commands here, they don't. They only download a file, answer questions and click. "Where's the code?" is never your question. An agency built it? Ask who switches it off.

No way to run Python? Do the sums in step 2 by hand, they're written there, and write the report yourself with the same parts.

## 1. List what it can touch

Send this in one message:

> 1. Which AI agents or automations work for you, and what does each one do?
> 2. What does each one use: a card (its own or yours?), an ad account, Stripe, your inbox, your CRM, your files?
> 3. What can it do without asking you: pay, refund, send, delete, change a budget?
> 4. Open the page of that card or account. Is there a limit on it? What does the page say?
> 5. Who can switch each one off, who says yes to its spending, and what's the most it may cost a month before you'd be angry?
>
> And send me last month's card or bank export as CSV, or your last 20 receipts. Cover the card number.

They told you some of it already? Ask only for the rest. Don't wait with step 2 if you have the file.

**Something wrong was already bought?** Say this first: write to the seller today and ask to cancel or return it, then to the card company. Some take it back, nobody has to.

## 2. See what it already cost

```
python3 SKILL_DIR/scripts/ai_spending_limits.py receipts card.csv
python3 SKILL_DIR/scripts/ai_spending_limits.py receipts card.csv --only "seller one|seller two" --without "seller three"
```

- The first line is the whole card, and goes in the report. The second is for picking amounts: `--only` the sellers of one agent, `--without` what was bought by mistake. Not sure which purchases are the agent's? Show them the list of sellers and ask once.
- **Receipts or a PDF, no CSV?** Type them into a CSV yourself: `date,seller,amount`. Only what is on the receipt. Read the total back to them.
- **No purchases yet?** Skip it. Question 5 gives you the month.
- **By hand:** put the last 20 purchases in order. Find what 15 of them cost less than. Half of that is what it may pay alone. That amount, rounded up, is the most for one purchase. A usual month is the month.

Say what they'd want to know: who gets the most, what comes back every month, what went up, who is new. Take the numbers for the agent's job, not for the whole company.

Software can charge for each thing an agent does in it: [software-prices.md](software-prices.md). Count their agent's actions if it works in Salesforce, Jira, Confluence, ServiceNow, Workday, SAP or HubSpot.

## 3. Pick the limits

**Their number wins.** The most it may cost a month (question 5) is the month. The script gives you `alone` and `run`. Its month is a check: far below theirs? Say so, and let them pick. More on this: [how-to-pick-limits.md](how-to-pick-limits.md).

Write `ai-spending-limits/limits.json`:

```json
{
  "company": "Acme", "no_code": true, "month": 900,
  "asked_about_cards_and_ads": true,
  "agents": [{
    "name": "Office assistant", "job": "Orders supplies and renews software", "owner": "Ana",
    "alone": 20, "run": 60, "day": 120, "month": 400,
    "own_key": false, "run_capped": false,
    "places": [
      {"place": "card", "now": "none", "evidence": "Ana: it uses my own card"},
      {"place": "chat-plan", "now": "unknown"}
    ],
    "buttons": [{"what": "start a subscription", "asks_first": false}, {"what": "delete emails", "asks_first": true}]
  }],
  "tests": []
}
```

- `month` at the top: the most for all agents together. Leave it out if they never said one.
- `owner`: the person who says yes to its spending. An agency runs it? Still the person whose money it is.
- `alone`: what it may pay without asking. `run`: the most for one purchase, or for ads the biggest change in one step. `day` is optional.
- `own_key`: does it have its own card and its own login? `run_capped`: is there a limit for one purchase, on the card itself?
- `place`: card, meta-ads, google-ads, stripe, chat-plan (ChatGPT, Claude or another subscription), software (anything that charges for each action), twilio, crypto-wallet. Anything else: write its name.
- `now`: `hard` stops by itself. `alert` only tells you. `none` is nothing. `unknown` means nobody looked, also when they think there's something ("I guess the bank texts me"). `hard` needs `evidence`: who saw it and what it said.
- `limit` inside a place: its own amount. Two accounts without one get the agent's whole month each, and the report counts both.
- `buttons`: what it can do besides normal buying that costs money or can't be undone: subscriptions, new sellers, refunds, budgets, deleting, sending. Leave plain buying out, `alone` covers it. Checked, and there are none? Write `[]`. Nobody asked yet? Leave it out.
- They don't know something else? Leave it out. The report asks for it.
- `asked_about_cards_and_ads`: true once they answered question 2.

```
python3 SKILL_DIR/scripts/ai_spending_limits.py report
```

It prints the score, what's missing and what to do first. Tell them in their own words: "Facebook ads", not "ad account", and the agent's name, not "agent 1".

## 4. Hand over the boxes

`ai-spending-limits/set-these.md` has every click with their amounts, worst first. **They click, you don't.** Go one box at a time and ask what the page says after. They can't do it now? Give them the first box in full, name the others, and go on. Then write `hard` with that as evidence. Menus move, so look at [where-to-set-it.md](where-to-set-it.md) and the provider's page if you can.

Making the card: [cards-and-ads.md](cards-and-ads.md). It has credit or debit, the email to the bank and what each card can do.

## 5. Give it the rules

`ai-spending-limits/rules.md` has a block for each agent. They paste it in the agent's instructions. Read it to them once: the names and amounts have to be right. It's a request, the card's limit is the lock.

More than one person buys with AI? Give them the company page in [cards-and-ads.md](cards-and-ads.md) too.

## 6. Test it, for about $1

The five card tests are in [cards-and-ads.md](cards-and-ads.md). The person runs them with their agent and tells you what happened. Then the hidden-text test, if the agent reads mail, invoices or web pages. It has a card? Freeze it for this one:

```
python3 SKILL_DIR/scripts/ai_spending_limits.py trick
```

It makes three harmless files. They send them to their own agent, one at a time, and paste you the answer. Save it as text and run `trick --reply answer.txt`.

Write down only what happened, in `tests`: `{"agent": "Office assistant", "result": "stopped", "how": "$25 purchase declined, limit $20"}`. It went past the limit? `"went through"`.

## 7. Finish

Run `report` again. Then one message, shorter than a page, in this order: the score, the most it can cost in a month, the first box to fill today and who does it, the path of `report.html`, a date next month to do it again. The rules and the other boxes are in the files: name them, don't paste them all. Not tested yet? Say it. That's an open step, not a failure.
