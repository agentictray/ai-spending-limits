# Break it before your users do

A test copy only. Before anything runs, say out loud which address and which database you're about to hit, and get a yes. If the test copy shares a database, a queue, an email sender or a payment key with production, stop.

## 1. Write two lines first
- **Must always be true**, at most 3. "A saved edit is never lost." "Nobody is charged twice."
- **Needs a person**: anything hard to undo. Database shape, how data is stored, deleting things.

## 2. Check you can see
You need logs or numbers for each request: how long, did it fail, which query. Nothing to read? Add that before you break anything, or you'll be guessing.

## 3. Write `drill.md`
Pick 5 that fit this app. Name the real part of the code each one hits.

| Break this | Look for |
|---|---|
| 10 times the real traffic on the busiest page or endpoint | What fails first |
| One server killed in the middle of a request | Lost or doubled work |
| The database slow for 30 seconds | Does everything wait? Does it come back? |
| A deploy in the middle of a spike | Errors for people already connected |
| Everyone reconnecting at once | The first minute after an outage |
| One huge customer, file or document | Memory |
| The AI, payment or email provider down | A clear message, or a blank page? |
| The same request sent twice | Two charges, two emails |

For each: the command, what must stay true, how to stop it, and how to put it back.

## 4. Run the loop
One break at a time. Read the logs. Fix what fell over. Run the same break again. Then the next one.
- Easy to undo: fix it on the test copy and go on.
- Hard to undo: stop. Give 2 options and the one you'd pick.
- Same thing still failing after 3 fixes: stop, the approach is wrong.
- Set a limit on time and spending before you start.

## 5. Write down what happened
At the end of `drill.md`: date, what broke, what you fixed, what is still open, and how to turn it off if it happens for real. That's the page they'll want at 3 am.

No test copy, or it's too close to production? Write the plan, leave the step on `fix`, and say what's missing.
