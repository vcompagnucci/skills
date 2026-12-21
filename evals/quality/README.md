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

Results go to `--out`, which must be outside the repo: a path inside it (a `..` or a link back in included) is refused
before anything runs. Rerunning a command skips every answer and verdict that already exists. A folder whose answers
were made for other questions or by another judge prompt refuses the rerun, so use a new `--out`.

`arms.json` names the treatment and control as a path relative to the repo (`skills/agent-trust`), or, for a folder
outside the repo, `path-sha256:` and a 16-hex SHA-256 prefix of its path, each with its git state. The `reads` list in
`<arm><trial>.json` is relative to the skill's plugin folder. The raw `claude -p` transcripts (`<arm><trial>.jsonl`) are
kept for debugging, with the plugin folder written as `<plugin>`, the scratch and temp folders as `<scratch>`, the repo as
`<repo>` and the home folder as `~`. Other paths (a socket under `/tmp`, another tool's folder) stay as they were, and the
transcripts hold the answers in full, so keep results outside the repo (the `--out` guard) and check before sharing them.

## Rubric items hit, and the length gate

The same judge call that scores each answer also lists the rubric items it fully meets (`a_met` and `b_met`, 1-based;
a partly met item is not in the list). Each verdict keeps them as `t_met` and `c_met`. The summary reports, per
skill, the mean items hit per answer for t and c, their difference, and the hit rate (items hit over rubric items, all
answers pooled), next to the 0 to 10 means. An item counts once, however long the answer: extra length adds nothing
unless it covers another item.

The length gate sits in the last summary table: mean chars of t and c, and **LENGTH-ONLY** when t's mean score rose
against control while its mean items hit did not. Read that as "the judge liked the longer answer", not "the skill got
better". `compare` prints the same flag.

## Options

- `--questions DIR` loads `DIR/<skill>.json` instead of `evals/quality/questions/`, so a held-out set kept outside
  the repo can be scored. `--all` then runs the skills that have a file in `DIR`. `arms.json` records a SHA-256 prefix
  (16 hex) of the question file's path (`questions_path_sha256`) and of its content (`questions_sha256`), not the
  questions or the path.
- `--k N` is the number of trials per arm and question (default 2). `--concurrency N` is how many `claude -p` run at a
  time (default 2). The load gate still applies: above a 1-minute load of 20 at most 2 run, above 25 none start.
- `--ids a b` (or `a,b`) runs only those questions. An id that matches no question is an error.

```bash
# one skill, skill vs no skill (the baseline)
python3 evals/quality/ab.py run --skill agent-trust --out ~/somewhere/results/baseline

# after editing a skill: the edited copy against main's copy, same questions and judge
git worktree add ../skills-main main
python3 evals/quality/ab.py run --skill agent-trust --control ../skills-main/skills/{skill} --out ~/somewhere/results/trim-1

python3 evals/quality/ab.py summary --out ~/somewhere/results/baseline

# the same skill against a held-out question set that lives outside the repo
python3 evals/quality/ab.py run --skill agent-trust --questions ~/somewhere/held-out --out ~/somewhere/results/held-out-baseline

# keep or revert: candidate against baseline, each run against the same control
python3 evals/quality/ab.py compare ~/somewhere/results/baseline ~/somewhere/results/trim-1
```

An edit whose delta falls inside the baseline's spread for that skill is inconclusive, not a regression.

## Comparing two runs

`compare BASELINE CANDIDATE` takes two results folders made with the same questions, judge prompt and control (the
baseline is the skill against no skill, the candidate is the edited skill against the same no skill). For each skill in
both it prints, for the score (t minus c) and for the items hit (t minus c), the mean in each folder, the change, and a
95% interval from a seeded bootstrap (2000 draws). Each draw picks questions with replacement, then the trials of each
picked question with replacement, so the interval counts the spread between questions and between runs. "Excludes 0"
is yes when the whole interval is on one side of 0. It refuses folders with other questions or another judge prompt
(`questions_sha256`, `judge_prompt_sha256` in `arms.json`) and notes a different control, `k` or model.

Use it as the keep-or-revert number: keep an edit when the change in items hit has an interval above 0 and the score
does not drop. A score gain with no items gain is the length gate, not a keep.

## Where this departs from agent-evals

- **k is 2.** agent-evals runs every case that gates a decision 15 times (SKILL.md rule 6). At k=2, only large
  deltas mean anything.
- **The judge runs on the subscription alias `opus`,** not a dated API snapshot (rule 13). Each verdict records the
  models the response reported.
- **The judge was calibrated on 3 hand-scored pairs,** not about 100 expert labels (evaluators.md), and by the person
  who built the eval, not a domain expert (rule 1).
- **The held-out split is not in the repo.** These questions are a development set (rule 7). `--questions` scores a
  set kept outside it, but this repo holds none, so until someone writes one, tuning a skill until these numbers rise
  overfits to them.
- **Items hit come from the same judge call as the scores,** so a judge that is generous on one is generous on the
  other. They guard against length, not against the judge's taste, and they are not checked by a second pass.
- **The compare interval is small-sample.** About 8 questions per skill and k of 2 make a wide interval, and it treats
  the judge as noise-free: the same answers judged again could differ, and that spread is not in it.
