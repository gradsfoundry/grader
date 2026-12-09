"""Tests for the grader's step logic, without Docker or GitHub.

The full journey, with Docker and real pull requests, is tested in
gradsfoundry/handbook-studio (tests/guide-run).
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GRADE = Path(__file__).resolve().parent.parent / "grader" / "grade.py"


class Repo:
    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name)

    def write(self, name, text):
        f = self.path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def grade(self, branch):
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_STEP_SUMMARY", "GITHUB_TOKEN", "GITHUB_REPOSITORY")}
        r = subprocess.run([sys.executable, str(GRADE), "--repo", str(self.path), "--branch", branch],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr


README = "# Grocery shop\n\nAn online grocery shop.\n\n## Built by\n\nA grad, with Grads Foundry\n"


def products(n):
    items = [{"id": i, "sku": f"P-{i}", "name": f"Product {i}", "price": 100} for i in range(1, n)]
    items.append({"id": n, "sku": "WTR-1L", "name": "Sparkling water 1 L", "price": 110})
    return json.dumps(items, indent=2)


class Grader(unittest.TestCase):
    def repo(self):
        r = Repo()
        self.addCleanup(r.dir.cleanup)
        return r

    def test_unknown_branch_is_not_ready(self):
        code, out = self.repo().grade("my-experiment")
        self.assertEqual(code, 1, out)
        self.assertIn("is not a step in the engineering handbook", out)

    def test_a_step_that_is_not_complete_blocks(self):
        r = self.repo()
        code, out = r.grade("add-gitignore")
        self.assertEqual(code, 1, out)
        self.assertIn("Step 2 of", out)
        self.assertIn("❌ Not ready to merge yet", out)
        self.assertIn("❌ `.gitignore` keeps `.env` out of Git: not there yet", out)

    def test_earlier_steps_must_still_work(self):
        r = self.repo()
        r.write(".gitignore", ".env\n")
        code, out = r.grade("add-gitignore")      # step 1's sparkling water is missing
        self.assertEqual(code, 1, out)
        self.assertIn("✅ `.gitignore` keeps `.env` out of Git", out)
        self.assertIn("Step `add-sparkling-water`", out)

    def test_catalogue_with_a_json_mistake(self):
        r = self.repo()
        r.write("data/products.json", products(13).replace("},", "}", 1))
        out = r.grade("add-sparkling-water")[1]
        self.assertIn("JSONDecodeError: Expecting ',' delimiter", out)

    def test_protection_is_checked_on_github(self):
        r = self.repo()
        r.write("data/products.json", products(13))
        out = r.grade("add-sparkling-water")[1]
        self.assertIn("✅ `data/products.json` is valid JSON", out)
        self.assertIn("`main` is protected", out)

    def test_your_name_must_replace_the_placeholder(self):
        r = self.repo()
        r.write("data/products.json", products(13))
        r.write(".gitignore", ".env\n")
        r.write("README.md", README.replace("A grad", "Your Name"))
        out = r.grade("add-yourself")[1]
        self.assertIn("❌ `README.md` has your name under Built by: it still says `Your Name`", out)
        r.write("README.md", README)
        out = r.grade("add-yourself")[1]
        self.assertIn("✅ `README.md` has your name under Built by", out)


if __name__ == "__main__":
    unittest.main()
