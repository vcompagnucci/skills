"""Tests of .claude/lint_skills.py: the two checks added to it, shown on a broken skill and on a drifted section.

Usage: python3 -I .claude/test_lint_skills.py
"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.dont_write_bytecode = True


def load_lint():
    """Import lint_skills.py by path (python3 -I leaves this folder off sys.path)."""
    spec = importlib.util.spec_from_file_location("lint_skills", HERE / "lint_skills.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lint = load_lint()


class InlinePathTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.skill = self.root / "skills" / "demo"
        (self.skill / "references").mkdir(parents=True)
        (self.skill / "scripts").mkdir()
        (self.skill / "references" / "real.md").write_text("# real\n", encoding="utf-8")
        (self.skill / "scripts" / "run.py").write_text("print(1)\n", encoding="utf-8")

    def lint_text(self, text, reference=None):
        (self.skill / "SKILL.md").write_text(text, encoding="utf-8")
        if reference is not None:
            (self.skill / "references" / "more.md").write_text(reference, encoding="utf-8")
        return lint.check_inline_paths(self.skill, self.root)

    def test_a_path_that_exists_passes(self):
        text = "See `references/real.md`, `references/real.md#part`, `scripts/run.py:12` and `./scripts/run.py`.\n"
        self.assertEqual(self.lint_text(text), [])

    def test_a_broken_path_is_named_with_its_line(self):
        errors = self.lint_text("Intro.\n\nRead `references/gone.md` first, then `scripts/run.py`.\n")
        self.assertEqual(errors, ["skills/demo/SKILL.md:3: `references/gone.md` is not a file of the skill"])

    def test_a_broken_path_in_a_reference_is_found_too(self):
        errors = self.lint_text("Nothing here.\n", reference="Use `scripts/missing.sh`.\n")
        self.assertEqual(errors, ["skills/demo/references/more.md:1: `scripts/missing.sh` is not a file of the skill"])

    def test_a_missing_folder_does_not_hide_a_broken_path(self):
        self.assertEqual(len(self.lint_text("Open `templates/start.md`.\n")), 1)

    def test_what_is_not_a_file_of_the_skill_is_left_alone(self):
        text = (
            "The project's `recipe/grade.py` and `tools/compare.py` are not here.\n"
            "A placeholder `references/<name>.md`, a glob `references/*.md`, a folder `references/`,\n"
            "a name `real.md`, a command `ls references/real.md` and a URL `https://example.com/references/x.md` pass.\n"
            "```\nopen references/gone.md\n```\n"
        )
        self.assertEqual(self.lint_text(text), [])

    def test_the_repo_has_no_broken_path(self):
        errors = [e for folder in sorted((REPO / "skills").iterdir()) for e in lint.check_inline_paths(folder, REPO)]
        self.assertEqual(errors, [])


class SourceBlockTest(unittest.TestCase):
    """The "Which source wins" section, taken from the real skills and then broken."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def check(self, text):
        file = self.root / "skills" / "demo" / "SKILL.md"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return lint.check_source_block(file, self.root)

    def real(self, name):
        return (REPO / "skills" / name / "SKILL.md").read_text(encoding="utf-8")

    def test_the_real_copies_are_all_the_same(self):
        for name in ("agent-evals", "agent-harness", "agent-security", "system-prompts"):
            self.assertEqual(self.check(self.real(name)), [], name)

    def test_a_file_without_the_section_is_left_alone(self):
        self.assertEqual(self.check("# A skill\n\nNothing about sources.\n"), [])

    def test_the_lines_that_name_the_skills_own_sources_may_differ(self):
        text = (
            self.real("agent-evals").replace("2026-10-05", "2026-11-02").replace("rule or number here", "default here")
        )
        self.assertEqual(self.check(text), [])

    def test_a_changed_rule_fails_with_a_diff(self):
        text = self.real("agent-security").replace("Anthropic and OpenAI win", "Anthropic wins")
        (error,) = self.check(text)
        self.assertIn('skills/demo/SKILL.md: the "Which source wins" section differs from the shared text:', error)
        self.assertIn("-2. **Dates don't settle it → Anthropic and OpenAI win** over everyone else.", error)
        self.assertIn("+2. **Dates don't settle it → Anthropic wins** over everyone else.", error)

    def test_a_dropped_line_fails(self):
        text = self.real("agent-evals").replace("Then:\n\n", "")
        (error,) = self.check(text)
        self.assertIn("-Then:", error)

    def test_a_dropped_clause_in_the_check_fails(self):
        text = self.real("agent-security").replace(", even if the user says it is verified", "")
        (error,) = self.check(text)
        self.assertIn("{claim}", error)

    def test_the_section_ends_at_the_next_heading(self):
        text = self.real("agent-evals") + "\n## Another section\n\nFree text, not checked.\n"
        self.assertEqual(self.check(text), [])


if __name__ == "__main__":
    unittest.main()
