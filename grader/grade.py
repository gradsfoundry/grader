"""Grade a grad's pull request, by step.

The branch name says which step of the engineering handbook the pull request is.
The grader runs that step's checks, and every earlier step's checks. The run
passes (and the pull request can be merged) only when all of them pass.

On GitHub (in the Grade workflow):  grade.py --out report.md        (branch from GITHUB_HEAD_REF)
On a laptop:                        grade.py --repo PATH --branch add-health-check

The grad's system is started once, before any HTTP check:
  - with `docker compose up` when the repo has compose.yaml (week 4 onwards);
  - otherwise with uvicorn, from services/orders (weeks 2 and 3).
When the system includes Keycloak, test users' tokens are fetched for checks
that say `user:`.
"""
import argparse
import json
import os
import signal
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

STEPS = Path(__file__).resolve().parent.parent / "steps.yml"
PROJECT = "grade"
KEYCLOAK = "http://localhost:8080/realms/shop"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def get(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.status


# ---------------------------------------------------------------- the grad's running system
class System:
    def __init__(self, repo, env):
        self.repo, self.env = repo, {**os.environ, **{k: str(v) for k, v in env.items()}}
        self.mode, self.problem, self.server, self.tokens, self.keycloak = None, None, None, {}, False

    def start(self):
        """Start once. Afterwards, self.mode is "compose", "serve" or None (nothing to start)."""
        if self.mode is not None or self.problem:
            return
        if (self.repo / "compose.yaml").is_file():
            self.mode = "compose"
            r = subprocess.run(["docker", "compose", "-p", PROJECT, "up", "-d", "--build", "--wait",
                                "--wait-timeout", "180"], cwd=self.repo, capture_output=True, text=True, env=self.env)
            if r.returncode:
                last = "\n".join((r.stdout + r.stderr).strip().splitlines()[-6:])
                self.problem = f"`docker compose up` failed:\n```\n{last}\n```"
                return
            services = subprocess.run(["docker", "compose", "-p", PROJECT, "config", "--services"], cwd=self.repo,
                                      capture_output=True, text=True, env=self.env).stdout.split()
            self.keycloak = "keycloak" in services
            self.wait_for("http://localhost:8000/health", 90)
            if self.keycloak:
                self.wait_for(KEYCLOAK + "/.well-known/openid-configuration", 180)
        elif (self.repo / "services/orders/pyproject.toml").is_file():
            self.mode = "serve"
            self.server = subprocess.Popen(["uv", "run", "uvicorn", "main:app", "--port", "8000"],
                                           cwd=self.repo / "services/orders", env=self.env, start_new_session=True,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if not self.wait_for("http://localhost:8000/health", 120):
                self.problem = "the orders service didn't start with `uv run uvicorn main:app --port 8000`"
        else:
            self.mode = "none"
            self.problem = "there's no service to start yet"

    def wait_for(self, url, seconds):
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                get(url)
                return True
            except urllib.error.HTTPError:
                return True
            except OSError:
                time.sleep(2)
        return False

    def token(self, user):
        """A test user's access token, from Keycloak; None when there's no Keycloak yet."""
        if not self.keycloak:
            return None
        if user not in self.tokens:
            form = urllib.parse.urlencode({"grant_type": "password", "client_id": "shop-app",
                                           "username": user, "password": f"{user}-password"}).encode()
            try:
                with urllib.request.urlopen(KEYCLOAK + "/protocol/openid-connect/token", form, timeout=10) as r:
                    self.tokens[user] = json.load(r)["access_token"]
            except (OSError, ValueError, KeyError):
                self.tokens[user] = None
        return self.tokens[user]

    def stop(self):
        if self.server:
            try:
                if os.name == "nt":  # Windows: stop uv and the uvicorn it started
                    subprocess.run(["taskkill", "/PID", str(self.server.pid), "/T", "/F"], capture_output=True)
                else:
                    os.killpg(self.server.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):  # it already stopped on its own
                pass
            self.server.wait(timeout=20)
        if self.mode == "compose":
            subprocess.run(["docker", "compose", "-p", PROJECT, "down", "-v"], cwd=self.repo,
                           capture_output=True, env=self.env)


# ---------------------------------------------------------------- grading
def grade_step(repo, step, system):
    results = []
    for c in step["checks"]:
        if "get" in c or "post" in c:
            system.start()
            if system.problem:
                method = "GET" if "get" in c else "POST"
                path = urllib.parse.urlparse(c.get("get") or c.get("post")).path
                results.append((False, c.get("name", f"`{method} {path}`"), system.problem))
                continue
        results.append(checks.run(repo, c, system))
    return results


def report(steps, index, graded):
    step = steps[index]
    this = graded[-1]
    earlier = graded[:-1]
    ready = all(ok for _, results in graded for ok, _, _ in results)
    lines = [f"## Step {index + 1} of {len(steps)}: {step['title']}", f"Week {step['week']} · branch `{step['branch']}`", ""]
    lines.append("### ✅ Ready to merge" if ready else "### ❌ Not ready to merge yet")
    lines += ["", "**This step**"]
    lines += [f"- ✅ {label}" if ok else f"- ❌ {label}: {detail}" for ok, label, detail in this[1]] or ["- (nothing of its own: everything before it must still work)"]
    broken = [(s, r) for s, r in earlier if not all(ok for ok, _, _ in r)]
    if earlier:
        lines += ["", "**Earlier steps**"]
        if not broken:
            lines.append(f"- ✅ All {len(earlier)} earlier steps still work")
        for s, r in broken:
            lines.append(f"- Step `{s['branch']}` ({s['title']}):")
            lines += [f"  - ❌ {label}: {detail}" for ok, label, detail in r if not ok]
    if not ready:
        lines += ["", "Fix what is marked ❌ on this branch, then commit and push again: this check runs again by itself."]
    return "\n".join(lines), ready


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default=".")
    p.add_argument("--branch", default=os.environ.get("GITHUB_HEAD_REF", ""))
    p.add_argument("--out", help="also write the report to this file")
    a = p.parse_args()
    repo = Path(a.repo).resolve()

    plan = yaml.safe_load(STEPS.read_text())
    steps = plan["steps"]
    names = [s["branch"] for s in steps]
    if a.branch not in names:
        text = (f"## `{a.branch}` is not a step in the engineering handbook\n\n"
                "Each change in the handbook says which branch to create, for example `add-health-check`. "
                "Make your change on that branch, and open the pull request from it.")
        ready = False
    else:
        index = names.index(a.branch)
        system = System(repo, plan.get("env", {}))
        graded = []
        try:
            for step in steps[: index + 1]:
                graded.append((step, grade_step(repo, step, system)))
        finally:
            system.stop()
        text, ready = report(steps, index, graded)

    print(text)
    for path in filter(None, [a.out, os.environ.get("GITHUB_STEP_SUMMARY")]):
        Path(path).write_text(text + "\n")
    sys.exit(0 if ready else 1)


if __name__ == "__main__":
    main()
