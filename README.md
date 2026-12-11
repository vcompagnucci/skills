# skills

Skills I build to get more out of my own work, from building AI agents to designing apps. Models half-remember the details, so each skill holds what the sources actually say and cites every claim.

## Install

```bash
npx skills@latest add vcompagnucci/skills
```

Or, in Claude Code, install it as a plugin:

```
/plugin marketplace add vcompagnucci/skills
/plugin install vcompagnucci@vcompagnucci
```

Plugin skills are namespaced, so you call them as `/vcompagnucci:agent-evals`, `/vcompagnucci:apple-hig`, and so on. Claude still picks them up on its own when your request matches.

## Agents

- **[agent-harness](./skills/agent-harness/SKILL.md).** The loop, tools, state and human handoffs around any agent, and when to buy one instead.
- **[agent-evals](./skills/agent-evals/SKILL.md).** Evals from the first traces to production, on Hamel Husain and Shreya Shankar's method. 157 linked sources.
- **[agent-security](./skills/agent-security/SKILL.md).** Keeping an agent that reads untrusted text and calls tools from being turned against its users. 321 sources.
- **[system-prompts](./skills/system-prompts/SKILL.md).** Writing, reviewing and migrating the system prompt and instruction files an agent runs on. 330 sources.
- **[agent-trust](./skills/agent-trust/SKILL.md).** Lauren Tan's method for trusting an agent's work enough to leave it alone. She built it on coding agents and her automation bots, and the skill also applies it to support agents. 88 claims, each with its source, and where she changed her mind the newest position wins.

## Design

- **[apple-hig](./skills/apple-hig/SKILL.md).** Apple's Human Interface Guidelines for iPhone, iPad and Mac apps. 119 pages.

## Photos

- **[photo-retouch](./skills/photo-retouch/SKILL.md).** Retouching RAW portraits with classical tools, measured against the camera original, plus an optional local editor to review and export them. Working code included.

## Evals

`evals/triggers.json` holds the prompts that should load each skill (`expect`, with `accept` for a neighbor that is also right) and prompts that should load none (`expect: null`), with `runs` as k. `evals/run_triggers.py` runs them against Claude Code. It needs `claude` logged in, so CI does not run it, and it uses your own skills at `~/.claude/skills` or in a plugin, so it tests what you have installed (a symlink to `main` tests `main`).

```bash
python3 evals/run_triggers.py                       # every case, k from the file (3 runs each)
python3 evals/run_triggers.py --runs 1              # one run per case
python3 evals/run_triggers.py --case hig-tab-bar    # one case; repeat --case for more
python3 evals/run_triggers.py --json /tmp/runs.json # also write every run, with its cost and what it loaded
```

- Each run is a fresh `nice -n 19 claude -p --model sonnet` in an empty temporary folder, so nothing but the skills can tell it what to do. At most 3 run at once, and it will not start when the 1-minute load is above 25 or free memory is under 30 %.
- It reads `--output-format stream-json` for a `Skill` tool call and stops the run at the first one of this repo's skills. A run that makes 8 tool calls without one, or takes over 240 s, is cut off.
- A case with `expect` passes a run when the first of this repo's skills the run called is `expect` or an `accept`. A case with `expect: null` passes when none of this repo's skills was called; any other installed skill is listed in parentheses and does not fail it. pass@k counts a case when at least one of its k runs passed, pass^k when all did. The exit code is 1 when a case fails pass@k.
- It never uses `--dangerously-skip-permissions`. It passes `--permission-mode default` and `--tools` with a read-only list, because your own settings may allow Bash and a trigger test must not run commands. Fewer tools than a normal session means the test is not a perfect copy of one.
- A run that ends at its skill call costs little and reports no cost. One that answers without a skill runs to the end: about 0.19 USD at list price on the first run (8 of 27 cases), and the report adds up only those. `python3 -I evals/test_run_triggers.py` tests the runner's parsing and verdicts offline, and CI runs it.

## License

MIT, see [LICENSE](./LICENSE).

Two parts keep their own licenses: see [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md).
