"""Tests for the grader: a grad's pull request, in a throwaway repo, graded.

    uv run --with pyyaml python -m unittest discover -v tests

tests/sample-grad/ is a grad's repo with weeks 1 and 2 done. Each test starts
from part of it, changes something, and checks what the grader reports.
The week 2 test starts the services with Docker, so it needs Docker running.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
GRADE = HERE.parent / "grader" / "grade.py"
SAMPLE = HERE / "sample-grad"
WEEK1 = ["notes.md", "about-me.md", "scripts"]


class PullRequest:
    """A repo with main, and a branch with the grad's work on it."""

    def __init__(self, files=()):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name)
        self.git("init", "-q", "-b", "main")
        (self.path / "README.md").write_text("# My repo\n")
        self.commit("Welcome")
        self.git("checkout", "-q", "-b", "my-work")
        for f in files:
            src = SAMPLE / f
            if src.is_dir():
                shutil.copytree(src, self.path / f)
            else:
                (self.path / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, self.path / f)
        if files:
            self.commit("My work")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e", *args], cwd=self.path, check=True)

    def write(self, name, data):
        f = self.path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data.encode() if isinstance(data, str) else data)

    def commit(self, message="More work"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def grade(self, body="My week 1 work: notes, about me, and my scripts."):
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_STEP_SUMMARY"}
        r = subprocess.run([sys.executable, str(GRADE), "--repo", str(self.path), "--base", "main", "--body", body],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr


class Grader(unittest.TestCase):
    def pr(self, files=()):
        pr = PullRequest(files)
        self.addCleanup(pr.dir.cleanup)
        return pr

    # ---- safety: the only things that block
    def test_no_description_blocks(self):
        code, out = self.pr(["notes.md"]).grade(body="")
        self.assertEqual(code, 1, out)
        self.assertIn("### ❌ Fix before merging", out)
        self.assertIn("**The pull request says what you changed**", out)

    def test_secret_file_blocks(self):
        pr = self.pr(["notes.md"])
        pr.write(".env", "PAYMENTS_API_KEY=abc\n")
        pr.commit()
        code, out = pr.grade()
        self.assertEqual(code, 1, out)
        self.assertIn("**No secret files**", out)

    # ---- progress: never blocks
    def test_partial_work_merges_and_shows_progress(self):
        code, out = self.pr(["notes.md"]).grade()
        self.assertEqual(code, 0, out)
        self.assertIn("### ✅ Safe to merge", out)
        self.assertIn("🟡 **Week 1: Get ready**: 1 of 9", out)
        self.assertIn("⬜ `scripts/greet.sh` is a clean bash script: not there yet", out)
        self.assertIn("⬜ Week 2: The services: not started", out)   # collapsed

    def test_week_1_done_then_week_2_is_shown(self):
        code, out = self.pr(WEEK1).grade()
        self.assertEqual(code, 0, out)
        self.assertIn("✅ **Week 1: Get ready**: done (9/9)", out)
        self.assertIn("🟡 **Week 2: The services**: 0 of 9", out)    # the current week, expanded
        self.assertIn("is there: not there yet", out)
        self.assertIn("⬜ `GET /health`, `GET /products`, `POST /orders`, `GET /orders/1`: `compose.yaml` isn't there yet", out)

    def test_wrong_script_is_explained(self):
        pr = self.pr(WEEK1)
        pr.write("scripts/greet.sh", '#!/usr/bin/env bash\necho "Hello, $1!"\n')
        pr.commit()
        code, out = pr.grade()
        self.assertEqual(code, 0, out)
        self.assertIn("⬜ `bash scripts/greet.sh` works: it should print `Usage` and finish with exit code 1", out)

    def test_windows_line_endings_are_explained(self):
        pr = self.pr(WEEK1)
        pr.write("scripts/hello.sh", b'#!/usr/bin/env bash\r\necho "Hello"\r\n')
        pr.commit()
        out = pr.grade()[1]
        self.assertIn("⬜ `scripts/hello.sh` is a clean bash script: it has Windows line endings (CRLF)", out)

    # ---- week 2: the grad's own system, started and tested from outside
    @unittest.skipUnless(shutil.which("docker"), "needs Docker")
    def test_week_2_services_run_and_answer(self):
        pr = self.pr(WEEK1 + ["services", "data", "compose.yaml"])
        code, out = pr.grade()
        self.assertEqual(code, 0, out)
        self.assertIn("✅ **Week 2: The services**: done (9/9)", out)
        self.assertIn("🎓 **Every week is done.**", out)

    @unittest.skipUnless(shutil.which("docker"), "needs Docker")
    def test_week_2_wrong_total_is_explained(self):
        pr = self.pr(WEEK1 + ["services", "data", "compose.yaml"])
        main = pr.path / "services/orders/main.py"
        main.write_text(main.read_text().replace('product["price"] * request.quantity', 'product["price"] + request.quantity'))
        pr.commit()
        out = pr.grade()[1]
        self.assertIn("🟡 **Week 2: The services**: 7 of 9", out)
        self.assertIn("⬜ `POST /orders` answers 201 with total: 500, status: paid: it answered total: 252", out)


if __name__ == "__main__":
    unittest.main()
