"""Grade a grad's pull request: the safety rules, then their progress, week by week.

On GitHub (in the Grade workflow):  grade.py --out report.md
On a laptop:                        grade.py --repo PATH --base main --body "what I changed"

Only the safety rules can fail the run (and so block the merge). Progress is
reported, never blocking: unfinished work is simply "not done yet".
"""
import argparse
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import checks  # noqa: E402

WEEKS = Path(__file__).resolve().parent.parent / "weeks"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


# ---------------------------------------------------------------- the grad's running system
class System:
    """Starts the grad's system with docker compose, once, when a week needs it."""

    def __init__(self, repo):
        self.repo, self.started, self.problem = repo, None, None

    def start(self, compose, wait_for, env):
        if self.started == compose:
            return self.problem
        self.started = compose
        if not (self.repo / compose).is_file():
            self.problem = f"`{compose}` isn't there yet, so nothing was started"
            return self.problem
        r = subprocess.run(["docker", "compose", "-f", compose, "-p", "grade", "up", "-d", "--build", "--wait",
                            "--wait-timeout", "120"], cwd=self.repo, capture_output=True, text=True,
                           env={**os.environ, **{k: str(v) for k, v in env.items()}})
        if r.returncode:
            last = "\n".join((r.stdout + r.stderr).strip().splitlines()[-6:])
            self.problem = f"`docker compose up` failed:\n```\n{last}\n```"
            return self.problem
        for _ in range(60):  # until the first service answers
            try:
                urllib.request.urlopen(wait_for, timeout=2)
                break
            except urllib.error.HTTPError:
                break
            except OSError:
                time.sleep(2)
        return None

    def stop(self):
        if self.started:
            subprocess.run(["docker", "compose", "-f", self.started, "-p", "grade", "down", "-v"],
                           cwd=self.repo, capture_output=True)


# ---------------------------------------------------------------- one week
def grade_week(repo, week, system):
    results = []
    for c in week["checks"]:
        if ("get" in c or "post" in c) and "start" in week:
            problem = system.start(week["start"], c.get("get") or c.get("post"), week.get("env", {}))
            if problem:
                method = "GET" if "get" in c else "POST"
                path = urllib.parse.urlparse(c.get("get") or c.get("post")).path
                results.append((False, c.get("name", f"`{method} {path}`"), problem, "skipped"))
                continue
        results.append((*checks.run(repo, c), ""))
    return results


# ---------------------------------------------------------------- the report
def fold(results):
    """One line per check. API checks skipped because the system didn't start share one line."""
    out, i = [], 0
    while i < len(results):
        ok, label, detail, skipped = results[i]
        if ok:
            out.append(f"✅ {label}")
        elif not skipped:
            out.append(f"⬜ {label}: {detail}")
        else:
            group = [label]
            while i + 1 < len(results) and results[i + 1][3]:
                i += 1
                group.append(results[i][1])
            out.append(f"⬜ {', '.join(dict.fromkeys(group))}: {detail}")
        i += 1
    return out


def report(safe, weeks):
    lines = ["## Your pull request", ""]
    blocked = [s for s in safe if not s[0]]
    if blocked:
        lines.append("### ❌ Fix before merging")
        lines += [f"- **{label}**: {fix}" for ok, label, fix in blocked]
    else:
        lines.append("### ✅ Safe to merge")
    lines += ["", "### 📈 Your progress", ""]

    current = next((i for i, (_, r) in enumerate(weeks) if not all(r_[0] for r_ in r)), None)
    for i, (week, results) in enumerate(weeks):
        done, total = sum(r[0] for r in results), len(results)
        name = f"Week {week['week']}: {week['title']}"
        if done == total:
            lines.append(f"- ✅ **{name}**: done ({done}/{total})")
        elif done == 0 and i != current:
            lines.append(f"- ⬜ {name}: not started")
        else:
            lines.append(f"- 🟡 **{name}**: {done} of {total}")
            lines += [f"  - {line}" for line in fold(results)]
    if current is None:
        lines += ["", "🎓 **Every week is done.** Once this is merged, your repo is complete."]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default=".")
    p.add_argument("--base", default=os.environ.get("BASE_SHA"))
    p.add_argument("--body", default=os.environ.get("PR_BODY", ""))
    p.add_argument("--out", help="also write the report to this file")
    a = p.parse_args()
    repo = Path(a.repo).resolve()

    changed = [f for f in git(repo, "diff", "--name-only", "--diff-filter=d", f"{a.base}...HEAD").splitlines() if f]
    safe = checks.safety(changed, a.body or "")

    weeks, system = [], System(repo)
    try:
        for f in sorted(WEEKS.glob("week-*.yml")):
            week = yaml.safe_load(f.read_text())
            weeks.append((week, grade_week(repo, week, system)))
    finally:
        system.stop()

    text = report(safe, weeks)
    print(text)
    for path in filter(None, [a.out, os.environ.get("GITHUB_STEP_SUMMARY")]):
        Path(path).write_text(text + "\n")
    sys.exit(0 if all(ok for ok, _, _ in safe) else 1)


if __name__ == "__main__":
    main()
