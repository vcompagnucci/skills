"""Tests of the parts of evals/run_triggers.py that need no `claude`: reading the event stream and judging a run.

Usage: python3 -I evals/test_run_triggers.py
"""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True


def load_runner():
    """Import run_triggers.py by path (python3 -I leaves this folder off sys.path)."""
    spec = importlib.util.spec_from_file_location("run_triggers", HERE / "run_triggers.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["run_triggers"] = module
    spec.loader.exec_module(module)
    return module


triggers = load_runner()
SKILLS = {"agent-evals", "agent-trust", "apple-hig"}


def tool_use(name, **tool_input):
    block = {"type": "tool_use", "name": name, "input": tool_input}
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}, block]}})


RESULT = json.dumps({"type": "result", "subtype": "success", "total_cost_usd": 0.05})


class StreamTest(unittest.TestCase):
    def play(self, case, lines):
        runner = triggers.Runner(SKILLS, "sonnet", 60, quiet=True)
        run = triggers.Run(case, 0)
        for line in lines:
            if runner.read_event(run, line):
                break
        run.passed = runner.verdict(run)
        return run

    def test_the_expected_skill_passes_and_ends_the_run(self):
        run = self.play({"id": "a", "expect": "apple-hig"}, [tool_use("Skill", skill="apple-hig"), tool_use("Read")])
        self.assertEqual((run.passed, run.ended, run.repo_skills, run.actions), (True, "skill", ["apple-hig"], 1))

    def test_a_plugin_prefix_is_the_same_skill(self):
        run = self.play({"id": "a", "expect": "apple-hig"}, [tool_use("Skill", skill="vcompagnucci:apple-hig")])
        self.assertTrue(run.passed)

    def test_an_accepted_skill_passes_and_another_one_of_the_repo_fails(self):
        case = {"id": "a", "expect": "agent-evals", "accept": ["agent-trust"]}
        self.assertTrue(self.play(case, [tool_use("Skill", skill="agent-trust")]).passed)
        self.assertFalse(self.play(case, [tool_use("Skill", skill="apple-hig")]).passed)

    def test_a_skill_from_outside_the_repo_is_listed_and_the_run_goes_on(self):
        lines = [tool_use("Skill", skill="good-css"), tool_use("Skill", skill="apple-hig"), RESULT]
        run = self.play({"id": "a", "expect": "apple-hig"}, lines)
        self.assertEqual((run.passed, run.other_skills, run.repo_skills), (True, ["good-css"], ["apple-hig"]))

    def test_no_skill_fails_an_expected_case_and_passes_a_null_one(self):
        self.assertFalse(self.play({"id": "a", "expect": "apple-hig"}, [tool_use("Read"), RESULT]).passed)
        run = self.play({"id": "n", "expect": None}, [tool_use("Skill", skill="good-css"), RESULT])
        self.assertEqual((run.passed, run.ended, run.other_skills), (True, "result", ["good-css"]))

    def test_a_null_case_fails_when_a_skill_of_the_repo_loads(self):
        self.assertFalse(self.play({"id": "n", "expect": None}, [tool_use("Skill", skill="agent-evals")]).passed)

    def test_a_run_that_only_acts_is_cut_off_at_the_limit(self):
        run = self.play({"id": "a", "expect": "apple-hig"}, [tool_use("WebFetch")] * (triggers.MAX_ACTIONS + 3))
        self.assertEqual((run.passed, run.ended, run.actions), (False, "actions", triggers.MAX_ACTIONS))

    def test_an_error_result_and_noise_lines(self):
        failed = json.dumps({"type": "result", "is_error": True, "result": "Not logged in"})
        run = self.play({"id": "n", "expect": None}, ["not json", json.dumps({"type": "system"}), failed])
        self.assertEqual((run.passed, run.ended, run.detail), (False, "error", "Not logged in"))

    def test_the_command_has_no_flag_that_skips_permissions(self):
        command = triggers.Runner(SKILLS, "sonnet", 60, quiet=True).command()
        self.assertEqual(command[:4], ["nice", "-n", "19", "claude"])
        self.assertEqual(command[command.index("--permission-mode") + 1], "default")
        self.assertFalse([flag for flag in command if "dangerously" in flag])
        self.assertLessEqual(triggers.MAX_JOBS, 3)


if __name__ == "__main__":
    unittest.main()
