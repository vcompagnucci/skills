"""Offline test of hig_page.py: it renders one recorded HIG page and never touches the network.

Usage: python3 -I skills/apple-hig/scripts/tests/test_hig_page.py

fixtures/labels.json is the response of
https://developer.apple.com/tutorials/data/design/human-interface-guidelines/labels.json, saved as Apple served it on
2026-12-11. fixtures/labels.md is what the script printed for it, read through and kept as the expected output. To record
another page, save its JSON next to this file, run the script on it with urlopen replaced (see PageTest.fetch), and read
the markdown before you keep it. `urllib.request.urlopen` is replaced in every test, so a request that gets out fails the
test instead of reaching Apple.
"""

import contextlib
import importlib.util
import io
import runpy
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "hig_page.py"
FIXTURES = HERE / "fixtures"
API = "https://developer.apple.com/tutorials/data/design/human-interface-guidelines/{}.json"


def load_script():
    """Import hig_page.py by path: it is a script, not a package."""
    spec = importlib.util.spec_from_file_location("hig_page", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PageTest(unittest.TestCase):
    def setUp(self):
        self.hig = load_script()
        self.requested = []
        self.labels = (FIXTURES / "labels.json").read_bytes()

    def fetch(self, request, **_kwargs):
        """Stands in for urlopen: records the URL and serves the recorded page, or fails for any other."""
        self.requested.append(request.full_url)
        if request.full_url != API.format("labels"):
            raise urllib.error.URLError("no recording for " + request.full_url)
        return io.BytesIO(self.labels)

    def render(self, slug):
        with mock.patch.object(self.hig.urllib.request, "urlopen", self.fetch):
            return self.hig.render(slug)

    def test_page_matches_the_expected_markdown(self):
        expected = (FIXTURES / "labels.md").read_text(encoding="utf-8").rstrip("\n")
        self.assertEqual(self.render("labels"), expected)
        self.assertEqual(self.requested, [API.format("labels")])

    def test_page_has_what_the_skill_relies_on(self):
        md = self.render("labels")
        self.assertTrue(
            md.startswith("# Labels\n\nhttps://developer.apple.com/design/human-interface-guidelines/labels\n")
        )
        self.assertIn("\n## Best practices\n", md)
        self.assertIn("\n> **Developer note:** ", md)  # an aside
        self.assertIn("| System color | Example usage |", md)  # a table, with its header rule below
        self.assertIn("\n|---|---|---|---|\n", md)
        self.assertIn("[Label](https://developer.apple.com/documentation/swiftui/label)", md)  # a reference
        self.assertNotIn("\n\n\n", md)

    def test_slug_is_cleaned_before_the_request(self):
        for given in (
            "labels",
            "Labels",
            "/labels/",
            "https://developer.apple.com/design/human-interface-guidelines/labels#Best-practices",
        ):
            self.requested.clear()
            self.render(given)
            self.assertEqual(self.requested, [API.format("labels")], given)

    def test_bad_slug_never_reaches_the_network(self):
        for given in ("two words", "a.b", "../etc/passwd?x=1", ""):
            with self.assertRaises(ValueError, msg=given):
                self.render(given)
        self.assertEqual(self.requested, [])

    def test_section_returns_one_section_or_lists_them(self):
        md = self.render("labels")
        best = self.hig.section(md, "best practices")
        self.assertTrue(best.startswith("## Best practices"))
        self.assertNotIn("## Platform considerations", best)
        missing = self.hig.section(md, "Nope")
        self.assertEqual(
            missing,
            "No section named 'Nope'. Sections: Best practices, Platform considerations, Resources, Change log",
        )


class CommandLineTest(unittest.TestCase):
    """The script as `python3 hig_page.py ...` runs it, with urlopen replaced."""

    def run_script(self, argv, urlopen):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["hig_page.py", *argv]),
            mock.patch("urllib.request.urlopen", urlopen),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_path(str(SCRIPT), run_name="__main__")
        return raised.exception.code, out.getvalue(), err.getvalue()

    def serve_labels(self, _request, **_kwargs):
        return io.BytesIO((FIXTURES / "labels.json").read_bytes())

    def test_prints_the_page(self):
        code, out, err = self.run_script(["labels"], self.serve_labels)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.rstrip("\n"), (FIXTURES / "labels.md").read_text(encoding="utf-8").rstrip("\n"))

    def test_section_flag_prints_only_that_section(self):
        code, out, _ = self.run_script(["labels", "--section", "Resources"], self.serve_labels)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("## Resources"))
        self.assertNotIn("## Best practices", out)

    def test_a_page_that_fails_exits_1_and_says_where_to_look(self):
        def offline(_request, **_kwargs):
            raise urllib.error.URLError("offline")

        code, out, err = self.run_script(["labels"], offline)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Could not fetch 'labels'", err)
        self.assertIn("https://developer.apple.com/design/human-interface-guidelines/labels", err)

    def test_no_slug_prints_the_usage(self):
        code, _, _ = self.run_script([], self.serve_labels)
        self.assertIn("Usage: python3 hig_page.py", str(code))


class BlockTest(unittest.TestCase):
    """Block types the recorded page does not use, on small hand-made input."""

    def setUp(self):
        self.page = load_script().Page(
            {"references": {"doc://x": {"title": "Menus", "url": "/design/human-interface-guidelines/menus"}}}
        )

    def test_inline_styles_and_references(self):
        inline = [
            {"type": "text", "text": "Use "},
            {"type": "strong", "inlineContent": [{"type": "text", "text": "one"}]},
            {"type": "text", "text": " "},
            {"type": "codeVoice", "code": "Menu"},
            {"type": "text", "text": " and "},
            {"type": "reference", "identifier": "doc://x"},
            {"type": "text", "text": ", "},
            {"type": "link", "title": "docs", "destination": "https://example.com/a"},
        ]
        self.assertEqual(
            self.page.inline(inline),
            "Use **one** `Menu` and [Menus](https://developer.apple.com/design/human-interface-guidelines/menus), "
            "[docs](https://example.com/a)",
        )

    def test_ordered_list_and_tabs(self):
        para = lambda text: {"type": "paragraph", "inlineContent": [{"type": "text", "text": text}]}  # noqa: E731
        blocks = [
            {"type": "orderedList", "items": [{"content": [para("first")]}, {"content": [para("second")]}]},
            {"type": "tabNavigator", "tabs": [{"title": "iOS", "content": [para("a")]}]},
        ]
        self.assertEqual(self.page.blocks(blocks), "1. first\n\n2. second\n\n**iOS**\n\na")

    def test_table_with_a_merged_cell_repeats_the_cell_above(self):
        cell = lambda text: [{"type": "paragraph", "inlineContent": [{"type": "text", "text": text}]}]  # noqa: E731
        table = {
            "type": "table",
            "rows": [[cell("Size"), cell("Value")], [cell("Large"), cell("44 pt")], [cell("x"), cell("48 pt")]],
            "extendedData": {"2_0": {"rowspan": 0}},
        }
        self.assertEqual(
            self.page.blocks([table]),
            "| Size | Value |\n|---|---|\n| Large | 44 pt |\n| Large | 48 pt |",
        )


if __name__ == "__main__":
    unittest.main()
