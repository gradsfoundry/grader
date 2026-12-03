"""The kinds of check a week can use, and the two safety rules.

A week's YAML lists checks. Each one is a small dict, and its first key says
what kind it is:

    - file: notes.md                       # the file is there
      contains: "# "                       #   (optional) and has this text in it
    - shell: scripts/hello.sh              # a bash script: LF line endings, #!, ShellCheck
    - run: bash scripts/greet.sh Asha      # run a command in a copy of the repo
      exit: 0                              #   its exit code
      prints: Hello, Asha!                 #   (optional) text it should print
    - get: http://localhost:8000/health    # an HTTP request, to the grad's running system
      status: 200
      json: {status: ok}                   #   (optional) fields the JSON answer must have
    - post: http://localhost:8000/orders
      body: {product_id: 1, quantity: 2}
      status: 201

Every check gives back (passed, label, detail). `detail` says, in plain words,
what was found when it didn't pass.
"""
import json
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request


# ---------------------------------------------------------------- safety: these block a merge
SECRET_FILE = re.compile(r"(^|/)(\.env|.*\.pem|.*\.key|token-.*\.txt|id_rsa.*|id_ed25519.*)$")


def safety(changed, body):
    """The only things that block a merge. (passed, label, how to fix)"""
    secrets = [f for f in changed if SECRET_FILE.search(f)]
    return [
        (len(body.strip()) >= 15, "The pull request says what you changed",
         "The description is empty or very short. Edit it (**···** → **Edit**, top right of the pull "
         "request), and say in a sentence or two what you changed and why."),
        (not secrets, "No secret files",
         "These look like secrets, which never belong in Git: " + ", ".join(f"`{s}`" for s in secrets)
         + ". Remove them with `git rm --cached FILE`, add them to `.gitignore`, commit and push."),
    ]


# ---------------------------------------------------------------- progress: one function per kind
def check_file(repo, c):
    path = repo / c["file"]
    label = f"`{c['file']}`" + (f" has `{c['contains']}` in it" if "contains" in c else " is there")
    if not path.is_file():
        return False, label, "not there yet"
    if "contains" in c and c["contains"] not in path.read_text(errors="replace"):
        return False, label, "the file is there, but doesn't have that in it yet"
    return True, label, ""


def check_shell(repo, c):
    path = repo / c["shell"]
    label = f"`{c['shell']}` is a clean bash script"
    if not path.is_file():
        return False, label, "not there yet"
    data = path.read_bytes()
    if b"\r" in data:
        return False, label, ("it has Windows line endings (CRLF), so bash fails with `$'\\r': command not found`. "
                              "In VS Code, click **CRLF** in the bottom-right corner, choose **LF**, and save")
    if not data.startswith((b"#!/usr/bin/env bash", b"#!/bin/bash")):
        return False, label, "the first line should be `#!/usr/bin/env bash`"
    if shutil.which("shellcheck"):
        r = subprocess.run(["shellcheck", "-f", "gcc", c["shell"]], cwd=repo, capture_output=True, text=True)
        if r.returncode:
            return False, label, "ShellCheck says: " + r.stdout.strip().splitlines()[0].split(": ", 2)[-1]
    return True, label, ""


def check_run(repo, c):
    cmd, want = c["run"], c.get("exit", 0)
    label = f"`{cmd}` works"
    with tempfile.TemporaryDirectory() as d:  # a copy, so the command can't change the repo
        shutil.copytree(repo, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", ".grader"))
        try:
            r = subprocess.run(cmd, shell=True, cwd=d, capture_output=True, text=True, timeout=20)
            got, out = r.returncode, (r.stdout + r.stderr).strip()
        except subprocess.TimeoutExpired:
            return False, label, "it was still running after 20 seconds"
    if "No such file" in out and got:
        return False, label, "not there yet"
    if got != want or c.get("prints", "") not in out:
        expect = f"print `{c['prints']}` and " if "prints" in c else ""
        return False, label, f"it should {expect}finish with exit code {want}. It printed `{out[:150] or '(nothing)'}`, exit code {got}"
    return True, label, ""


def check_http(_repo, c):
    method = "GET" if "get" in c else "POST"
    url = c.get("get") or c.get("post")
    want = c.get("status", 200)
    label = f"`{method} {urllib.parse.urlparse(url).path}` answers {want}" + (
        " with " + ", ".join(f"{k}: {v}" for k, v in c["json"].items()) if "json" in c else "")
    data = json.dumps(c["body"]).encode() if "body" in c else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            status, text = r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode(errors="replace")
    except OSError:
        return False, label, "nothing answered: the service isn't running"
    if status != want:
        return False, label, "not built yet (404)" if status == 404 and want != 404 else f"it answered {status}: `{text[:150]}`"
    if "json" in c:
        try:
            got = json.loads(text)
        except ValueError:
            return False, label, f"the answer isn't JSON: `{text[:150]}`"
        wrong = {k: got.get(k) for k, v in c["json"].items() if not isinstance(got, dict) or got.get(k) != v}
        if wrong:
            return False, label, "it answered " + ", ".join(f"{k}: {v}" for k, v in wrong.items())
    return True, label, ""


KINDS = {"file": check_file, "shell": check_shell, "run": check_run, "get": check_http, "post": check_http}


def run(repo, c):
    for key, fn in KINDS.items():
        if key in c:
            ok, label, detail = fn(repo, c)
            return ok, c.get("name", label), detail
    raise ValueError(f"unknown check: {c}")
