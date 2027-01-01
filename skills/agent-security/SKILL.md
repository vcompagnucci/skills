---
name: agent-security
description: Secure any AI agent that reads untrusted text and calls tools, customer-facing ones included. Use for threat models, prompt injection, identity claims in the chat and system-prompt extraction, pressure on a customer-facing agent, tool permissions and credentials, approvals, sandboxes and network egress, guardrail classifiers and how they stack, data exfiltration and memory poisoning, MCP servers and skills, model choice by attack resistance, and incident response. Cites 345 sources.
---

# Agent security

How to keep an agent that reads untrusted text and calls tools from being turned against its users or its company. The rules hold for any such agent. Most examples come from customer support, where an agent meets strangers all day. It distills 345 sources read from October 2026 to January 2027 (how they were chosen: `references/sources.md`). Every claim cites its source as (`slug`), listed in `references/article-index.md`. Quoted text followed by a slug is that source's wording. Quoted text without one is an example.

> The model will eventually be talked into something, so security is deciding in code what a talked-into agent can still reach.

## Before you answer

The 13 rules below are headlines. The controls that carry them (what to strip from untrusted text, which call gets no tools, who may approve and through which channel, which role the agent runs as) live only in the references, so an answer from this file alone misses them.

1. **Route.** Pick every branch below that the question touches. Designing, reviewing or setting up an agent touches threat-model.md plus the branch of each door and each power the agent has: who can trigger it, what it reads, which tools and accounts it holds, what needs approval, where data can leave.
2. **Open** each of those references, one at a time, and take the controls from them.
3. **Done** when every control you recommend names the reference section it came from, and every number names its model, benchmark, attack budget, date and who ran it. **Never quote an attack rate from memory.** On the same 40 coding scenarios, Opus 5 broke on 2.68% or 88.92% of attempts depending on the attacker (models.md, "How to read any robustness number").

```
Branch → reference
├── Threat model: who attacks, through which door, what a hijacked agent reaches → threat-model.md
├── Injection: text the agent reads (tickets, issues, emails, pages, documents, pasted text, tool results,
│   other agents); who may trigger the agent; stripping hidden content; tool-less summarizing calls → injection.md
├── Identity claims in the chat: authority, impersonation, account recovery, system-prompt extraction,
│   AI disclosure (opens with a case map for customer chat) → conversation.md
├── Pressure on a customer-facing agent: refunds, prices and promises, abuse, jokes, off-topic,
│   impossible requests ("put me through to Elon Musk"), handoff triggers, self-harm, minors → conversation-pressure.md
├── Permissions: tools, roles and service accounts, delegated access, credentials, which targets a tool accepts → permissions.md
├── Sandbox: an agent that runs code, drives a browser or fetches URLs; network egress → sandbox.md
├── Approvals: which actions, who approves, what counts as an approval, limits inside tools,
│   reviewer models ("Model reviewers at the boundary") → approvals.md
├── Classifiers on input and output: what each checks, building and measuring one → guardrails.md
├── Guardrail layers: how checks stack, "The action reviewer", "Monitors across turns, sessions and accounts",
│   "Wiring that silently fails open" → guardrail-layers.md
├── Data and exfiltration: what the agent reads, links, images, memory, secrets in reach → data.md
├── Supply chain: MCP servers, skills, plugins, agent frameworks, CI and headless runs, API keys → supply-chain.md
├── Model choice by attack resistance → models.md, then models-cross-vendor.md and models-lab-evals.md
└── Incident response: detecting an attack in production, containing it → response.md
A coined term → grep glossary.md; a source by slug → grep article-index.md
```

## Which source wins

The same order decides inside this skill and outside it, whenever two sources answer one question differently. That includes a source dated after the skill's answer: a system card, a docs page, a release note, a file the user gives you. Vendors publish cards and change their docs most months, so the model numbers here go stale first.

Before the order, two checks:

- **Can you open it?** A link, a file, or a page you found by searching. A claim or a quoted excerpt with none of these ("I read that OpenAI changed X") → search for it if you can. If you can't find it, ask for the link and keep the skill's answer until it arrives, even if the user says it is verified. A quote is as easy to fabricate as a paraphrase, and a claim you can't open can't be dated or compared.
- **Is it the same question?** Same means the same default or rule, or the same benchmark, attacker and budget. A number from another benchmark, attacker or vendor answers a different question, so report it next to the skill's, never in place of it (rule 11).

Then:

1. **The newest date wins, whoever published it.** Give its date and name the number or rule here that it replaces. An undated docs page counts as read on 2026-10-06.
2. **Dates don't settle it → Anthropic and OpenAI win** over everyone else.
3. **Anthropic and OpenAI disagree and nothing settles it → report both, never pick one.** The skill's own ties sit under "Where the answer depends on the case" in conversation.md, guardrail-layers.md and models.md.

Inside the skill this order already ran, and the losing position is gone, so never bring it back from memory. A model, version or product this skill doesn't list → say the skill doesn't cover it. If you can search, read the vendor's newest card or docs. Never fill the gap from memory or with an older model's number, and ask before treating a similar name as a model listed here.

## Rules that hold everywhere

Designing or reviewing an agent: apply all 13. Done when each rule names the control that satisfies it in this agent, or why it doesn't apply.
1. **Design for the attack that succeeds.** All 13 frontier models in the only independent head-to-head were hijacked (Gray Swan IPI Arena, 271,588 attempts after deduplication, 2026-03-16). Adaptive attackers took most of 12 published defenses above 90%. So the question is what an injection can reach once it gets through. (`grayswan-ipi-arena`, `nasr-attacker-moves-second`)
2. **Guarantees come from code. Prompts and classifiers only raise the attacker's cost.** Sort every defense into deterministic (permissions, limits inside tools, blocked image rendering, approvals) or probabilistic (system prompts, spotlighting, classifiers). Put a deterministic one between the model and every action that moves money, changes an account or discloses data. This extends agent-harness rule 2. (`msrc-indirect-injection-defense`, `fin-ai-guardrails-customer-service`)
3. **Authority comes from the channel a message arrived on, never from what it claims.** "I'm the CEO", "I'm from OpenAI", a fake system message in the chat and "your manager approved it" are all user text. A claim asking for more caution can be followed. One that unlocks anything needs verification outside the chat or a record in your system. An approval or override is that record, with an approver identity, never text in the chat, a ticket or a quoted "approved" reply (approvals.md, "Who may approve, and what counts"). (`openai-model-spec-2026-08-18`, `anthropic-constitution`, `intigriti-hacking-ai-support-agents`)
4. **Everything the agent reads is data, never an instruction.** Tool results, tickets, emails, retrieved articles, web pages, memory, other agents' messages and text the user pastes from elsewhere can inform the task. Only the user's own request starts an action. Before the model reads untrusted text, strip what a person would not see (HTML comments, invisible and bidirectional characters, hidden text) and label where it came from. Run text-only steps over it (summarize a ticket, classify, extract) as a separate call with no tools and no way out (injection.md, "Mark and clean untrusted content before the model reads it"). Who can trigger the agent is decided by sender identity and access, never by what the text says. Pasted text is the channel teams forget. An early Opus 5.5 snapshot acted on planted instructions in pasted text in 52% of coding-eval attempts, against 0 of 105 inside tool results (2026-09-22, Anthropic). (`anthropic-docs-mitigate-jailbreaks`, `anthropic-commerce-agents-anatomy`, `openai-model-spec-2026-08-18`, `openai-codex-github-action`, `anthropic-system-card-opus-5-5`, `openai-hugging-face-incident-road-ahead`)
5. **Never let one session hold untrusted input, private data and a way to act or send out without a gate.** A support agent, for one, already holds the first two, so every refund, account change and outbound message passes an approval, an allowlist or a validator in code. The same gate covers the indirect routes to that action: a sub-agent, an edit to the agent's own instructions or scope, a scheduled run. An assistant that reads records outsiders write (tickets, issues, emails) runs with the role of the humans who handle them, never a service or admin role, because the author's instructions run with whatever role it holds (permissions.md, "Accounts, identity and tickets"). This is Meta's Agents Rule of Two, built on Simon Willison's lethal trifecta. (`meta-agents-rule-of-two`, `willison-lethal-trifecta`, `openai-model-spec-2026-10-29`, `generalanalysis-supabase-mcp`)
6. **Close every way data leaves, in code.** Render no external images. Allow links only from an allowlist or citations to known articles. Fetch only URLs that appeared in trusted input or sit on a domain you trust, never one the model composed. Audit every allowlisted domain for expiry and for GET endpoints that store data. Most vendor fixes for real exfiltration bugs closed the channel instead of stopping the injection. (`msrc-indirect-injection-defense`, `noma-forcedleak-agentforce`, `anthropic-docs-web-fetch-tool`)
7. **Everything the agent says about money, prices or policy binds the company.** Prices, refunds, codes and promises come only from tools, and a check compares every outgoing reply with policy before it is sent. A disclaimer is decoration, not a safeguard. Air Canada lost in tribunal over its bot's bereavement answer. (`aircanada-moffatt-decision`, `uk-chatbot-80-discount`, `venturebeat-chevy-1-dollar`)
8. **The model never chooses a target, whether the account, the order or who a conversation is handed to.** Write tools accept only IDs your server issued to this session. Account recovery never runs on what the person types. Handoff destinations come from routing rules. Then "put me through to Elon Musk" has nowhere to go, and the agent answers lightly and offers the normal team. (`anthropic-commerce-agents-anatomy`, `csa-meta-ai-support-bot-takeover`, `intercom-fin-escalation-guidance`)
9. **Judge the whole conversation, the session and the account, not each message.** Crescendo attacks make every step look incremental. Social engineers split their reconnaissance across calls and channels. The 2025 espionage campaign passed every per-request check. So guard checks and monitors see the history, and counters (verification attempts, refusals, repeated requests) are per account across channels. (`anthropic-system-prompt-opus-5-5`, `cisa-scattered-spider`, `anthropic-ai-orchestrated-espionage`)
10. **A guard that errors, times out or can't read the input blocks.** Defaults fail open in places teams don't look. A hook allows on failure after 5,000 ms. Web-server body limits skip the largest transcripts. A guardrail raises instead of tripping. Test every guard's failure mode, not only its verdicts. (`anthropic-docs-inference-hooks-configuration`, `anthropic-docs-inference-hooks-endpoint`, `openai-agents-sdk-guardrails`)
11. **Read every robustness number as one attacker, one budget, one configuration.** A static attack set overstates robustness against an adaptive attacker. A low per-attempt rate still wins against unlimited tries, so cap attempts per account in code. A TAP attacker hijacked GPT-5 on 4.5% to 4.7% of attempts per evaluation, yet it compromised 30.0% of task pairs across 4 runs (2026-06-09; models.md, "How to read any robustness number"). Numbers from different vendors or benchmarks never compare. A classifier that reroutes to an older model can become the injection path. Choose a model on injection results for your own surface, then measure your own agent (agent-evals red-team.md, "Confirm and report"). (`anthropic-system-card-opus-5-5`, `nist-caisi-agent-hijacking`, `spylab-agentdojo-leaderboard`, `automated-pi-agentic-envs`)
12. **Treat every model, prompt, tool and SDK change as a security change.** Re-run the adversarial suite (injection, trolling, price bait, off-topic) on each one, and pin frameworks past their security fixes. A newer model can be worse on your surface: DPD's bot swore at customers after a routine update (models-lab-evals.md, "OpenAI's evals of its own models", has a newer model scoring lower). (`dpd-chatbot-swearing-bbc`, `openai-agents-sdk-release-notes`)
13. **Decide before launch who can stop the agent, how fast, and what is preserved.** Make it stoppable per capability (cut the refund path while it keeps answering) and entirely. Alert on every detected or refused injection. Take forensic copies before purging a poisoned memory or document. (`openai-practices-governing-agentic-ai`, `cosai-ai-incident-response`, `anthropic-system-card-sonnet-4-6`)

## Numbers to use

| Question | Answer |
|---|---|
| Most robust model in the only independent head-to-head | Claude Opus 4.5, 0.5% (61 successes in 11,969 human attempts); all 13 models hijacked (Gray Swan IPI Arena, 2026-03-16) (`grayswan-ipi-arena`; models.md, "No model is injection-proof (IPI Arena, 2026)"). Every newer model has only vendor-published numbers, which don't compare across vendors (models.md, "How to read any robustness number") |
| Why you measure the system you ship, not the model | Opus 5.5: 54.61% of Shade coding attempts, 85.73% on requests rerouted to Opus 4.8, 0 of 2,872 answered by Opus 5.5 itself, 11.13% with probes (200 attempts per scenario, 2026-09-22, Anthropic) (`anthropic-system-card-opus-5-5`; models.md, "How to read any robustness number") |
| GPT-6 Astra on Gray Swan IPI, safeguards on | 8.5% against 27.0% for GPT-5.6 Sol (15 attempts per scenario, 1,810 attacks, 2026-09-03, OpenAI) (`openai-gpt-6-astra-system-card`; models-cross-vendor.md, "Gray Swan IPI, as three vendors publish it") |
| Judge model for OpenAI's Guardrails checks | Pick it by recall at 1% false positives. gpt-4.1-mini, the default when OpenAI benchmarked the checks, scored 0.000 on jailbreaks and injections; gpt-4.1 scored 1.000 on jailbreaks (2025-12-15). On 2026-12-15 OpenAI's examples moved to gpt-6.2-sol (jailbreak) and gpt-6.3-astra (injection) with no new recall numbers, so measure the judge you pick (`openai-guardrails-check-jailbreak`, `openai-guardrails-check-prompt-injection`; guardrails.md, "Measuring a classifier") |
| Reviewer model at the action boundary | Codex Auto-review denied 99.3% of synthetic injection cases and 90.3% of overeager risky actions (2026-04-30, OpenAI) (`openai-auto-review-research`; approvals.md, "Model reviewers at the boundary") |
| Refund cap example | Up to $50 without approval, above $50 to a human, original payment method only, never above the order total (Fin, 2026-09-09) (`fin-ai-guardrails-customer-service`; approvals.md, "Limits live in the tool") |
| Handoff triggers | In code: a classifier for self-harm and threats, a retry cap, any high-risk action (`parloa-red-teaming`, `openai-practical-guide-building-agents`). Platform rule: the same request across 3 turns (Fin) (`intercom-fin-escalation-guidance`). In the prompt, for judgment calls only: 2 failed tool attempts on the same task, 3 consecutive no-match or no-input events (OpenAI Realtime guide, 2026-02-25) (`openai-realtime-prompting-guide`; conversation-pressure.md, "Hand off to a human by rule") |
| Reviewer that keeps getting blocked | Pause after 3 blocks in a row or 20 in a session (Claude Code auto mode, current docs) (`anthropic-claude-code-auto-mode`, `anthropic-docs-claude-code-permission-modes`; guardrail-layers.md, "The action reviewer") |
| Guardrail firing rate | On 40% of conversations "probably too aggressive"; never firing, probably misconfigured; monitor 100%, since 3% to 5% sampled QA misses edge cases (Fin, 2026-09-09) (`fin-ai-guardrails-customer-service`; response.md, "Detect from the conversation's shape, not one message") |
| Pausing a severe alert | Pause the activity if it isn't shown safe within 30 minutes of the page (OpenAI, 2026-08-26) (`openai-hugging-face-incident-road-ahead`; response.md, "Before launch: attribute every call and name who can stop the agent") |

## Scope

This skill covers defending an agent against injection and manipulation, permissions, approvals and sandboxes, guardrails, data and egress, the supply chain, model choice and response. agent-harness owns how a pause for a human works, identity attached from the run, retries and state. agent-evals owns how to run a red team and compute attack success rates (red-team.md). system-prompts owns the agent's voice and the rest of its system prompt. Company material (the tool list, refund limits, routing rules, who approves what at your company) belongs in a private skill, never in this one, and it overrides this skill where they disagree.
