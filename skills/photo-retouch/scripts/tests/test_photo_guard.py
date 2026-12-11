"""Test of photo_guard.py, the hook that keeps photo projects out of /tmp and JPEG out of .sin-jpg projects.

Usage: python3 -I skills/photo-retouch/scripts/tests/test_photo_guard.py

It feeds the hook the JSON Claude Code sends and reads what it prints. The projects are made in a temporary root under
/var/tmp (not /tmp, which the hook itself watches for), and the hook's state file lives there too.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "photo_guard.py"


class GuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(tempfile.mkdtemp(prefix="photo-guard-", dir="/var/tmp"))
        cls.plain = cls.root / "plain"
        cls.strict = cls.root / "strict"  # a brief that said no JPG
        for project in (cls.plain, cls.strict):
            (project / "proceso").mkdir(parents=True)
        (cls.strict / ".sin-jpg").touch()
        cls.env = {**os.environ, "PHOTO_ROOT": str(cls.root), "PHOTO_GUARD_STATE": str(cls.root / "state.json")}

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.root, ignore_errors=True)

    def hook(self, event, tool, tool_input, cwd="/var/tmp", stdin=None):
        """Run the hook and return its decoded output, or None when it printed nothing."""
        payload = (
            stdin
            if stdin is not None
            else json.dumps({"hook_event_name": event, "tool_name": tool, "tool_input": tool_input, "cwd": cwd})
        )
        done = subprocess.run(
            [sys.executable, "-I", str(SCRIPT)],
            input=payload,
            capture_output=True,
            text=True,
            env=self.env,
            check=False,
        )
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return json.loads(done.stdout) if done.stdout.strip() else None

    def bash(self, command, cwd="/var/tmp"):
        return self.hook("PreToolUse", "Bash", {"command": command}, cwd)

    def denied(self, output):
        self.assertIsNotNone(output, "expected a deny, the hook let it through")
        decision = output["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        return decision["permissionDecisionReason"]

    def test_a_write_to_tmp_from_a_project_is_denied(self):
        reason = self.denied(self.bash(f"cp {self.plain}/proceso/a.png /tmp/a.png"))
        self.assertIn("/tmp/a.png", reason)
        self.denied(self.bash(f"python3 render.py > /private/tmp/out.txt # {self.plain}"))

    def test_the_project_is_found_from_the_working_folder_too(self):
        self.denied(self.bash("cp a.png /tmp/a.png", cwd=str(self.plain)))

    def test_reading_tmp_or_using_the_harness_folder_is_allowed(self):
        self.assertIsNone(self.bash(f"ls /tmp && cat {self.plain}/notes.txt"))
        self.assertIsNone(self.bash(f"cp {self.plain}/a.png /tmp/claude-501/a.png"))

    def test_tmp_without_a_project_is_not_the_guards_business(self):
        self.assertIsNone(self.bash("cp a.png /tmp/a.png"))

    def test_the_text_of_a_heredoc_is_not_a_command(self):
        command = f"cat > {self.plain}/NOTES.md <<'EOF'\nthe old scratch was /tmp/x\nEOF"
        self.assertIsNone(self.bash(command))

    def test_jpeg_is_denied_only_in_a_project_with_sin_jpg(self):
        self.assertIn(
            ".sin-jpg", self.denied(self.bash(f"convert {self.strict}/proceso/a.png {self.strict}/proceso/a.jpg"))
        )
        self.assertIsNone(self.bash(f"convert {self.plain}/proceso/a.png {self.plain}/proceso/a.jpg"))

    def test_reading_about_jpeg_in_a_sin_jpg_project_is_allowed(self):
        self.assertIsNone(self.bash(f"ls {self.strict}/proceso | grep jpg"))
        self.assertIsNone(self.bash(f"find {self.strict} -name '*.jpg'"))

    def test_ref_import_is_allowed_alone_and_denied_when_chained(self):
        plain_call = f"cd {self.strict} && python tools/ref_import.py ref.jpg"
        self.assertIsNone(self.bash(plain_call))
        self.denied(self.bash(f"cd {self.strict} && python tools/ref_import.py ref.jpg; sips -s format jpeg a.png"))
        self.denied(self.bash(f"cd {self.strict} && python tools/ref_import.py $(convert a.png b.jpg)"))

    def test_a_file_tool_is_checked_too(self):
        write = {"file_path": "/tmp/helper.py", "content": f"ROOT = '{self.plain}'"}
        self.assertIn("/tmp/helper.py", self.denied(self.hook("PreToolUse", "Write", write)))
        harmless = {"file_path": "/tmp/helper.py", "content": "print(1)"}
        self.assertIsNone(self.hook("PreToolUse", "Write", harmless))
        jpeg = {"file_path": f"{self.strict}/proceso/a.JPG", "content": ""}
        self.assertIn(".sin-jpg", self.denied(self.hook("PreToolUse", "Edit", jpeg)))

    def test_a_non_image_in_proceso_is_warned_once(self):
        (self.plain / "proceso" / "numbers.txt").write_text("1")
        command = {"command": f"ls {self.plain}/proceso"}
        first = self.hook("PostToolUse", "Bash", command)
        self.assertEqual(first["decision"], "block")
        self.assertIn("not an image in proceso/", first["reason"])
        self.assertIn("numbers.txt", first["reason"])
        self.assertIsNone(self.hook("PostToolUse", "Bash", command))  # one warning per file

    def test_garbage_and_other_tools_pass_through(self):
        self.assertIsNone(self.hook("PreToolUse", "Bash", {}, stdin="not json"))
        self.assertIsNone(self.hook("PreToolUse", "Read", {"file_path": f"/tmp/a.png {self.plain}"}))


if __name__ == "__main__":
    unittest.main()
