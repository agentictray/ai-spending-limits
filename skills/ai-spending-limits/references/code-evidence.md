# Where the 7 steps come from

Everything here was published by Anthropic between October and December 2026 and read on 28 December 2026. Anthropic is measuring itself. We didn't check its numbers, and your repo won't get the same ones. These are the rules it says it works by. The skill is made by [Traiano](https://github.com/agentictray), not by Anthropic.

## 1. Give every task one owner
[The political economy of multi-agent governance](https://www.anthropic.com/research/multi-agent-governance), 9 December.
- Eight Claude Sonnet 5.5 assistants saw the same request. It got done exactly once 20% of the time. With "first to claim it does it", 100%.
- When the one who claimed it went quiet, the task stayed undone. With a claim that expires, another assistant finished it every time.
- Agents that passed on their conclusions got stuck on a wrong answer. Passing on only what they saw helped Opus 5.5 and Sonnet 5.5, not Haiku 5.5.
- Inside Anthropic, a short rule or note has settled nearly all the cases of agents colliding.
- Limit: the numbers are from a lab simulation. The bigger Opus 5.5 already got 87% with no rule.

## 2. Prove it runs
[Migrating our Messages API to Rust](https://www.anthropic.com/research/migrating-api-to-rust), 25 November, and [How the Claude Code team thinks about verification](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/), 16 November.
- The rewrite passed about 98% of its tests. On real traffic only about a quarter of the inputs matched the old version.
- An audit of the ported tests found more than 100 weakened assertions.
- Limit: that quarter is about what the API sent to the model. Replies were compared separately.

## 3. Let the change pick its reviewer
[Our PRs doubled every 45 days](https://claude.dev/blog/our-prs-doubled-every-45-days/), 8 December, and [How the Claude Code team does code review](https://claude.dev/blog/solving-code-review-at-anthropic/), 15 October.
- By early November about a third of changes to its apps went in with no human review, where its policy allows. Reverts went from 4.9 to 1.6 per 1,000 between June and October, with more than 7 times as many changes.
- A complicated decision tree flagged too many safe changes. Describing the system and asking the model worked better.
- They tuned it on 12 months of their own incidents, reverts and fixes, with part held out. `backtest` and `blind` are our small version of that.
- Limit: many things changed at once. Quick fixes aren't counted as reverts. They also run automated bug and security review on every change, and only trusted authors get the lighter paths.

## 4. Stop the review after 3 rounds
[How the Claude Code team does code review](https://claude.dev/blog/solving-code-review-at-anthropic/), 15 October.
- One change went through more than 50 rounds overnight. About 59% of what the reviewer kept flagging had been there since its first look.
- After the changes (a cap of 3 rounds, new code only, name the kind of bug, no repeats) fewer changes needed many rounds.
- Limit: they changed several things together, so the cap alone didn't do it.

## 5. Break it before your users do
[Using a "chaos loop" to harden the Claude Docs launch](https://claude.dev/blog/chaos-loop-claude-docs-launch/), 17 November.
- Two weeks of breaking a test copy on purpose. 7 of the 10 scenarios they rehearsed then happened for real. 60 server errors in 2 billion requests.
- Limit: about $125,000 of AI at list price, for a very big launch. The author guesses $3,000 to $10,000 for a small stack and hasn't tried it.

## 6. Delete rules your agents wrote
[The governance study](https://www.anthropic.com/research/multi-agent-governance), 9 December, [Evidence from scaling agents](https://www.anthropic.com/institute/scaling-agents), 15 December, and [Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/), 8 December.
- Claude added a rule in more than 1 in 5 of the sessions studied, and deleted one in about 1 in 100.
- One agent team asked another agent for permission 61,435 times in a day, after piling up paperwork for simple commands.
- Telling a support agent to look every order up again raised its cost by about 23% with no gain.
- Limit: in the experiment, it wasn't clear that fewer rules made the work better. They do cost reading time on every run.

## 7. Add agents only if the job splits
[Evidence from scaling agents](https://www.anthropic.com/institute/scaling-agents), 15 December.
- On 14 internal tests, 100 agents got to 95% of the final score about 10 times faster than 10 agents, for about 1.14 times the tokens.
- It depends on the job. Their scaling factor went from 0.38 to 0.91. `scale` uses the same idea: 0 means extra agents don't help, 1 means twice the agents, twice as fast.
- Limit: an average of tests on one model. Halfway there, 100 agents cost 2.5 times the tokens.

## What is ours
The score, the script, the 14-day window, the 25-rule limit, the cut-offs of 0.8 and 0.4, the wording of every prompt and file, and the choice of these 7 out of everything Anthropic wrote.

If they use Claude Code, Anthropic has its own tools for parts of this: `/code-review`, `/ship`, `/doctor prompt-audit`. Say so. This skill works with any agent, and starts from what broke in their repo.
