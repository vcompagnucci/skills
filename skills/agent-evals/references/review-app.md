# Review app

Reuse the team's review app if one exists. Otherwise build a small local app (Python standard-library server plus one HTML page) before reading traces. Raw JSON and spreadsheets make reviewers miss failures.

- Group traces by session and show each conversation in order, with every tool call and its result in one container next to the reply that relies on it.
- Render natively: markdown as HTML, JSON pretty-printed and collapsible, amounts and ids in bold. Collapse long tool results and repeated boilerplate but never hide them, and keep a tool's error or outcome visible while its result is collapsed. Mute only content identical across records, never a whole role. Tool results and system messages hold bugs too. Strip raw HTML and remote images from model output.
- **Leave benchmark grades out of the app, the sampling, and the analysis.** They tell the reviewer what to find, and they are often wrong.
- Open coding takes free-text notes only. A note belongs to the trace and can link to a quote, a tool call, or a timestamp. No dropdowns or labels until the modes exist. Then add a view with one Pass or Fail per trace and mode.
- Keys: 1 Pass, 2 Fail, D defer, arrows to move. Show reviewed versus remaining. Save every change to disk.
- Agent suggestions look different from human notes and each one needs accept or dismiss.
- Show the policy or escalation rule that applies beside the trace, so labels follow the policy and not the reviewer's instinct.
- **Voice calls:** put a seekable player beside the transcript and link notes to timestamps. Judge interruptions, silence, cutoffs, and delivery only from the recording. With a transcript alone, note only what was said.
- Test with Playwright in a separate workspace with its own saved state, so test labels never mix with real ones. Save a label and a note, reload, and confirm both stayed on the right trace. Every key works, and typing 1, 2, or D inside a note triggers nothing. Accept one suggestion and dismiss another: only the accepted one is saved, and the count of read traces doesn't move.
- With no human present, build and smoke-test the app, stop the server, and return the launch command. Never say a review happened.

## While the human reviews

- **Run suggestions only when the reviewer asks,** never as a background scan. Before 30 human-read traces, decline and say why (discover.md "Reading traces", step 3). Store notes where the agent can read and write them, and say when to refresh the app.
- **Suggest only clear matches to problems the reviewer already wrote down.** Start with unread traces in a scope you name (one intent, one week), link each suggestion to its evidence, and return none when nothing clearly matches. Search traces already read only when the reviewer asks. Check the search's coverage first (discover.md, step 4).
- **Accepting a suggestion never marks its trace as read.** Only the reviewer does that, with or without a note. Otherwise the 30-trace and saturation counts fill up with traces nobody read. An accepted note keeps its agent origin, even after an edit.
- **Count each mode in distinct traces,** with the note count shown apart, because three notes on one trace are one failing trace. Link every mode to its notes and every note to its evidence. Show pending suggestions apart from confirmed counts.
- **Grouping notes into modes again never overwrites an assignment the reviewer made by hand.** When the criteria shift, tell the reviewer which earlier traces to re-read.
