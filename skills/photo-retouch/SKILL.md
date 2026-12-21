---
name: photo-retouch
description: "Retouch RAW photos with classical tools, measured against published references with the same code until every number is in tolerance, with an optional local editor to review and export. Use when RAW files arrive or work resumes in a photo project folder; to retouch skin, light, color or the wall; to match a reference look or copy a named brand's or person's style; to render, export or deliver; to build or change the editor; to answer what was touched or whether everything is saved; or for a named operation such as under-eyes, spots, lint, wall stains or backdrop styles."
effort: high
---

# Photo retouch

A photographer and an agent built this method over two studio projects, one correction at a time. The method (classical tools, references measured with the same code as the edit, iteration to tolerance) fits any photo. The template code was validated on studio portraits on a grey seamless wall (Fujifilm X-Trans RAF, flash), so any other photo takes Which branch > Other photos.

Projects live in `$PHOTO_ROOT` (default `~/PHOTOS`), one folder per project, named `<date>-<name>/`. The working code to start from is in [templates/](templates/README.md). [HISTORY.md](HISTORY.md) tells people how each rule was reached.

## The bar

Each rule came from one of the photographer's corrections and keeps its reason beside it. Where no rule applies, the result reads **hand-edited** next to the camera original.

- **Classical tools only.** Every pixel comes from the photo itself, through inpainting, frequency separation, curves, gains and alpha matting. Detection models (face, skin) may locate things. No model writes a pixel, Gemini, Flux, gpt-image, GFPGAN and CodeFormer included. The photographer forbade generative AI on 2026-10-10.
- **From the RAW.** Every edit starts from the RAW develop. The camera JPEG is a target or a QA reference only. When the brief says "no JPG", the project root holds the marker file `.sin-jpg` and no JPEG exists at any step, previews included. [scripts/photo_guard.py](scripts/photo_guard.py) enforces it ([references/guard.md](references/guard.md)).
- **Native resolution, maximum quality.** Never upsample. Exports have no quality option.
- **Contours identical to the camera original.** Where the wall meets skin, hair, lashes or clothing, the edge has no bite, rim, halo, veil or disc.
- **Pimples go, freckles and moles stay.** Eyes, brows, mouth and nostrils are protected zones.
- **Private.** Photos and edits stay on the machine, out of notes vaults, git and third-party services.

## What the photographer reads

The photographer reads the images, not the process (2026-10-15). Every word of method is time and usage they pay for and skip. Read [references/speed.md](references/speed.md) > Agent time before reading any image or starting a subagent.

- **A reply is the result in 1–3 lines** plus the file to look at in `editadas/`. Method, measurements, step lists and attempts go in only when they ask why or what was touched.
- **Process images are theirs to browse** in Finder's gallery. Name the folder in the reply, without opening or describing the images.
- **Ask only for their decisions:** the brief (step 0), taste, which reference or version wins, touching an approved master, the delivery folder, the neutral to white-balance from, installing the guard hook, and stopping one of their processes. Decide and do everything else.

## Where things go

The folder names are Spanish because the templates use them. `tools/` and `recipe/` are the project's own, once `templates/pipeline/` is copied into it.

| Folder | Holds |
|---|---|
| `editadas/` | deliverables |
| `proceso/` | process images, flat |
| `proceso-notas/` | numbers, notes, data arrays and one-off scripts, in subfolders by group |
| `respaldos/` | regression baselines and file backups |
| `originales/` | the RAWs, read-only |
| `work/` | regenerable scratch |
| `tools/` | scripts that run again (measurements, regression checks) |
| `recipe/` | pipeline steps; `recipe/photos.py` holds every decision made by eye |

- **Every image that shows what was done goes straight into `proceso/`**, named `<group>-<name>`: comparisons, masks, alpha and trimaps, dE maps, histograms, numbered candidates, grids, measurement sheets, whole versions. `proceso/` holds images only, in no subfolders, because Finder's gallery opens none (asked on 2026-10-15). The pipeline tools still write subfolders, so port `process_file` when copying them ([templates/README.md](templates/README.md) > Porting). A single crop with nothing drawn and nothing beside it goes to `work/`. 659 images were once stranded in `work/` and `/tmp`, where macOS deleted some.
- **Scripts live in `tools/`, `recipe/` or `proceso-notas/`.** `work/` is regenerated, so a script left there is lost and rebuilt by the next agent.
- **Decisions made by eye are written by hand into `recipe/photos.py`**: spots, kept marks, protected zones, wall marks. A decision inferred at run time drifts between runs and reopens approved spots.
- **The project README is the handoff**, complete for the next agent and in the photographer's language. Its sections are the brief (step 0), what was touched with one table per style (`Qué se tocó en cada estilo` in a Spanish README), the pending list (`Pendiente`), a dated change log ([references/practices.md](references/practices.md) > Every change, step 6) and deliveries.

## Which branch

In an existing project, read its README first. A change to existing code or to an approved master follows [references/practices.md](references/practices.md) > Every change. A question about method with no project open takes the branch it would take in a project, and opens the reference that branch names before answering, because the numbers and the reasons behind them live there.

- **New photos.** Step 0, then copy `templates/pipeline/` into the project and set it up per [templates/README.md](templates/README.md) > How to start. Reuse its tools. The second project rebuilt 16 tools where 7 existed. Port each QA tool a step names from `templates/portrait-qa/` when that step comes up (templates/README.md > Porting). Then steps 1 to 8 in order. With existing styles, step 4 measures their references against the new photos before iterating.
- **Other photos** (outdoors, colored or busy backgrounds, products, no faces, another camera). The same steps, skipping what the photo lacks (the face inventory with no faces, the wall steps with no seamless wall). Which tolerances, gates and Done-when clauses still apply is in [references/measurement.md](references/measurement.md) > Tolerances. Which template calls to change or skip, and how other cameras develop, is in [templates/README.md](templates/README.md) > Other photos. The step 0 message also asks which neutral to white-balance from and names the untested parts in one line.
- **A change to an existing project**, scoped to the photo × style it touches. A spot, mole, wall mark, lint or under-eye zone goes to its step 2 verdict in `recipe/photos.py`, step 3, then steps 6 to 8. A light, color or style change, or an under-eye strength ([references/skin.md](references/skin.md) > Under-eyes), goes to steps 5 to 8, with its numbers (exposure, blacks, clipping, skin hue) in [references/measurement.md](references/measurement.md) > Tolerances. A request that names no project or photo means the project the session is in. With none, ask which.
- **A named operation or a known complaint** (under-eyes, spots, a kept mole, lint, wall stains or marks, darker corners, pink skin, a matte that cuts the subject, a press or company look, grain, flip, exact versions). Find its entry in [references/requests.md](references/requests.md) by its Words line and read it first for its code, approved values and steps. The approved values came from the photographer's corrections, so a fresh guess reopens them. An export or a delivery takes its own branch below.
- **A look to match** (the photographer sends a photo whose look they want). Read [references/measurement.md](references/measurement.md) > Building a style and > Tolerances before planning it, then step 4 with that photo, then steps 5 to 8.
- **A named brand's or person's style** ("like Apple's photos", "in Leibovitz's style"), named in a request or in the step 0 brief, with no photo of theirs sent. Build its style card from their published photos first ([references/measurement.md](references/measurement.md) > A named style), then step 4 with the card's photos as the references, then steps 5 to 8.
- **An export or a delivery** of existing masters. Files from `editadas/` per [references/delivery.md](references/delivery.md) > Exports, with no render and no audit. Done when the files are written and the README's deliveries section has a dated line with the files, format, size and folder. With another agent in the project ([references/practices.md](references/practices.md) > Shared machine), that line goes in the reply.
- **A plain question** ("is everything saved", "show me"). Answer from the files, with no audit. Saved means the editor's versions are in `editadas/versiones.json` ([references/editor.md](references/editor.md) > Versions), the masters are in `editadas/`, and every project file lives outside `work/` and `/tmp`.
- **"What did you touch".** Answer from the README's what-was-touched table, one yes/no line per row for the style asked (matched on its key or its name in `STYLES` of `recipe/styles.py`), in the README's language, rows never merged. Anything that moved beyond what was asked (another photo, an approved value) goes in the first line ([references/practices.md](references/practices.md) > Every change, step 5). A missing table gets built first (in the reply when another agent is in the project) with these rows: exposure, blacks, whites, shadows, highlights, contrast, clarity, WB, saturation, hue, sharpening, NR, grain, vignette, local D&B, blemishes, wall, crop.
- **Build or change the editor.** [references/editor.md](references/editor.md).

## Any agent

The skill runs the same in any harness and at any effort. What changes is what enforces it.

- **Agent control.** Every action a page offers the photographer has a call an agent can make ([references/editor.md](references/editor.md) > Agent control). A change that adds a control adds its call and its line there, in the same change.
- **Guard rules by hand.** Unless `photo_guard.py` runs as a hook (Claude Code only, [references/guard.md](references/guard.md)), check its two rules before every write: project files stay out of `/tmp`, and a `.sin-jpg` project gets no JPEG.
- **Without subagents**, run the mechanical steps inline, with outputs through `| tail`.

## Steps

One step at a time, each "Done when" checked before the next. Where [references/measurement.md](references/measurement.md) > Tolerances or [references/qa.md](references/qa.md) gives a number, the number decides.

0. **Brief.** Ask what the photos are for and for 1–3 photos of how the photographer wants them to look: links, files, any photo whose look they like. They can skip it, and then step 4 finds references and they pick. Ask once, in one message, together with whether the project must have no JPEG.
   Done when the README holds the use, the references given (or "find them") and the JPEG decision.
1. **Develop** to the linear float base (`work/<photo>-base.tif`, float16, values over 1 kept), white-balanced from a confirmed neutral (in the studio, the wall).
   Done when clipped pixels are under 0.005 % (hot pixels only), counted on the 16-bit develop ([templates/README.md](templates/README.md) > Counting clipped pixels), with the count in `proceso-notas/`. When the sensor itself clipped past that bar (`raw.raw_image_visible >= raw.white_level`), no develop can pass. Count it, flag it in the reply and the pending list, and go on. It is not a failed gate.
2. **Inventory** at 100–200 % with coordinate grids, by hand, because automatic detection failed on the first face it met. Faces get one candidate sheet per face (`recipe/spots.py`), with each candidate called heal (pimple, red mark, scratch) or keep (mole, freckle, scar), plus the protected zones (eyes, brows, mouth, nostrils) and, when the brief includes under-eyes, the lower lash lines. The wall gets one mark sheet per photo (`recipe/wall.py`), with each mark called heal or keep and its real center and size from `tools/wall_measure.py`.
   Done when every candidate called heal is in `recipe/photos.py` (`spots`, `wall_marks`), every kept face candidate is in `kept`, every face has its `features` (and `lids` when the brief includes under-eyes), and the sheets are in `proceso/`.
3. **Retouch** per [references/skin.md](references/skin.md). Wall and light take smooth global gains without a mask. A style's wall color is step 5's, on the wall only through the matte ([references/measurement.md](references/measurement.md) > Building a style). When a mask is unavoidable, follow [references/compositing.md](references/compositing.md).
   Done when every candidate called heal shows healed (skin: `tools/compare.py ... --diff` crops; wall marks: `tools/wall_check.py <photo>`), fine skin texture (the finest band of `band_energy` in `templates/portrait-qa/recipe/measure.py`, on the upper face, healed spots excluded) is at least 80 % of the base's for each photo, and the number is in `proceso-notas/`. Then run `recipe/grade.py <photo>`, which writes the master `editadas/<photo>.tif` and the camera original `editadas/<photo>-antes.png` that steps 4 and 5 measure.
4. **References: find, then measure.** The photographer's references come first, whatever they are (a brand or person they name gets its style card first, per Which branch, and the card's photos are the references). When they gave fewer than three, find published ones ([references/measurement.md](references/measurement.md) > Finding references). Import each with `tools/ref_import.py` straight from its URL, file or zip (usage, and why a JPEG reference is safe in a no-JPEG project, in its docstring). Record its URL, credit and the hand-marked faces, walls and blacks in `recipe/references.py`. Measure each next to the photos and the camera original with `tools/ref_measure.py <ref> <photo> <photo>-antes` ([references/measurement.md](references/measurement.md)). The camera original is the reference for everything a style leaves unchanged.
   Done when `recipe/references.py` cites at least three references, all this project's and none left from the template (all the photographer gave, then found ones), the README's brief lists them with the photographer's pick among any found, and every Tolerances row that `ref_measure.py` measures has its number on the sheet or in `proceso-notas/estilos/medida-<ref>.json` for each reference and each photo.
5. **Iterate** until the photo is excellent, on crops or at preview size, one case per affected photo, since a fix that helps one site can hurt another. Each round changes one thing, measures with the same code as the references (`tools/style_pilot.py` for panel settings, `tools/ref_measure.py` on a rendered style; usage in their docstrings), writes a numbered candidate `proceso/<group>-r<NN>.png` with the reference above it, and compares against [references/measurement.md](references/measurement.md) > Tolerances. A change that touches the wall through the matte follows [references/compositing.md](references/compositing.md). When two rounds in a row move no number toward its target, change the approach instead of the amount.
   Done when every number is inside its tolerance, every case passes the [references/qa.md](references/qa.md) gates, and at 100 % the photo reads **hand-edited** next to the camera original. A number that no approach brings inside goes to the README's pending list with its reason, counts as a failed gate in step 8's percent, and is named in the reply. With more than one passing candidate, put them side by side in one sheet in `proceso/` and wait for the photographer's pick before step 6. With one, go on.
6. **Render** only the photo × style that changed (`recipe/grade.py`, and `recipe/styles.py <photo>` for the styles), with the QA sheets scoped the same way. The full set runs once, at the end of the request. Before the render, clone the previous masters with APFS (`cp -c`) into `respaldos/<version>-antes-<change>/` at the project root, with the `editadas/` tree intact ([references/practices.md](references/practices.md) > Every change, step 1). They are the regression baseline, for the agent only. Then write what should change, photo × style and where, to `proceso-notas/<version>/esperado.txt` for step 7 to check. A skin-step change (`kept`, spots) names the face, not just the mark ([references/skin.md](references/skin.md) > Kept marks). When a fix in shared code would move approved masters nobody asked about, render the one asked about first, show it, and ask before the rest. Command, speed and who runs it are in [references/speed.md](references/speed.md); the master format in [references/delivery.md](references/delivery.md) > Masters.
   Done when the clones and `esperado.txt` predate the render, the masters are written, and every skipped output had an unchanged input fingerprint.
7. **Regression and QA.** Compare decoded pixels against those clones with `tools/compare_masters.py`. File hashes differ anyway, because the ICC header carries a timestamp. Then check at 100 % (200 % on contours) at fixed zones: face, hair edge top and sides, clothing edge, far wall, black clothing. Re-run the [references/qa.md](references/qa.md) gates on every changed photo × style at native resolution, since step 5 passed them on crops, where edge defects hide. For a deliverable, one auditor subagent ([references/speed.md](references/speed.md)) then checks the changed masters at the same zones and returns a defect list.
   Done when every master is pixel-identical, changed exactly where `esperado.txt` names, or listed `NUEVO` by `compare_masters.py` and named in `esperado.txt`; the qa.md gates pass on every changed master at native resolution; and each remaining defect, the auditor's included, is in the README's pending list.
8. **Hand over.** Write before/after sheets with `tools/antes_despues.py --before respaldos/<version>-antes-<change>/editadas <photo>:<style> ...` for each photo × style that changed (porting it, and which masters get no sheet, in [templates/README.md](templates/README.md) > Porting): camera | before | after | what changed as a dE76 map, written to `proceso/`. Reply as What the photographer reads says, with an honest percent done: the share of gates passed, with what is left in the README's pending list.
   Done when the README has the deliveries line (dated, as in the export branch), today's dated change-log entry and every failed gate in its pending list; each changed photo × style has its `proceso/antes-despues-<photo>-<style>.png` or the tool's `sin cambios` or `nuevo` line; and `pgrep -fl` lists no process the agent started.
