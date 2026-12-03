"""Check a grad's pull request.

On GitHub (in the Grade workflow):  python3 .grader/grader/grade.py
On a laptop, to try it:             python3 grader/grade.py --repo PATH --base BRANCH [--body "description"]

Run from inside the grad's repo, with the pull request's commit checked out.
Prints one line per check, writes the same as a summary on GitHub, and exits 1
if any check failed (which blocks the merge).
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import checks  # noqa: E402


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default=".")
    p.add_argument("--base", default=os.environ.get("BASE_SHA"))
    p.add_argument("--body", default=os.environ.get("PR_BODY", ""))
    a = p.parse_args()
    repo = Path(a.repo).resolve()

    changed = [f for f in git("diff", "--name-only", "--diff-filter=d", f"{a.base}...HEAD", cwd=repo).splitlines() if f]
    messages = [m for m in git("log", "--no-merges", "--format=%s", f"{a.base}..HEAD", cwd=repo).splitlines() if m]

    results = checks.run_all(repo, changed, messages, a.body or "")

    failed = [r for r in results if not r.ok and not r.tip]
    lines = []
    for r in results:
        if r.ok:
            lines.append(f"- ✅ {r.what}")
        elif r.tip:
            lines.append(f"- 💡 **Tip:** {r.what}. {r.why}")
        else:
            lines.append(f"- ❌ **{r.what}**: {r.why}")
    verdict = ("**All checks passed.** You can merge this pull request. 🚀" if not failed else
               f"**{len(failed)} to fix.** Fix the ❌ above, commit and push to the same branch: "
               "the checks run again by themselves.")
    report = "\n".join(["## Your pull request", "", *lines, "", verdict])

    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(report + "\n")
    for r in failed:  # shown on the pull request's Checks tab (one line each)
        print(f"::error title={r.what.replace('`', '')}::{r.why.splitlines()[0]}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
