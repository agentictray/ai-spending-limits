# How to settle each step

The script covers what git can show. This is the rest.

## 1. One owner per task
Ask: "How many agents work on this at once, and how do they know what to pick up?"
- One at a time: `skip`.
- Pass: an assigned owner or a claim, **and** a time limit. A claim with no time limit is a `fix`: if that agent dies, the task is stuck.
- Look for the same work done twice: two merged changes days apart with near-identical titles, or branches with the same name and a number.

## 2. Prove it runs
- Open the CI file. Do the tests really run on every pull request, or only on main, or behind a condition?
- Follow the run recipe from a fresh clone. If you had to guess one step, it's a `fix`.
- Look for tests an agent could have weakened: deleted assertions, `skip`, longer timeouts. `git log -p -S'skip' -- tests` helps.
- **Rewrite or migration?** Tests are not enough. Run old and new on the same inputs:

```
python3 SKILL_DIR/scripts/changes.py compare "python3 old.py" "python3 new.py" inputs/
```

`inputs/` holds one input per file, sent to both on stdin. Or give one file with an input per line. It groups the differences: same kind, usually same bug. Fix the biggest group first, run it again. For a web service, write a 5-line wrapper that reads a request from stdin and prints the reply. Remove customer data from inputs first. The new version must never charge, email or write to the real database.
An input where the old version disagrees with itself is left out and listed.

## 3. The change picks its reviewer
- Every `high` path in `risk.json` needs a real person in CODEOWNERS. A line that also names a bot doesn't count: the bot can approve alone.
- CODEOWNERS does nothing unless the branch rules require it. You can't see that in git. With `gh` signed in: `gh api repos/OWNER/REPO/rules/branches/main`. Otherwise ask.
- Can a change edit the rules that judge it? Those files belong in `high` too: CI, CODEOWNERS, REVIEW.md, CLAUDE.md, AGENTS.md, risk.json.

## 4. Stop after 3 rounds
- Pass: written review rules with a stop. In the reviewer's prompt, REVIEW.md, or a setting of the tool. Quote the line.
- No AI reviewer? Then `skip`, and say what it would add.
- With `gh`, look at the last 20 merged pull requests and count pushes that came after a review. Any with 5 or more? Name the pull request, not the author.

## 5. Break it first
Ask: "When did you last break a test copy on purpose, and who can undo a release?"
- Pass needs both: a drill in the last 90 days, and one step that undoes a release (a flag, a rollback command, a redeploy of the last version).
- Library, CLI or app with no server: judge undo only. Can they pull a bad version, and did they ever have to?
- Has a server? Then [drill.md](code-drill.md).

## 6. Rules to delete
Read every rule in `audit.json` under `rules`. For each one, ask in this order:
1. **Is it still true?** Look for the file, command or tool it names. Gone? Delete.
2. **Did a person ask for it?** `agent: true` means the commit was made with an agent. Check the commit message. No person, no reason? It's a note, not a rule.
3. **Can a tool do it?** Formatting, imports, "run the tests": a linter, hook or CI check does it every time. Move it there, then delete.
4. **Does it say it twice**, or fight another rule? Keep one.
5. **Is it only shouting?** "Be careful", "IMPORTANT: double-check your work". Delete.

Keep rules about money, safety, privacy and law, even if they look old. Ask about those.
The limit of 25 and "5 times more added than deleted" are ours, not Anthropic's.

## 7. More agents
Time one real job twice: once with 1 agent, once with 4, from the same starting commit.

```
python3 SKILL_DIR/scripts/changes.py scale 60 30
```

First number: minutes with 1 agent. Second: with 4. Other sizes: `--agents 2 8`. Stop the clock when the result is good enough to merge, not when the agents say they're done. Jobs that split: many separate files, tests, translations, research questions. Jobs that don't: one deep bug, one design.
