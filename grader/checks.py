"""What the grader checks.

Every pull request gets the general checks. Then each file it adds or changes
gets that file's checks, if it has any. To grade something new, add a
function and list it in FILE_CHECKS.

A check gives back Result(ok, what, why): `what` is one short line, `why`
(shown only when it fails) says what's wrong and how to fix it. A failed
tip is advice and doesn't block the merge.
"""
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path


@dataclass
class Result:
    ok: bool
    what: str
    why: str = ""
    tip: bool = False


# ---------------------------------------------------------------- every pull request
VAGUE = {"update", "updates", "updated", "change", "changes", "changed", "stuff", "fix", "fixes",
         "wip", "test", "testing", "commit", "done", "work", "edit", "edits", "misc"}
SECRET_FILE = re.compile(r"(^|/)(\.env|.*\.pem|.*\.key|token-.*\.txt|id_rsa.*|id_ed25519.*)$")


def general(changed, messages, body):
    out = [Result(len(body.strip()) >= 15, "The pull request says what you changed",
                  "The description is empty or very short. Edit it (**···** → **Edit**, top right of the "
                  "pull request), and say in a sentence or two what you changed and why.")]
    vague = [m for m in messages if not good_message(m)]
    out.append(Result(not vague, "Commit messages say what each change does",
                      "These don't: " + ", ".join(f'"{m}"' for m in vague)
                      + '. A good message is a few words, like "Add about me". Use good ones from now on.',
                      tip=True))
    secrets = [f for f in changed if SECRET_FILE.search(f)]
    out.append(Result(not secrets, "No secret files committed",
                      "These look like secrets, which never belong in Git: " + ", ".join(secrets)
                      + ". Remove them with `git rm FILE`, commit and push."))
    return out


def good_message(m):
    words = re.findall(r"[a-z']+", m.lower())
    return len(words) >= 2 and not all(w in VAGUE for w in words)


# ---------------------------------------------------------------- per file
def notes(repo, path):
    lines = (repo / path).read_text(errors="replace").splitlines()
    return [Result(any(l.startswith("# ") for l in lines), f"`{path}` has a heading",
                   "Start it with a heading line, like `# My notes for week 1`."),
            Result(any(l.startswith("- ") for l in lines), f"`{path}` has at least one note",
                   "Add a note on its own line, starting with `- `.")]


def about_me(repo, path):
    lines = [l for l in (repo / path).read_text(errors="replace").splitlines() if l.strip()]
    return [Result(len(lines) >= 2, f"`{path}` says something about you",
                   "Write a few lines: where you studied, what you'd like to build.")]


def shell_script(repo, path):
    data = (repo / path).read_bytes()
    out = [Result(b"\r" not in data, f"`{path}` has Linux line endings (LF)",
                  "It has Windows line endings (CRLF), so bash fails with `$'\\r': command not found`. "
                  "In VS Code, click **CRLF** in the bottom-right corner, choose **LF**, save, commit and push."),
           Result(data.startswith((b"#!/usr/bin/env bash", b"#!/bin/bash")), f"`{path}` starts with `#!/usr/bin/env bash`",
                  'The first line should be `#!/usr/bin/env bash`: it says "run me with bash".')]
    if shutil.which("shellcheck") and b"\r" not in data:  # with CRLF, ShellCheck only repeats that
        r = subprocess.run(["shellcheck", "-f", "gcc", path], cwd=repo, capture_output=True, text=True)
        out.append(Result(r.returncode == 0, f"`{path}` passes ShellCheck",
                          "ShellCheck found problems:\n```\n" + r.stdout.strip()[:800] + "\n```"))
    return out


# What a script should do when run: (arguments, exit code, text it prints)
SCRIPT_RUNS = {
    "scripts/hello.sh": [([], 0, "")],
    "scripts/greet.sh": [(["Grader"], 0, "Hello, Grader!"), ([], 1, "Usage")],
    "scripts/new-project.sh": [(["grader-test"], 0, "Created grader-test"), ([], 1, "Usage")],
}


def run_script(repo, path):
    out = []
    for args, code, expect in SCRIPT_RUNS.get(path, []):
        cmd = " ".join(["bash", path, *args])
        with tempfile.TemporaryDirectory() as d:  # a copy, so the script can't change the repo
            shutil.copytree(repo, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", ".grader"))
            try:
                r = subprocess.run(["bash", path, *args], cwd=d, capture_output=True, text=True, timeout=10)
                got, printed = r.returncode, (r.stdout + r.stderr).strip()
            except subprocess.TimeoutExpired:
                got, printed = "timeout (10 s)", ""
        out.append(Result(got == code and expect in printed, f"`{cmd}` works",
                          f"It should print `{expect or 'something'}` and finish with exit code {code}. "
                          f"It printed `{printed[:200] or '(nothing)'}` and finished with {got}."))
    return out


FILE_CHECKS = [
    ("notes.md", [notes]),
    ("about-me.md", [about_me]),
    ("*.sh", [shell_script, run_script]),
]


def run_all(repo, changed, messages, body):
    results = general(changed, messages, body)
    for path in changed:
        if path.startswith(".grader/"):
            continue
        for pattern, fns in FILE_CHECKS:
            if fnmatch(path, pattern) or fnmatch(Path(path).name, pattern):
                for fn in fns:
                    results += fn(Path(repo), path)
    return results
