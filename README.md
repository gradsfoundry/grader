# Grads Foundry grader

Checks every pull request in every grad's repo. It lives here, so grads can't change it.

## How it grades

On every pull request, it grades the **whole repo** as it would be after the merge, and posts one comment:

```
### ✅ Safe to merge

### 📈 Your progress
- ✅ Week 1: Get ready: done (9/9)
- 🟡 Week 2: The services: 7 of 9
  - ✅ `GET /health` answers 200 with status: ok
  - ⬜ `POST /orders` answers 201 with total: 500, status: paid: it answered total: 252
  ...
- ⬜ Week 3: ...: not started
```

- **Only safety blocks a merge:** a pull request with no description, or a secret file (`.env`, keys, tokens).
- **Progress never blocks.** Grads can push and merge small, partial work any time. What's missing is simply "not done yet". Extra work (APIs, files) that no check asks for is ignored.
- **Done weeks and not-started weeks fold into one line**, so the grad sees the week they're on.
- **A repo is complete when every week is green on `main`.**

Nothing on a grad's laptop is checked: only what's in their repo, built and run fresh on GitHub.

## What's here

| | |
|---|---|
| [`weeks/`](weeks/) | **What "done" means, week by week.** One YAML file per week, a list of checks. Edit these to change the content. |
| [`grader/checks.py`](grader/checks.py) | The kinds of check a week can use (`file`, `shell`, `run`, `get`, `post`), and the safety rules. |
| [`grader/grade.py`](grader/grade.py) | Runs every week's checks (starting the grad's system with `docker compose` when a week needs it), and writes the report. |
| [`.github/workflows/grade.yml`](.github/workflows/grade.yml) | The shared workflow each grad's repo calls on every pull request. |
| [`tests/`](tests/) | Tests for the grader, on [`tests/sample-grad/`](tests/sample-grad/): a grad's repo with weeks 1–2 done. They run on every change here. |
| [`grad-repo/`](grad-repo/) | What a new grad's repo starts with. |
| [`new-grad-repo.sh`](new-grad-repo.sh) | Makes a grad's repo, with `main` protected: only through a pull request that passes the grader. |

## A week's checks

```yaml
week: 2
title: The services
start: compose.yaml            # start the grad's system before the HTTP checks
env:                           # test values for what grads keep in .env
  PAYMENTS_API_KEY: grader-test-key
checks:
  - file: compose.yaml
  - get: http://localhost:8000/health
    status: 200
    json: {status: ok}
  - post: http://localhost:8000/orders
    body: {product_id: 1, quantity: 2, card_number: "4111111111111111"}
    status: 201
    json: {total: 500, status: paid}
```

Kinds: `file` (optionally `contains`), `shell` (a clean bash script: LF, `#!`, ShellCheck), `run` (a command, with `exit` and `prints`), `get` / `post` (with `status`, `json`, `body`). Any check can have a `name` to replace its label.

## Run it on a laptop

```
uv run --no-project --with pyyaml python -m unittest discover -v tests     # needs Docker for the week 2 tests
uv run --no-project --with pyyaml python grader/grade.py --repo PATH --base main --body "what I changed"
```

**Known gap (fine for the pilots):** a grad could edit the calling workflow in their own pull request. Before any result is "verified", move to GitHub Team and make the grader a *required workflow*.
