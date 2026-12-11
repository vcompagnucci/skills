#!/usr/bin/env python3
"""Lints the skills in skills/ and the trigger cases in evals/triggers.json; .claude/check.sh runs it on a full check.

    python3 -I .claude/lint_skills.py [ROOT]

ROOT (default: the repo root) is the folder that holds skills/, README.md and evals/. Every error starts a line,
`error  PATH: MESSAGE`, and the exit code is 1 when there is any. The error of a "Which source wins" section is followed by
its diff, on the lines below.

- Each skills/NAME/SKILL.md has frontmatter with a `name` equal to its folder NAME and a non-empty `description`.
- Each relative link in a SKILL.md and in README.md points at a file or folder that exists. Links with a scheme
  (https:, mailto:), links that start with `#`, fenced code and inline code are skipped.
- Each backticked path in a SKILL.md and in references/**/*.md that starts with one of the skill's own folders
  (`references/x.md`, `scripts/y.py`) and ends in a file extension points at a file that exists in that skill. A path
  that starts with any other folder (`recipe/grade.py`, `tools/compare.py`) is a path in the user's project, and a path
  with a placeholder, a glob or a space is not a path: neither is checked. Fenced code is skipped.
- The "Which source wins" section is the same in every SKILL.md that has one, except for the lines that name the skill's
  own sources (SOURCE_BLOCK says which, and why). A difference prints as a diff against the shared text, under its error.
- evals/triggers.json parses, every case has a unique `id` and a `prompt`, and `expect` and `accept` name only skills
  that exist in skills/ (`expect` may also be null: a prompt that should load no skill).

Python 3.10+, standard library only.
"""

import difflib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SCHEME = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*:|//)")
FENCE = re.compile(r"^\s*(?:```|~~~)")
CODE_SPAN = re.compile(r"`[^`\n]*`")
INLINE_LINK = re.compile(r"\[[^\]]*\]\(\s*(?:<([^>]+)>|([^)\s]+))(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
LINK_DEFINITION = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))")
BLOCK_SCALARS = {">", ">-", ">+", "|", "|-", "|+"}
INLINE_CODE = re.compile(r"`([^`\n]+)`")
INLINE_PATH = re.compile(r"(?:\./)?([\w.-]+(?:/[\w.-]+)+)")  # folders and a file name: no space, <, >, *, { or ellipsis
EXTENSION = re.compile(r"\.[A-Za-z0-9]{1,5}$")
LOCATION = re.compile(r"(?:#[\w-]*|:\d+(?:-\d+)?)$")  # `file.md#anchor` and `file.py:12` name the file
SKILL_FOLDERS = {
    "references",
    "scripts",
    "templates",
    "agents",
    "assets",
}  # folders a skill may have, even when one is missing

# The "Which source wins" section: one text in the skills that have it, apart from the slots, which are lines that name
# the skill's own sources. Each entry is (label, pattern). A line that matches a pattern is shown as its label, so a
# literal line must be the same word for word and a slot line only has to open and close as the pattern says. A slot is
# there only where the lines differ by what the skill is about, never by what the rule says:
#   intro          which sources can postdate the skill (cards, SDK releases, papers) and what goes stale first
#   claim          the example of a claim nobody can open ("I read that OpenAI changed X")
#   same-question  what counts as another question (another benchmark, channel, model family)
#   noun, date     what rule 1 replaces (number, rule, default), and the day the skill's undated pages were read:
#                  each skill was last checked on its own day (agent-harness 2026-10-05 in its sources.md, system-prompts
#                  2026-10-22 in its references), and system-prompts dates its pages bullet by bullet
#   tail           which reference files hold the skill's own ties between Anthropic and OpenAI
#   closing        what the skill says about positions that already lost, and about models or tools it doesn't list
SOURCE_HEADING = "## Which source wins"
SOURCE_BLOCK = (
    ("## Which source wins", r"## Which source wins"),
    ("", r""),
    (
        "{intro}",
        r"The same order decides inside this skill and outside it, whenever two sources answer one question "
        r"differently[.,] \S.*",
    ),
    ("", r""),
    ("Before the order, two checks:", r"Before the order, two checks:"),
    ("", r""),
    (
        "- **Can you open it?** A link, a file, or a page you found by searching. {claim} If you can't find it, ask for "
        "the link and keep the skill's answer until it arrives, even if the user says it is verified. A quote is as "
        "easy to fabricate as a paraphrase, and a claim you can't open can't be dated or compared.",
        r"- \*\*Can you open it\?\*\* A link, a file, or a page you found by searching\. A claim .* → search for it if you "
        r"can\. If you can't find it, ask for the link and keep the skill's answer until it arrives, even if the user "
        r"says it is verified\. A quote is as easy to fabricate as a paraphrase, and a claim you can't open can't be "
        r"dated or compared\.",
    ),
    (
        "- **Is it the same question?** {same-question}",
        r"- \*\*Is it the same question\?\*\* .*report it next to the skill's.*",
    ),
    ("", r""),
    ("Then:", r"Then:"),
    ("", r""),
    (
        "1. **The newest date wins, whoever published it.** Give its date and name the {noun} here that it replaces. "
        "An undated docs page counts as read on {date}.",
        r"1\. \*\*The newest date wins, whoever published it\.\*\* Give its date and name the [a-z ]+ here that it "
        r"replaces\. An undated docs page counts as read on \S.*\.",
    ),
    (
        "2. **Dates don't settle it → Anthropic and OpenAI win** over everyone else.",
        r"2\. \*\*Dates don't settle it → Anthropic and OpenAI win\*\* over everyone else\.",
    ),
    (
        "3. **Anthropic and OpenAI disagree and nothing settles it → report both, never pick one.**{tail}",
        r"3\. \*\*Anthropic and OpenAI disagree and nothing settles it → report both, never pick one\.\*\*(?: \S.*)?",
    ),
    ("", r""),
    ("{closing}", r"Inside the skill \S.*"),
)


def scalar(value: str) -> str:
    """Return a frontmatter value without its quotes."""
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return value[1:-1]
        return decoded if isinstance(decoded, str) else value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def frontmatter(text: str) -> dict[str, str] | None:
    """Return the top-level `key: value` pairs between the first two `---` lines, or None without that block."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    fields: dict[str, str] = {}
    index = 1
    while index < len(lines):
        line = lines[index]
        index += 1
        if line.strip() == "---":
            return fields
        key, separator, value = line.partition(":")
        if not separator or not key or key[0].isspace():
            continue
        value = value.strip()
        if value in BLOCK_SCALARS:
            block = []
            while index < len(lines) and (not lines[index].strip() or lines[index][0].isspace()):
                block.append(lines[index].strip())
                index += 1
            value = " ".join(part for part in block if part)
            fields[key.strip()] = value
        else:
            fields[key.strip()] = scalar(value)
    return None


def relative_links(text: str) -> list[str]:
    """Return the link targets of a Markdown text that point into the repo, without their #anchors."""
    targets = []
    fenced = False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        line = CODE_SPAN.sub("", line)
        found = [match.group(1) or match.group(2) for match in INLINE_LINK.finditer(line)]
        definition = LINK_DEFINITION.match(line)
        if definition:
            found.append(definition.group(1) or definition.group(2))
        for target in found:
            target = target.split("#", 1)[0].split("?", 1)[0]
            if target and not SCHEME.match(target):
                targets.append(target)
    return targets


def check_links(file: Path, root: Path) -> list[str]:
    """Return one error per relative link in `file` that does not resolve."""
    where = file.relative_to(root)
    errors = []
    for target in relative_links(file.read_text(encoding="utf-8")):
        path = root / target.lstrip("/") if target.startswith("/") else file.parent / target
        if not path.exists():
            errors.append(f"{where}: link to {target} does not resolve")
    return errors


def skill_paths(text: str, skill_folders: set[str]) -> list[tuple[int, str]]:
    """Return (line, path) for each backticked path that starts with one of the skill's folders and ends in an extension."""
    found = []
    fenced = False
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        for span in INLINE_CODE.finditer(line):
            match = INLINE_PATH.fullmatch(LOCATION.sub("", span.group(1).strip()))
            if match and match.group(1).split("/")[0] in skill_folders and EXTENSION.search(match.group(1)):
                found.append((number, match.group(1)))
    return found


def check_inline_paths(folder: Path, root: Path) -> list[str]:
    """Return one error per backticked path in the skill's SKILL.md and references/ that is not a file of the skill."""
    folders = SKILL_FOLDERS | {path.name for path in folder.iterdir() if path.is_dir()}
    errors = []
    for file in [folder / "SKILL.md", *sorted((folder / "references").rglob("*.md"))]:
        if not file.is_file():
            continue
        for number, target in skill_paths(file.read_text(encoding="utf-8"), folders):
            if not (folder / target).exists() and not (file.parent / target).exists():
                errors.append(f"{file.relative_to(root)}:{number}: `{target}` is not a file of the skill")
    return errors


def source_block(text: str) -> list[str] | None:
    """Return the lines of the "Which source wins" section, up to the next `## ` heading, or None without one."""
    lines = text.splitlines()
    if SOURCE_HEADING not in lines:
        return None
    block = lines[lines.index(SOURCE_HEADING) :]
    for index, line in enumerate(block[1:], 1):
        if line.startswith("## "):
            block = block[:index]
            break
    while block and not block[-1].strip():
        block.pop()
    return block


def check_source_block(file: Path, root: Path) -> list[str]:
    """Return the error, with a diff against the shared text, when the file's "Which source wins" section departs from it."""
    block = source_block(file.read_text(encoding="utf-8"))
    if block is None:
        return []
    shared = [label for label, _ in SOURCE_BLOCK]
    seen = [next((label for label, pattern in SOURCE_BLOCK if re.fullmatch(pattern, line)), line) for line in block]
    if seen == shared:
        return []
    where = file.relative_to(root)
    diff = difflib.unified_diff(shared, seen, "shared text (SOURCE_BLOCK)", str(where), lineterm="", n=1)
    return [f'{where}: the "Which source wins" section differs from the shared text:\n' + "\n".join(list(diff)[2:])]


def check_skill(folder: Path, root: Path) -> list[str]:
    """Return the errors of one skills/NAME folder."""
    file = folder / "SKILL.md"
    where = file.relative_to(root)
    if not file.is_file():
        return [f"{folder.relative_to(root)}: no SKILL.md"]
    fields = frontmatter(file.read_text(encoding="utf-8"))
    if fields is None:
        return [f"{where}: no frontmatter between two --- lines"]
    errors = []
    if fields.get("name") != folder.name:
        errors.append(f"{where}: name is {fields.get('name')!r}, the folder is {folder.name!r}")
    if not fields.get("description"):
        errors.append(f"{where}: description is missing or empty")
    return errors + check_links(file, root) + check_inline_paths(folder, root) + check_source_block(file, root)


def check_triggers(root: Path, skills: set[str]) -> list[str]:
    """Return the errors of evals/triggers.json."""
    file = root / "evals" / "triggers.json"
    where = file.relative_to(root)
    if not file.is_file():
        return [f"{where}: missing"]
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [f"{where}: not valid JSON ({error})"]
    cases = data.get("cases") if isinstance(data, dict) else None
    if not isinstance(cases, list) or not cases:
        return [f"{where}: needs a non-empty `cases` list"]
    errors = []
    seen: set[str] = set()
    for position, case in enumerate(cases):
        label = f"{where}: case {position}"
        if not isinstance(case, dict):
            errors.append(f"{label}: not an object")
            continue
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id:
            errors.append(f"{label}: needs an `id`")
        elif case_id in seen:
            errors.append(f"{label}: id {case_id!r} appears twice")
        else:
            seen.add(case_id)
            label = f"{where}: case {case_id}"
        prompt = case.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            errors.append(f"{label}: needs a `prompt`")
        if "expect" not in case:
            errors.append(f"{label}: needs `expect` (a skill name, or null for a prompt that loads no skill)")
        expect = case.get("expect")
        accept = case.get("accept", [])
        if expect is not None and expect not in skills:
            errors.append(f"{label}: expect {expect!r} is not a skill in skills/")
        if not isinstance(accept, list):
            errors.append(f"{label}: `accept` must be a list")
            continue
        errors.extend(f"{label}: accept {name!r} is not a skill in skills/" for name in accept if name not in skills)
        if expect is None and accept:
            errors.append(f"{label}: `accept` means nothing when expect is null")
    return errors


def lint(root: Path) -> tuple[int, list[str]]:
    """Return how many skills were checked and every error."""
    folders = (
        sorted(path for path in (root / "skills").iterdir() if path.is_dir()) if (root / "skills").is_dir() else []
    )
    errors = [] if folders else ["skills: no skill folders"]
    for folder in folders:
        errors.extend(check_skill(folder, root))
    errors.extend(check_links(root / "README.md", root) if (root / "README.md").is_file() else ["README.md: missing"])
    errors.extend(check_triggers(root, {folder.name for folder in folders}))
    return len(folders), errors


def main() -> int:
    """Lint the repo named on the command line (default: this one) and print the report."""
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    count, errors = lint(root)
    for error in errors:
        print(f"error  {error}")
    print(f"{count} skills, {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
