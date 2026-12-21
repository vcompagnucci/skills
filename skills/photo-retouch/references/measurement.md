# Measuring a reference

- **Research and cite every number** (references in SKILL.md step 4, looks, "best practices"). The source is published work, never the agent's taste. Looks come from published recipes with their numbers. An invented batch recolored or flattened the wall, and the photographer called them horrible.
- **The same code measures the reference and the edit**, on the same crop at the same face width, one above the other. The photographer rejected eyeballed looks.
- **Skin color by brightness band** (shadow, mid, light) as a*, b*, C* and hue. Real skin is redder in shadow and yellower in light, and a single average hid wrong shadows.
- **Face shadow is measured on skin only.** An ellipse picks up glasses and hair: it read 28 against 47 L* on one portrait.
- **A small reference shows no fine detail.** Compare local contrast only in the bands it can show, and keep the photo's own sharpness. A ~400 px avatar has no fine bands, and matching them removed the subject's skin texture.

## Finding references

SKILL.md step 4 reads this when the photographer names a brand or page, or gave fewer than three references. Find published photos of the same kind and subject (a team page, a press portrait, a pet on a beach, a product) by photographers or brands known for photo craft: press kits, newsrooms, photographers' portfolios and editorial sites, at the highest resolution offered. A brand, page or person the photographer names counts as their reference. Build its style card first (A named style, below), then import the 3 or more photos of the project's kind and subject that best show the card, from its press kit when it has one.

## A named style

Read this when the photographer names a brand or person whose style they want ("like Apple's photos") and sends no photo of theirs. Their style is what repeats across their published work. One photo of theirs mixes the style with that shoot's light and subject, so the card reads many. The method is Emil Kowalski's `emil-borrow-a-brain` skill run on photos instead of writing (load it when it is installed, and run only the four phases below). It builds a cited style card, never a skill, and installs nothing. Added on 2026-12-07.

1. **Scope.** The corpus is every photo of the project's kind and subject in their portfolio, press kit or campaign archive (their portraits for a portrait project), plus what they published on how they shoot and edit. Count it before collecting. Over 100, collect the 100 latest and name both counts in the reply.
2. **Collect.** List every item with its URL, and the count, in `proceso-notas/estilos/<name>/`. The images go to `work/estilos/<name>/`.
3. **Extract.** One note per photo with the traits step 4 measures (the Tolerances rows below), read in batches by subagents ([speed.md](speed.md) > Agent time).
4. **Cluster** the notes into the card only, `proceso-notas/estilos/<name>/estilo.md`, each trait citing the photos it comes from.

Done when the card exists. Step 4 then imports the 3 or more corpus photos that best show the card as the project's references.

## Building a style

- **A style is global light settings plus background-only ones, with temperature and tint on the background only.** Global tints turned black shirts brown and tanned the skin.
- **From a reference take the background and the direction of light; fit the light itself per photo.** Copying its light clipped 12–16 % of the frame and looked washed out or muddy ("no es poner el filtro y ya"). Exposure and blacks are then fitted per photo (`tools/look_fit.py`).
- **Match skin histograms with the slope capped at 2.5** (`recipe/exacta.py`). Uncapped, it matched exactly and left dark islands. The 3.0 of `MAX_SLOPE` in `portrait-qa/recipe/tone.py` caps fitted tone curves, a different operation.

## Tolerances

The exit of step 5. Each row comes from a correction or a measured failure.

| What | Tolerance | Tool |
|---|---|---|
| Exposure | skin light toward the reference's, at most ±0.3 EV per photo | `look_fit.py` |
| Blacks | black clothing at L* 5–10, p1 not crushed | `look_fit.py` |
| Face clipping | 0 % of the face clipped in any channel, unless the photographer approved it in that style (`look_fit.py` only reports it); pull Highlights and Whites first (−20 and −8 cost 1.5 L* of skin) | `look_fit.py` |
| Frame clipping | 0.12 % of the frame at most, as the approved looks measured | `ref_measure.py` (`clip %`) |
| Skin hue | 120–126° on the vectorscope, on the skin line (~123°), checked before and after every color step: the develop left 115° (pink), +12° turned a face yellow | `color_check.py` |
| Skin color by band | shadow, mid and light each toward the reference's a*, b* and C*, on skin only; C* at most 1.25× natural skin chroma | `ref_measure.py` |
| Neutral wall | a*, b* about 0 unless the style colors it | `ref_measure.py` (`Pared L* a* b*`: each wall box's median, averaged) |
| Fine skin texture | at least 80 % of the base's (SKILL.md step 3) | `band_energy` (`portrait-qa/recipe/measure.py`) |
| Between photos of one set | skin under ΔE 2 apart when they are shown together | `color_check.py <photo> <photo> ...` (ΔE76 between the lit-skin medians of faces with the same `faces[].id` in both photos, and the maximum; on the base grade, before any style) |

For other photos (SKILL.md > Which branch > Other photos), the rows here and the SKILL.md Done-when clauses that name skin, a face or the wall apply only where one exists, while Frame clipping and the gradual-corrections gate ([qa.md](qa.md)) apply to every photo. Where no number is left for what the request changes, the bar's hand-edited test decides.

When the graded master clips (Frame clipping), the lever is `EXPOSURE` in `recipe/grade.py`; the editor's exposure can't bring back what the 16-bit master clipped.

`ref_measure.py` measures a style master as `<photo>-<style>` and the camera original as `<photo>-antes`, besides `<photo>`.
