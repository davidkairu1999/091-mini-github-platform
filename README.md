# Forgeyard

Project 091 is a local command-line forge for two fictional field journals. Edit a text file, inspect a real Git patch, and promote a proposal only if the two expected commits are still current. Issues persist in SQLite across commands.

The lab creates **harbor** and **willow** under `.scratch/forgeyard-v1`. No repository URL or existing repository path is accepted. It has no listener, checkout, uploaded code execution or push operation. Run the commands from the same fresh, trusted project directory. Use synthetic text only.

## Install

Use macOS or Linux, Python 3.12 with `venv`, and `/usr/bin/git` with support for bare repositories, SHA-1 object format and transactional `update-ref --stdin`. CI uses Python 3.12.16. Start in a fresh clone of this project.

```sh
/usr/bin/git --version
python3.12 -m venv .venv
mkdir -p .scratch/build-temp .cache/pip evidence
export TMPDIR="$PWD/.scratch/build-temp" PIP_CACHE_DIR="$PWD/.cache/pip"
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv/bin/python -m pip check
.venv/bin/forgeyard --help
```

## Propose a change

The commands below start with an empty lab. Each command prints JSON. Capture the exact current main commit before proposing the edit. The proposal name is `beacon` and its branch is `proposal/beacon`.

```sh
F=.venv/bin/forgeyard
"$F" init
"$F" catalog
"$F" tree harbor
"$F" read harbor --path notes/welcome.md
BASE=$("$F" branches harbor | .venv/bin/python -c 'import json,sys; print(json.load(sys.stdin)["main"])')
"$F" propose harbor --name beacon --expected "$BASE" --title 'Record beacon' \
    --path notes/beacon.txt --text 'Two lights at dusk'
"$F" history harbor --branch proposal/beacon
"$F" diff harbor --other proposal/beacon
TIP=$("$F" branches harbor | .venv/bin/python -c 'import json,sys; print(json.load(sys.stdin)["proposal/beacon"])')
"$F" promote harbor --name beacon --expected "$BASE" --tip "$TIP"
"$F" read harbor --path notes/beacon.txt
"$F" history harbor
```

Repeat the same `promote` command to observe a conflict and exit code 3. Keep the old proposal intact and submit a new name from the new main if another editor won. The lab never overwrites an existing proposal or merges divergent histories.

## Track an issue

```sh
.venv/bin/forgeyard open harbor --title 'Check the pier lights'
.venv/bin/forgeyard status harbor --issue 1 --version 1 --status closed
.venv/bin/forgeyard issues harbor
```

Issue IDs are global to this lab. The first open creates ID 1. If you already have issues, use the returned ID and version. To reopen, pass `--status open` with the latest version.

## Verify and clean up

```sh
.venv/bin/python -I scripts/demo.py
.venv/bin/pytest --cov=forgeyard --cov-branch --cov-report=term-missing
```

The demo deletes its own private test lab and keeps `evidence/runtime.json`. The CLI returns after every command. There is no background server to stop. After checking that the generated lab contains only disposable work, run this in the same project directory to discard its two generated repositories and issues. It leaves your application checkout and environment intact.

```sh
.venv/bin/python -I - <<'PY'
from pathlib import Path
from shutil import rmtree
from forgeyard import Forge
lab = Forge(Path.cwd() / ".scratch")
print(lab.run("catalog"))
rmtree(lab.root)
PY
```

See the [architecture and contracts](docs/architecture.md), [verification procedure](docs/verification.md), [runtime evidence](docs/demo.txt), [project report](docs/project-report.md) and [learning guide](docs/learning-guide.md).
