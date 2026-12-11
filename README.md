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
- **[agent-evals](./skills/agent-evals/SKILL.md).** Evals from the first traces to production, on Hamel Husain and Shreya Shankar's method.
- **[agent-security](./skills/agent-security/SKILL.md).** Keeping an agent that reads untrusted text and calls tools from being turned against its users. 321 sources.
- **[system-prompts](./skills/system-prompts/SKILL.md).** Writing, reviewing and migrating the system prompt and instruction files an agent runs on. 330 sources.
- **[agent-trust](./skills/agent-trust/SKILL.md).** Lauren Tan's method for trusting an agent's work enough to leave it alone. She built it on coding agents and her automation bots, and the skill also applies it to support agents. 88 claims, each with its source, and where she changed her mind the newest position wins.

## Design

- **[apple-hig](./skills/apple-hig/SKILL.md).** Apple's Human Interface Guidelines for iPhone, iPad and Mac apps. 119 pages.

## Photos

- **[photo-retouch](./skills/photo-retouch/SKILL.md).** Retouching RAW portraits with classical tools, measured against the camera original, plus an optional local editor to review and export them. Working code included.

## License

MIT, see [LICENSE](./LICENSE).

Two parts keep their own licenses: see [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md).
