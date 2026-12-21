---
name: agent-trust
description: Trust an AI agent's work enough to leave it alone, by Lauren Tan's (poteto) method. She built it on coding agents and automation bots; this skill also applies it to customer support agents. Use when an agent repeats a mistake and you're deciding where the fix lives (design, tool limits, validators, evals, prompt, human review), giving an agent a way to prove its work, choosing what counts as proof, deciding how much it may do without approval, or reviewing agent output at volume. Cites 99 sourced claims.
---

# Agent trust

Lauren Tan (@poteto, pstack's author) said this between April and December 2026, almost all of it about coding agents, and from October also about the Grok Bot automation bots she builds for non-coders. Each step gives a coding example (her words) and a support example (this skill's application, unless marked as hers). Sources for each section are under the named heading of [`references/sources.md`](references/sources.md), where "Changed positions" lists what she revised; the newest position is the one written here.

**If the agent in the question writes code, read [`references/coding-agents.md`](references/coding-agents.md) before you answer.** This file gives the method; that one gives what code needs on top: the proof for each kind of change (a bug's failing test and then its passing one, a recording of the UI flow, the same check run on main after merge), the committed CLI and feature map that make proof routine, and which comments to delete.

Her frame is a **trust ladder**: low on it, you are stuck micromanaging. The rungs used here (watching every run, then approving each result, then **sampling** what already happened) are this skill's synthesis, not her words. You climb it with two things together: an agent that can **close the loop** by proving its own work, and an environment (code, tools, data, knowledge) built so it steers the agent toward the right move. Sources: "Trust is the bottleneck".

## The procedure

Run it whenever an agent got something wrong, or you want an agent to do more with less watching.

When the question proposes a plan (a prompt rule, a cap, a time limit, a human gate, more agents), walk it the same way every time:

1. Name the steps below, and the gardener's routine, that the situation touches.
2. Hold the plan against every bullet and the **Done when** line of each step it touches, and name each check it fails in the step's own words. For step 4, list the four checks one by one, each marked met or missing.
3. Answer each part of the plan by name: keep it, move it to a higher rung, or drop it, with the reason.

An answer that paraphrases a step drops the checks the plan fails, and those are what the user needs to hear.

### 1. Close the loop first

Ask: can the agent check its own result in the real system, the way a person would, and hand back an **artifact**? If it can't, build that before anything else. Verification is the limiting step. Every other improvement waits on it, and more agents without it produce unchecked work faster.

- Coding agent: it launches the app, reaches the changed feature and records what happened. That takes a small committed CLI that launches and drives the app, a map of every feature and how a user reaches it, and a dev environment that comes up the same way every time (seeded data, test users, one command).
- Support agent: after an action it reads the account back to confirm the change landed, and the reply names the data it relied on. Her own non-coding example: a booking isn't finished because an email went out; the appointment has to be saved and the customer confirmed. For whoever builds the agent, the loop is a harness that replays real past cases through the agent and grades each result (the `agent-evals` skill covers building one).
- Version the verifier and fix it like code, because everything else rests on it. When it says green and the result is wrong, observe, diagnose and fix the verifier.
- The harder a system is to inspect and control, the worse agents do in it. Give the agent the inspection tools a person would use, or build them.

Sources: "Verification closes the loop", "The verification skill".

**Done when** the agent, with no help from you, can run a real case end to end and hand back evidence of the result.

### 2. Put the fix on the highest rung that holds

A correction typed into one conversation helps one run. The environment is the agent's most durable memory (the codebase; for support, the knowledge base, macros and past replies), and agents copy whatever it shows them, workarounds included. So every repeated mistake becomes a constraint in the system or it spreads. Her 12-20 post: "whenever you find yourself correcting your agent, tell it to 'shift left'". She gave no gloss; this skill reads it as moving the catch to an earlier, cheaper stage. Rungs, strongest first:

1. **Design** makes the mistake impossible. One paved path, where the shortest path is the right path. Coding: the architecture or data structure. Support: the tool itself, such as a refund tool that can't exceed the order total, or an action that doesn't exist without a verified identity. A design that needs escape hatches, or the same workaround repeated in many places, means this rung is the one that's wrong.
2. **A hard check** whose error message names the fix. Coding: types, lint, CI. Support: a schema or validator on tool inputs and outputs, a guard that blocks the action and says why. Write the check before cleaning up old cases, because it stops the bleeding. If the pattern is already common, the check fails only when a change adds more.
3. **A test.** Coding: a behavior test, property test or fuzzing. Support: an eval case built from the real failure.
4. **Prose** last (a system-prompt rule, a doc, a skill), because nothing fails when the agent skips it. If a lesson needs judgment and has no structural form, make the instruction prominent and add an example of the failure. A comment that justifies a workaround is prose too: delete it with the workaround. In her Cursor timers story (11-14 talk), agents patched with `setTimeout` and wrote comments explaining why each quick fix was justified, and timers spread everywhere until the app's performance suffered.

Human review is off this list. A reviewer who must catch the same mistake every time is the problem this step removes. A class of mistake counts once it has happened twice. Asking for the smallest or quickest change plants a bandaid the next agent copies, so let the fix reach the root cause even when that is more invasive.

Sources: "Where a fix goes", "The codebase is memory".

**Done when** each mistake class names the rung that now enforces it, or why every higher rung failed, and the new check has been seen failing on a real past instance of the mistake.

### 3. Prove the work, every time

Ask for proof. "Done" and "it ran without errors" are reports. Work is verified once the result happened in the real system and was right.

- State the finish condition up front, as a check that can pass or fail. Asking the agent to "prove empirically" pushes it from claiming to running.
- Match the proof to the work. Coding: the real command's output, a recording of the flow, before and after profiles. The full list by kind of change is in coding-agents.md, "Proof by type of change". Support: the tool call and its result, the account state read back, the policy the reply applied.
- The output carries its evidence and says "inconclusive" when a check couldn't run. A confident answer without evidence is a warning sign. For a support agent, inconclusive means hand off to a person.
- A different agent from the author judges the work, either grading offline in the replay harness or checking live before the result ships. Spend its tokens on running the work and on formal checks, not on adversarial critique in the abstract, which gets lost in nitpicks.
- For a costly promise tests rarely reach (two retries overlapping, events arriving out of order), model it formally: one property, seen failing on a broken variant first. A pass shows the system matches the model, never that the model is what you wanted, so pair it with running the real thing, and layer it under the constraints and empirical checks rather than instead of them.

Sources: "What counts as proof", "Formal verification".

**Done when** every result in the batch has an artifact someone could challenge without replaying the run.

### 4. Raise autonomy only when it is earned

A loop you don't trust compounds bad work: "if your inner coding loop produces slop, then automating that loop just produces more slop" (11-14 talk). Let an agent act alone only after all four hold:

- Someone did the task by hand, or watched the agent do it, so you know what good looks like.
- The agent has the tools and signals a person would use.
- Every stage proves its work and can **stop the line** when the work misses the bar. Coding: triage finds expected behavior, the fix is too risky. Support: identity can't be confirmed, the request is outside policy, the action can't be undone.
- You read transcripts and turned repeated failures into tools, checks or eval cases.

Then hand it the work with a brief that names the goal, a finish condition that can pass or fail (a time limit doesn't count), its permissions and an escape hatch. Long runs keep a decision log, and the review reads the part that flags what needs attention.

Sources: "Loops, autonomy and review".

**Done when** the four checks hold and the brief names all four parts. Until then, a person watches or approves each result.

## The gardener's routine

Once an agent works at volume, review becomes **sampling**. You still taste the food, just not every dish.

- Each day, scrutinize a sample of what the agent did, or have another agent scan every result for shortcuts and regressions. Her review "shrunk into looking at verification artifacts" (11-14 talk): videos, screenshots, diagrams, formal verification.
- When the same mistake shows up across runs, fix the environment (step 2) instead of the one run. A one-off needs nothing.
- Revert, correct, add the check. Keep the environment in a state you'd be happy to see copied, because the agent copies it.
- Irreversible actions keep a person. Her pstack rule: "Always pause for irreversible writes: force-push to shared branches, deploys, data deletion, customer messages." For a support agent every reply is a customer message, so replies are gated too, and so are refunds, closed accounts and deleted records. Her 10-03 remark is that where a result verifies, a one-way door can become a two-way door. This skill applies it to replies (her rule does not say this): the gate starts as a person approving drafts, and moves to sampling once replies verify.

Sources: "Loops, autonomy and review".

## Rules for every case

- **Start with zero rules and skills.** Watch how the agent fails, add a rule or skill only when a failure repeats, and keep it only if a blinded comparison shows it helps: the same real task with and without the text, a judge that doesn't know which is which, and a prune rule set before the runs. Delete what fails: she warns extra text can hurt model performance. A hard check or a better tool beats a new rule. This covers rules guessed from expected mistakes. Sources: "Skills and rules".
- **Rules a law or a contract imposes** (disclosures, identity checks, complaint handling) go in from day one, on the highest rung that holds them. This exception is Vito's extension for regulated support work, not something she said.
- **Code for the mechanical, agents for the fuzzy.** Whatever can be done the same way every time (a calculation, a lookup, a format) goes in code someone can rerun. The agent chooses hypotheses, reads evidence and decides when a person is needed. When an agent keeps doing something by hand, have it write the tool it wishes it had. Sources: "Skills and rules".
