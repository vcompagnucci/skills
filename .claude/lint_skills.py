#!/usr/bin/env python3
"""Lints the skills in skills/ and the trigger cases in evals/triggers.json; .claude/check.sh runs it on a full check.

    python3 -I .claude/lint_skills.py [ROOT]

ROOT (default: the repo root) is the folder that holds skills/, README.md and evals/. Every error is one line,
`error  PATH: MESSAGE`, and the exit code is 1 when there is any.

- Each skills/NAME/SKILL.md has frontmatter with a `name` equal to its folder NAME and a non-empty `description`.
- Each relative link in a SKILL.md and in README.md points at a file or folder that exists. Links with a scheme
  (https:, mailto:), links that start with `#`, fenced code and inline code are skipped.
- evals/triggers.json parses, every case has a unique `id` and a `prompt`, and `expect` and `accept` name only skills
  that exist in skills/ (`expect` may also be null: a prompt that should load no skill).

Python 3.10+, standard library only.
"""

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
    return errors + check_links(file, root)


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
