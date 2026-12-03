# Grads Foundry grader

Checks every pull request in every grad's repo. It lives here, so grads can't change it.

| | |
|---|---|
| [`.github/workflows/grade.yml`](.github/workflows/grade.yml) | The shared workflow each grad's repo calls on every pull request. |
| [`grader/checks.py`](grader/checks.py) | **What it checks.** General checks for every pull request, then checks per file. Add new checks here. |
| [`grader/grade.py`](grader/grade.py) | Runs the checks, writes the result, and fails the run if anything must be fixed. |
| [`tests/`](tests/) | Tests for the grader itself. They run on every change to this repo. |
| [`grad-repo/`](grad-repo/) | What a new grad's repo starts with: a README, and the 3-line workflow that calls the grader. |
| [`new-grad-repo.sh`](new-grad-repo.sh) | Makes a grad's repo, with `main` protected: only through a pull request that passes the grader. |

## Try it on your laptop

```
python3 -m unittest discover tests                       # the grader's own tests
python3 grader/grade.py --repo PATH --base main --body "what I changed"   # grade a branch in any repo
```

## How it's wired

A grad's repo has `.github/workflows/grade.yml`, which calls this repo's workflow. Their `main` requires the check **grade / checks** to pass before a pull request can be merged, and nobody can push to `main` directly, admins included.

**Known gap (fine for the pilots):** a grad could edit that calling file in their own pull request, to fake a passing check with the same name. Before any result is "verified", move to GitHub Team and make this a *required workflow* (an organisation ruleset), which grads can't touch.
