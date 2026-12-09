"""The kinds of check a step can use.

A step in steps.yml lists checks. The first key of each check says its kind:

    - file: README.md                       # the file is there
      contains: "## Built by"               #   (optional) with this text in it
      lacks: "Your Name"                    #   (optional) without this text
      count: 3                              #   (optional) at least this many times
    - run: cd services/orders && uv run pytest   # a command, run in a copy of the repo
      exit: 0                               #   (optional, default 0) its exit code
      prints: passed                        #   (optional) text it must print
    - get: http://localhost:8000/health     # an HTTP request to the grad's running system
      user: alice                            #   (optional) send a token for this test user
      status: 200
      json: {status: ok}                    #   (optional) fields the JSON answer must have
      contains: version                     #   (optional) text the answer must contain
      lacks: '"customer":"alice"'            #   (optional) text the answer must not contain
      wait: 30                              #   (optional) keep trying for up to N seconds
    - post: http://localhost:8000/orders    # the same, as a POST with a JSON body
      body: {product_id: 1, quantity: 2}
    - workflow: ci.yml                      # the grad's own workflow passed on main
    - protected: main                       # the branch is protected (pull requests only)

Any check can have a `name`, to replace its label. Each check gives back
(passed, label, detail): `detail` says what was found when it didn't pass.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

# ---------------------------------------------------------------- checks
def check_file(repo, c, _system):
    path = repo / c["file"]
    want, count = c.get("contains"), c.get("count", 1)
    label = f"`{c['file']}`" + (f" has `{want}` in it" if want else " is there")
    if want and count > 1:
        label = f"`{c['file']}` has `{want}` at least {count} times"
    if not path.is_file():
        return False, label, "not there yet"
    if want:
        found = path.read_text(errors="replace").count(want)
        if found < count:
            return False, label, "not yet" if found == 0 else f"found {found}"
    if c.get("lacks") and c["lacks"] in path.read_text(errors="replace"):
        return False, label, f"it still says `{c['lacks']}`"
    return True, label, ""


def check_run(repo, c, _system):
    cmd, want = c["run"], c.get("exit", 0)
    label = f"`{cmd}` works"
    with tempfile.TemporaryDirectory() as d:  # a copy, so the command can't change the repo
        shutil.copytree(repo, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", ".grader", ".venv"))
        try:
            r = subprocess.run(cmd, shell=True, cwd=d, capture_output=True, text=True, timeout=300)
            got, out = r.returncode, (r.stdout + r.stderr).strip()
        except subprocess.TimeoutExpired:
            return False, label, "it was still running after 5 minutes"
    if got != want or c.get("prints", "") not in out:
        lines = (r.stdout.strip() or out).splitlines()
        last = lines[-1] if lines else "(nothing)"
        if "No such file or directory" in out or "can't cd" in out:
            return False, label, "not there yet"
        return False, label, f"it finished with exit code {got}. Last line: `{last[:200]}`"
    return True, label, ""


def check_http(_repo, c, system):
    method = "GET" if "get" in c else "POST"
    url = c.get("get") or c.get("post")
    want = c.get("status", 200)
    who = f" as {c['user']}" if "user" in c else ""
    label = f"`{method} {urllib.parse.urlparse(url).path}`{who} answers {want}"
    if "json" in c:
        label += " with " + ", ".join(f"{k}: {v}" for k, v in c["json"].items())
    if system.problem:
        return False, label, system.problem
    deadline = time.time() + c.get("wait", 0)
    while True:
        ok, detail = _http_once(c, method, url, want, system)
        if ok or time.time() >= deadline:
            return ok, label, detail
        time.sleep(2)


def _http_once(c, method, url, want, system):
    data = json.dumps(c["body"]).encode() if "body" in c else None
    headers = {"Content-Type": "application/json"}
    if "user" in c:
        token = system.token(c["user"])
        if token:
            headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            status, text = r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode(errors="replace")
    except OSError:
        return False, "nothing answered at that address"
    if status != want:
        if status in (404, 405) and want not in (404, 405) and ("Not Found" in text or "Method Not Allowed" in text):
            return False, "not built yet"
        return False, f"it answered {status}: `{text[:150]}`"
    if "json" in c:
        try:
            got = json.loads(text)
        except ValueError:
            return False, f"the answer isn't JSON: `{text[:150]}`"
        wrong = {k: (got.get(k) if isinstance(got, dict) else None) for k, v in c["json"].items()
                 if not isinstance(got, dict) or got.get(k) != v}
        if wrong:
            return False, "it answered " + ", ".join(f"{k}: {v}" for k, v in wrong.items())
    if "contains" in c and c["contains"] not in text:
        return False, f"the answer doesn't contain `{c['contains']}`"
    if "lacks" in c and c["lacks"] in text:
        return False, f"the answer contains `{c['lacks']}`, and must not"
    return True, ""


def check_workflow(_repo, c, _system):
    label = f"Your `{c['workflow']}` workflow passed on `main`"
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        return False, label, "can only be checked on GitHub"
    url = (f"https://api.github.com/repos/{repo}/actions/workflows/{c['workflow']}/runs"
           "?branch=main&event=push&status=completed&per_page=1")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            runs = json.load(r).get("workflow_runs", [])
    except urllib.error.HTTPError as e:
        return False, label, "not there yet" if e.code == 404 else f"GitHub said {e.code}"
    if not runs:
        return False, label, "it hasn't run on `main` yet: it runs when you merge"
    if runs[0]["conclusion"] != "success":
        return False, label, f"its last run on `main` was `{runs[0]['conclusion']}`: {runs[0]['html_url']}"
    return True, label, ""


def check_protected(_repo, c, _system):
    label = f"`{c['protected']}` is protected: changes go in through pull requests"
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        return False, label, "can only be checked on GitHub"
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/branches/{c['protected']}",
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            protected = json.load(r).get("protected")
    except urllib.error.HTTPError as e:
        return False, label, f"GitHub said {e.code}"
    return (True, label, "") if protected else (False, label, "not yet: run the protection command from week 1, Part 1")


KINDS = {"protected": check_protected, "file": check_file, "run": check_run, "get": check_http, "post": check_http, "workflow": check_workflow}


def run(repo, c, system):
    for key, fn in KINDS.items():
        if key in c:
            ok, label, detail = fn(repo, c, system)
            return ok, c.get("name", label), detail
    raise ValueError(f"unknown check: {c}")
