"""Tests of the parts of evals/quality/ab.py that need no `claude`: judge replies, the --out guard, the summary and compare.

Usage: python3 -I evals/test_quality_ab.py
"""

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True


def load_ab():
    """Import quality/ab.py by path (python3 -I leaves this folder off sys.path)."""
    spec = importlib.util.spec_from_file_location("ab", HERE / "quality" / "ab.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["ab"] = module
    spec.loader.exec_module(module)
    return module


ab = load_ab()
DRAWS = 300  # enough for an interval in a test, and fast


def write_results(root, skill, verdicts, *, questions_sha="q1", chars=(100, 100)):
    """A results folder as `run` leaves it. verdicts: {(question, trial): (t_score, c_score, t_met, c_met)}."""
    skill_dir = root / skill
    skill_dir.mkdir(parents=True)
    arms = {
        "control": "none",
        "k": 1,
        "questions_sha256": questions_sha,
        "judge_prompt_sha256": ab.sha(ab.JUDGE_PROMPT),
    }
    (skill_dir / "arms.json").write_text(json.dumps(arms))
    for (qid, trial), (t_score, c_score, t_met, c_met) in verdicts.items():
        qdir = skill_dir / qid
        qdir.mkdir(exist_ok=True)
        record = {
            "winner": "t" if t_score > c_score else "c" if c_score > t_score else "tie",
            "reason": "r",
            "n_items": 4,
            "judge_models": ["opus"],
            "t_score": t_score,
            "c_score": c_score,
            "t_met": t_met,
            "c_met": c_met,
        }
        (qdir / f"judge{trial}.json").write_text(json.dumps(record))
        for arm, n in zip(("t", "c"), chars):
            (qdir / f"{arm}{trial}.json").write_text(
                json.dumps({"chars": n, "skill_calls": ["x"] if arm == "t" else []})
            )
    return root


class JudgeReplyTest(unittest.TestCase):
    def test_met_items_are_whole_numbers_in_range_once_each(self):
        self.assertEqual(ab.parse_met([3, "1", 1, 0, 9, 2.5, True, "x", " 2 "], 4), [1, 2, 3])
        self.assertEqual(ab.parse_met([], 4), [])

    def test_met_items_missing_or_not_a_list_is_none(self):
        self.assertIsNone(ab.parse_met(None, 4))
        self.assertIsNone(ab.parse_met("1, 2", 4))

    def test_the_reply_is_keyed_by_arm_whichever_was_shown_first(self):
        verdict = {"a_met": [1, 2], "b_met": [4], "score_a": 7, "score_b": 3, "winner": "A", "reason": "x"}
        shown_t = ab.judge_record(verdict, "t", 4)
        self.assertEqual(
            (shown_t["t_score"], shown_t["t_met"], shown_t["c_met"], shown_t["winner"]), (7, [1, 2], [4], "t")
        )
        shown_c = ab.judge_record(verdict, "c", 4)
        self.assertEqual(
            (shown_c["t_score"], shown_c["t_met"], shown_c["c_met"], shown_c["winner"]), (3, [4], [1, 2], "c")
        )
        self.assertEqual(ab.judge_record({**verdict, "winner": "both"}, "t", 4)["winner"], "tie")

    def test_a_reply_without_item_lists_is_a_bad_reply_to_ask_again(self):
        old_style = {"a_items": [1, 0], "b_items": [0, 0], "score_a": 5, "score_b": 5, "winner": "tie"}
        with self.assertRaises(ValueError):
            ab.judge_record(old_style, "t", 2)

    def test_the_judge_prompt_asks_for_the_item_lists(self):
        prompt = ab.JUDGE_PROMPT.format(question="q", rubric="1. r", wrong="w", a="a", b="b")
        self.assertIn('"a_met"', prompt)
        self.assertIn('"b_met"', prompt)


class OutGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.repo = self.root / "repo"
        (self.repo / "evals").mkdir(parents=True)
        (self.root / "results").mkdir()

    def test_a_folder_outside_the_repo_passes(self):
        self.assertEqual(ab.check_out(self.root / "results" / "base", self.repo), self.root / "results" / "base")

    def test_the_repo_and_anything_in_it_is_refused(self):
        for inside in (self.repo, self.repo / "evals" / "results", self.repo / "new" / "deeper"):
            with self.assertRaises(SystemExit, msg=str(inside)):
                ab.check_out(inside, self.repo)

    def test_dot_dot_and_links_back_into_the_repo_are_refused(self):
        with self.assertRaises(SystemExit):
            ab.check_out(self.root / "results" / ".." / "repo" / "x", self.repo)
        (self.root / "results" / "link").symlink_to(self.repo)
        with self.assertRaises(SystemExit):
            ab.check_out(self.root / "results" / "link" / "x", self.repo)

    def test_run_and_summary_refuse_before_doing_anything(self):
        inside = HERE.parent / "results-that-must-not-exist"
        for argv in (["run", "--skill", "agent-trust", "--out", str(inside)], ["summary", "--out", str(inside)]):
            done = subprocess.run(  # noqa: S603
                [sys.executable, "-I", str(HERE / "quality" / "ab.py"), *argv],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("inside the repo", done.stderr)
        self.assertFalse(inside.exists())


class RecordedPathsTest(unittest.TestCase):
    def test_a_skill_folder_in_the_repo_is_recorded_relative_to_it(self):
        label = ab.arm_label(ab.REPO / "skills" / "agent-trust")
        self.assertTrue(label.startswith("skills/agent-trust @ "), label)
        self.assertNotIn(str(ab.REPO), label)

    def test_a_skill_folder_outside_the_repo_is_recorded_as_a_hash_of_its_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            label = ab.arm_label(Path(tmp))
        self.assertRegex(label, r"^path-sha256:[0-9a-f]{16} @ ")
        self.assertNotIn("/", label.split(" @ ")[0])
        self.assertEqual(label.split(" @ ")[0], f"path-sha256:{ab.sha(str(Path(tmp).resolve()))}")

    def test_reads_are_relative_to_the_plugin_folder_and_never_a_home_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin = Path(tmp) / "t"
            reads = [
                str(plugin / "skills" / "agent-trust" / "SKILL.md"),
                str(Path(tmp) / "elsewhere" / "notes.md"),
                None,
            ]
            events = [
                json.dumps(
                    {
                        "type": "assistant",
                        "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": r}}]},
                    }
                )
                for r in reads
            ]
            meta = ab.parse_stream("\n".join(events), plugin)
        self.assertEqual(meta["reads"], ["skills/agent-trust/SKILL.md", "(outside the plugin) notes.md", None])
        self.assertNotIn(tmp, json.dumps(meta))

    def test_a_control_run_has_no_plugin_so_every_read_keeps_only_its_name(self):
        self.assertEqual(ab.read_label("/home/someone/x/notes.md", None), "(outside the plugin) notes.md")


class TranscriptScrubTest(unittest.TestCase):
    def test_a_transcript_is_written_without_the_home_plugin_and_scratch_prefixes(self):
        home = Path.home()
        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp).resolve() / "desk-run"
            desk, plugin = scratch / "notes", scratch / "skill" / "t"
            out = Path(tmp).resolve() / "results"
            raw = "\n".join(
                [
                    json.dumps(
                        {"type": "system", "cwd": str(desk), "plugins": [str(plugin)], "memory": f"{home}/.claude/m"}
                    ),
                    json.dumps(
                        {"type": "result", "result": f"read {plugin}/skills/x/SKILL.md and {ab.REPO}/README.md"}
                    ),
                    f"-{str(scratch.resolve()).strip('/').replace('/', '-')}-notes",
                ]
            )
            done = subprocess.CompletedProcess([], 0, stdout=raw, stderr="")
            job = ("demo", {"id": "q1", "question": "?"}, "t", 1, plugin, desk, out)
            real = ab.run_claude
            ab.run_claude = lambda cmd, cwd: done
            try:
                ab.run_answer(job)
            finally:
                ab.run_claude = real
            written = (out / "demo" / "q1" / "t1.jsonl").read_text()
        for private in (str(home), tmp, str(Path(tmp).resolve())):
            self.assertNotIn(private, written)
        self.assertIn("<scratch>/notes", written)
        self.assertIn("<plugin>/skills/x/SKILL.md", written)
        self.assertIn("<repo>/README.md", written)
        self.assertIn("~/.claude/m", written)

    def test_the_longest_prefix_wins_and_short_roots_are_left_alone(self):
        roots = [(Path("/a/b"), "<ab>"), (Path("/a/b/c"), "<abc>"), (Path("/"), "<root>")]
        self.assertEqual(ab.scrub_paths("/a/b/c/x /a/b/y /z", roots), "<abc>/x <ab>/y /z")


class SummaryTest(unittest.TestCase):
    def summary(self, verdicts, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            out = write_results(Path(tmp), "demo", verdicts, **kwargs)
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                ab.summarize(out)
            return json.loads((out / "summary.json").read_text())["demo"], printed.getvalue()

    def test_items_hit_and_hit_rate_sit_next_to_the_scores(self):
        row, text = self.summary({("q1", 1): (8, 4, [1, 2, 3], [1]), ("q2", 1): (6, 4, [1, 2], [1, 2, 3, 4])})
        self.assertEqual((row["items_t"], row["items_c"], row["items_delta"]), (2.5, 2.5, 0.0))
        self.assertEqual((row["hit_rate_t"], row["hit_rate_c"]), (0.625, 0.625))
        self.assertEqual((row["mean_t"], row["mean_c"], row["delta"]), (7.0, 4.0, 3.0))
        self.assertIn("items hit t", text)

    def test_a_score_gain_without_an_items_gain_is_flagged(self):
        row, text = self.summary({("q1", 1): (8, 5, [1, 2], [1, 2]), ("q2", 1): (7, 6, [1], [1])}, chars=(900, 300))
        self.assertTrue(row["length_only"])
        self.assertEqual((row["t_chars"], row["c_chars"]), (900, 300))
        self.assertIn("LENGTH-ONLY", text)

    def test_a_score_gain_with_an_items_gain_is_not_flagged(self):
        row, _ = self.summary({("q1", 1): (8, 5, [1, 2, 3], [1, 2]), ("q2", 1): (7, 6, [1, 2], [1])})
        self.assertFalse(row["length_only"])

    def test_verdicts_without_item_lists_still_summarize(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = write_results(Path(tmp), "demo", {("q1", 1): (8, 5, [1], [1])})
            judge = out / "demo" / "q1" / "judge1.json"
            record = json.loads(judge.read_text())
            del record["t_met"], record["c_met"]
            judge.write_text(json.dumps(record))
            with contextlib.redirect_stdout(io.StringIO()):
                ab.summarize(out)
            row = json.loads((out / "summary.json").read_text())["demo"]
        self.assertIsNone(row["items_t"])
        self.assertFalse(row["length_only"])


class CompareTest(unittest.TestCase):
    def test_the_interval_holds_a_real_shift_and_excludes_zero(self):
        base = {f"q{i}": [1.0, 1.5] for i in range(8)}
        cand = {f"q{i}": [3.0, 3.5] for i in range(8)}
        b_mean, c_mean, lo, hi = ab.bootstrap_change(base, cand, DRAWS)
        self.assertEqual((b_mean, c_mean), (1.25, 3.25))
        self.assertTrue(lo <= 2.0 <= hi and lo > 0, (lo, hi))

    def test_no_shift_has_an_interval_around_zero(self):
        side = {f"q{i}": [float(i % 3), float(i % 2)] for i in range(8)}
        _, _, lo, hi = ab.bootstrap_change(side, side, DRAWS)
        self.assertTrue(lo < 0 < hi, (lo, hi))

    def test_the_same_inputs_give_the_same_interval(self):
        base, cand = {"a": [1.0, 2.0], "b": [0.0, 4.0]}, {"a": [2.0, 3.0], "b": [1.0, 5.0]}
        self.assertEqual(ab.bootstrap_change(base, cand, DRAWS), ab.bootstrap_change(base, cand, DRAWS))

    def test_only_questions_in_both_count(self):
        b_mean, c_mean, _, _ = ab.bootstrap_change({"a": [1.0], "x": [9.0]}, {"a": [3.0], "y": [0.0]}, DRAWS)
        self.assertEqual((b_mean, c_mean), (1.0, 3.0))

    def test_length_only_needs_a_score_gain_and_no_items_gain(self):
        self.assertTrue(ab.length_only(0.5, 0.0))
        self.assertTrue(ab.length_only(0.5, -1.0))
        self.assertFalse(ab.length_only(0.5, 0.2))
        self.assertFalse(ab.length_only(-0.5, -1.0))
        self.assertFalse(ab.length_only(0.5, None))

    def test_folders_judged_on_other_questions_or_another_judge_do_not_compare(self):
        same = {"questions_sha256": "a", "judge_prompt_sha256": "j", "control": "none", "k": 2}
        self.assertEqual(ab.arms_problems(same, dict(same)), ([], []))
        self.assertEqual(ab.arms_problems(same, {**same, "questions_sha256": "b"}), (["questions_sha256"], []))
        self.assertEqual(ab.arms_problems(same, {**same, "judge_prompt_sha256": "k"}), (["judge_prompt_sha256"], []))
        self.assertEqual(ab.arms_problems(same, {**same, "control": "x", "k": 3}), ([], ["control", "k"]))

    def compare(self, base_verdicts, cand_verdicts, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            base = write_results(Path(tmp) / "base", "demo", base_verdicts)
            cand = write_results(Path(tmp) / "cand", "demo", cand_verdicts, **kwargs)
            return "\n".join(ab.compare(base, cand, DRAWS))

    def test_compare_prints_both_metrics_with_their_intervals(self):
        base = {(f"q{i}", t): (5, 5, [1], [1]) for i in range(6) for t in (1, 2)}
        cand = {(f"q{i}", t): (7, 5, [1, 2, 3], [1]) for i in range(6) for t in (1, 2)}
        text = self.compare(base, cand)
        self.assertIn("| demo | 6 | score (t-c) | +0.00 | +2.00 | +2.00 | [+2.00, +2.00] | yes |", text)
        self.assertIn("| demo | 6 | items hit (t-c) | +0.00 | +2.00 | +2.00 | [+2.00, +2.00] | yes |", text)
        self.assertNotIn("LENGTH-ONLY", text)

    def test_compare_flags_a_score_gain_with_no_items_gain(self):
        base = {(f"q{i}", 1): (5, 5, [1], [1]) for i in range(6)}
        cand = {(f"q{i}", 1): (8, 5, [1], [1]) for i in range(6)}
        self.assertIn("LENGTH-ONLY", self.compare(base, cand))

    def test_compare_refuses_folders_with_other_questions(self):
        verdicts = {("q1", 1): (5, 5, [1], [1])}
        with self.assertRaises(SystemExit):
            self.compare(verdicts, verdicts, questions_sha="other")


if __name__ == "__main__":
    unittest.main()
