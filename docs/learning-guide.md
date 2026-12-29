# Read, predict, then test

Personal documentation review, code walkthrough and independent work remain pending.

## First pass

A **blob** stores a file's bytes. A **tree** gives names to blobs and other trees. A **commit** identifies a tree and its parent history. A **branch** is a movable reference to a commit. A fast-forward moves that reference to a descendant so the original history remains reachable.

1. Follow the README proposal example. Predict which IDs will change before running each command.
2. Read `forgeyard/contracts.py` and list the allowed branch names. Explain why a file name never needs to become a filesystem path.
3. Read `forgeyard/gitstore.py` from `seed` through `_tree`, `_propose` and `_promote`. Sketch the two independent proposals in `scripts/demo.py` as arrows to their common parent.
4. Read `forgeyard/__init__.py` to trace the lock and issue transition. Identify what persists after the Python process exits.
5. Read `tests/test_forge.py` and `tests/test_issues.py`, then connect an observed conflict to one precise predicate in the code.

## Prediction and debugging

- Write down which side should appear with a plus sign in a diff from `main` to a proposal. Reverse the two branch arguments and explain the change.
- Make two different proposals from one base. Promote one. Predict the outcome for the other first with the old base, then with the new base. Compare `branches` and `history` after each attempt.
- Try to close an issue twice at version 1. Run `issues` before retrying. Decide whether the desired state has already been reached.
- For an unexpected `ValidationError`, compare the file stem, suffix and directory depth to the path schema. Use `.venv/bin/pytest -q tests/test_boundary.py` in a disposable checkout to see rejected cases.

## Interview questions

Why does comparing old heads alone fail to prove ancestry? How does a crash between writing a commit and publishing a ref differ from a crash after publication? What consistency cost would a separate branch cache introduce? Why would a single local file lock be insufficient for replicas on independent machines?

## Independent extension

**Reserved independent challenge:** Add explicit reviewer approval bound to an exact proposal commit, including stale-review rejection.

Reserved and unimplemented. Only the learner can claim this exercise after implementing and explaining it personally.
