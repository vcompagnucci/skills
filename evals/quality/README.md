# Quality A/B

Answers "does this skill make the answer better?" for each skill, and catches an edit that makes it worse.

`questions/<skill>.json` holds about 8 realistic tasks per skill. Each has a rubric of what an expert answer must
contain, written from the skill's references (every item names its `file#heading`), and one typical wrong claim.

`ab.py` answers each question k times in two arms with Sonnet, from the same empty folder, with Read as the only tool
and no user settings, CLAUDE.md or MCP servers:

- **treatment (t):** the skill folder under test, copied into a one-skill plugin, and told to invoke it first.
- **control (c):** no skill (`--disable-slash-commands`), or another copy of the skill with `--control DIR`.

A blind Opus judge then sees the question, the rubric and the two answers of one trial as A and B, scores each 0 to 10
and picks a winner. Trial 1 uses a seeded random order and trial 2 the other one, so position bias cancels. The
summary reports, per skill, the treatment's win rate, both means and the delta. It also reports the delta per trial and
the treatment's run-to-run spread, which is the noise floor. It checks that every treatment run invoked the skill and
no control run did, and whether the longer answer won.

Results go to `--out`, outside the repo. Rerunning a command skips every answer and verdict that already exists.

```bash
# one skill, skill vs no skill (the baseline)
python3 evals/quality/ab.py run --skill agent-trust --out ~/somewhere/results/baseline

# after editing a skill: the edited copy against main's copy, same questions and judge
git worktree add ../skills-main main
python3 evals/quality/ab.py run --skill agent-trust --control ../skills-main/skills/{skill} --out ~/somewhere/results/trim-1

python3 evals/quality/ab.py summary --out ~/somewhere/results/baseline
```

An edit whose delta falls inside the baseline's spread for that skill is inconclusive, not a regression.

## Where this departs from agent-evals

- **k is 2.** agent-evals runs every case that gates a decision 15 times (SKILL.md rule 6). At k=2, only large
  deltas mean anything.
- **The judge runs on the subscription alias `opus`,** not a dated API snapshot (rule 13). Each verdict records the
  models the response reported.
- **The judge was calibrated on 3 hand-scored pairs,** not about 100 expert labels (evaluators.md), and by the person
  who built the eval, not a domain expert (rule 1).
- **There is no held-out split.** These questions are a development set (rule 7). Tuning a skill until these numbers
  rise overfits to them.
