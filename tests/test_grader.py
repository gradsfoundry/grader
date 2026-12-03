"""Tests for the grader itself: a pull request in a throwaway repo, graded.

    python3 -m unittest discover tests
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GRADE = Path(__file__).resolve().parent.parent / "grader" / "grade.py"

GREET = """#!/usr/bin/env bash
# Greets whoever you name: bash scripts/greet.sh NAME

name="$1"

if [ -z "$name" ]; then
  echo "Usage: bash scripts/greet.sh NAME"
  exit 1
fi

echo "Hello, $name!"
"""


class PullRequest:
    """A repo with a main branch, and a branch with the grad's commits on it."""

    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name)
        self.git("init", "-q", "-b", "main")
        self.write("README.md", "# My repo\n")
        self.commit("Welcome")
        self.git("checkout", "-q", "-b", "my-change")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e", *args], cwd=self.path, check=True)

    def write(self, name, text):
        f = self.path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(text.encode() if isinstance(text, str) else text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def grade(self, body="Added my notes, with what I learned about Git."):
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
        r = subprocess.run([sys.executable, str(GRADE), "--repo", str(self.path), "--base", "main", "--body", body],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout


class TestGrader(unittest.TestCase):
    def new_pr(self):
        pr = PullRequest()
        self.addCleanup(pr.dir.cleanup)
        return pr

    def test_good_notes_pass(self):
        pr = self.new_pr()
        pr.write("notes.md", "# My notes for week 1\n- Git saves snapshots of my work.\n")
        pr.commit("Start my week 1 notes")
        code, out = pr.grade()
        self.assertEqual(code, 0, out)
        self.assertIn("✅ `notes.md` has a heading", out)

    def test_empty_description_fails(self):
        pr = self.new_pr()
        pr.write("notes.md", "# Notes\n- one\n")
        pr.commit("Start my notes")
        code, out = pr.grade(body="")
        self.assertEqual(code, 1)
        self.assertIn("❌ **The pull request says what you changed**", out)

    def test_vague_message_is_only_a_tip(self):
        pr = self.new_pr()
        pr.write("notes.md", "# Notes\n- one\n")
        pr.commit("update")
        code, out = pr.grade()
        self.assertEqual(code, 0, out)
        self.assertIn('💡 **Tip:** Commit messages say what each change does', out)

    def test_secret_file_fails(self):
        pr = self.new_pr()
        pr.write(".env", "API_KEY=abc\n")
        pr.commit("Add settings")
        code, out = pr.grade()
        self.assertEqual(code, 1)
        self.assertIn("❌ **No secret files committed**", out)

    def test_good_script_passes(self):
        pr = self.new_pr()
        pr.write("scripts/greet.sh", GREET)
        pr.commit("Add greet script")
        code, out = pr.grade()
        self.assertEqual(code, 0, out)
        self.assertIn("✅ `bash scripts/greet.sh` works", out)

    def test_script_without_usage_fails(self):
        pr = self.new_pr()
        pr.write("scripts/greet.sh", '#!/usr/bin/env bash\necho "Hello, $1!"\n')
        pr.commit("Add greet script")
        code, out = pr.grade()
        self.assertEqual(code, 1)
        self.assertIn("❌ **`bash scripts/greet.sh` works**", out)

    def test_windows_line_endings_fail(self):
        pr = self.new_pr()
        pr.write("scripts/hello.sh", b'#!/usr/bin/env bash\r\necho "Hello"\r\n')
        pr.commit("Add hello script")
        code, out = pr.grade()
        self.assertEqual(code, 1)
        self.assertIn("❌ **`scripts/hello.sh` has Linux line endings (LF)**", out)


if __name__ == "__main__":
    unittest.main()
