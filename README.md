# Grads Foundry grader

Checks every pull request in a grad's `cloud-native-grocery-shop` repo.

- **One step per pull request.** The engineering handbook gives a branch name for each change (`write-the-readme`, `add-health-check`, ...). The branch name says which step the pull request is.
- **That step, and every earlier step, must work.** The grader runs the step's checks plus all earlier steps' checks (`steps.yml`). The check passes, and the pull request can be merged, only when all of them pass.
- **The result is a comment** on the pull request: what passes, and what still needs fixing.

## Use it

A grad's repo calls it from `.github/workflows/grade.yml` (from `engineering-handbook/starter/`):

```yaml
jobs:
  grade:
    uses: gradsfoundry/grader/.github/workflows/grade.yml@v1
```

`main` is protected with the check `grade / checks` required, so a pull request merges only when the grader passes.

## Files

- `steps.yml`: every step, in order, with its checks.
- `grader/grade.py`: runs a step and the steps before it; starts the grad's system once (uvicorn, or `docker compose`).
- `grader/checks.py`: the kinds of check (`file`, `run`, `get`, `post`, `workflow`, `protected`).
- `tests/`: `python -m unittest tests/test_grader.py`.

The full journey, with real pull requests, is tested by the guide runner in `gradsfoundry/handbook-studio`.

## Feedback

A check that looks wrong? [Open an issue](https://github.com/gradsfoundry/grader/issues), or email [admin.gradsfoundry@gmail.com](mailto:admin.gradsfoundry@gmail.com).
