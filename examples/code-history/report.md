# lamp-shop: 1 of 7

Checked on 2026-12-28 with ai-spending-limits, on `main`.

## Fix these first

1. **Put a person on billing and login** Most of what broke was there, and nobody has to look.
2. **Tell the AI reviewer when to stop** Copy REVIEW.md: all bugs in round 1, stop after round 3.

## The 7 steps

| | Step | Result | What we saw |
|---|---|---|---|
| 1 | Give every task one owner | CHECK | 10 of your last 28 changes are signed by an agent. Up to 2 landed in one day. Ask how tasks get handed out. |
| 2 | Prove it runs | FIX | CI runs your tests. Nothing tells an agent how to start the app and use it like a person. |
| 3 | Let the change pick its reviewer | FIX | No CODEOWNERS file. A login change and a typo get the same review. |
| 4 | Stop the review after 3 rounds | FIX | Nothing tells your AI reviewer when to stop. |
| 5 | Break it before your users do | CHECK | When a change broke, the fix took 28 hours (median). Look for a drill in the last 90 days. |
| 6 | Delete rules your agents wrote | PASS | 3 hard rules, 18 words. In 180 days you added 0 and deleted 0. |
| 7 | Add agents only if the job splits | CHECK | Time one real job with 1 agent, then with 4. |

## What broke

18 of 139 changes since 2026-02-01: 0 reverted, 18 repaired by a fix within 14 days. Nobody has read the pairs yet, so expect false alarms. A quick fix is not always a disaster, so read this as "needed a second look". Some examples, from the older part of your history:

| Change | What happened | After |
|---|---|---|
| b4734469ef Bigger buttons | fixed by 530cb2b17a | 26 hours |
| 59270a1845 Reset by email | fixed by 97e9f404d7 | 14 hours |
| fa6003d9d6 Charge in euros | fixed by f68311d672 | 34 hours |
| b0c5ce7e5c Round tax per line | fixed by dd1a1d314c | 33 hours |
| fe4eb98779 Shorter session | fixed by d6d7f75819 | 32 hours |
| 68b68535d9 Search by color | fixed by 647476f94b | 33 hours |
| 7666130247 Search by color | fixed by 8af67622c3 | 38 hours |
| 74f1877f46 Retry failed cards | fixed by e945bbc814 | 31 hours |
| dc4fa405ba Add yearly plan | fixed by ed437685d6 | 5 hours |
| 1428527bc3 Add Google sign-in | fixed by bde982847f | 35 hours |
| c87708c416 Sort by price | fixed by 82c8d642ee | 29 hours |
| 684c0f78e9 Add Google sign-in | fixed by 2d4e0ad73b | 25 hours |
| 31f604562e Retry failed cards | fixed by 5111afdd99 | 26 hours |
| 63da5d7a43 Split refunds | fixed by 95afb0df5b | 21 hours |

## Who has to look, if you used this map

[risk.json](risk.json), tried on 42 changes from 2026-08-27 to 2026-11-28. The map was built on older changes only.

| Risk | People | Changes | Of the ones that broke |
|---|---|---|---|
| High | 2 | 11 (26%) | 4 of 4 |
| Medium | 1 | 19 (45%) | 0 of 4 |
| Low | 0 | 12 (29%) | 0 of 4 |

## Your rules

3 hard rules, 18 words. Added in 180 days: 0. Deleted: 0.

| Rule | Where | Since | Written with an agent |
|---|---|---|---|
| Always run the tests. | CLAUDE.md:2 | 2026-02-01 | No |
| Always use the auth helper. | CLAUDE.md:3 | 2026-02-01 | No |
| Always write small changes. | CLAUDE.md:4 | 2026-02-01 | No |
