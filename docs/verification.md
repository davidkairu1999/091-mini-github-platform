# Verification procedure

Complete the README installation first. In that checkout, with the same trusted local Python and Git, run the following.

```sh
mkdir -p .scratch/build-temp .cache/pip evidence
export TMPDIR="$PWD/.scratch/build-temp" PIP_CACHE_DIR="$PWD/.cache/pip"
.venv/bin/ruff check forgeyard tests scripts
.venv/bin/ruff format --check forgeyard tests scripts
.venv/bin/python -I scripts/demo.py
.venv/bin/pytest --cov=forgeyard --cov-branch --cov-report=term-missing --cov-report=json:evidence/coverage.json --junitxml=evidence/tests.xml
.venv/bin/python -m pip check
.venv/bin/python -m pip_audit -r requirements-dev.txt --require-hashes --disable-pip --format json --output evidence/tooling-audit.json
.venv/bin/python -m build --no-isolation
.venv/bin/python scripts/verify_wheel.py
```

The wheel verifier expects a clean build with one wheel and one source archive. It inspects archive members, installs the wheel into a temporary environment outside the source package, and repeats the demo. The audit queries dependency advisories. Its scope excludes the system Git binary, operating system and local user configuration.

## Reading the evidence

The demo uses two generated bare repositories. It records actual commit IDs, the patch, the two competing promotion results, the winner's history and the stale sibling's rejection. Either writer can win. A fresh Python process reads the closed issue using the CLI. The demo verifies its returned JSON, waits for its own child and removes the private lab. `docs/demo.txt` records a direct run. `docs/installed-runtime.json` records the separate installed-package run. Neither timing nor winner identity is a benchmark.

Tests run ordinary Git for real fixture histories. An injected failure before the ref update models interruption. Another test advances main inside the gap before a Git transaction to exercise conditional rejection. A simulated subprocess timeout checks error handling. These controlled tests complement the actual demonstration. A repeated wheel run or workflow rerun does not increase the number of distinct test cases.

## Recorded authoring verification — 2026-12-28 (America/New_York)

The full quality runner passed Ruff lint and format, pytest, dependency consistency, hash-locked dependency audit, source/wheel builds, and a clean installed-wheel real runtime demonstration.

- Tests: 50 collected, 0 failures, 0 errors, 0 skipped.
- Statements: 323/336 (96.13%).
- Branches: 105/116 (90.52%).
- Combined coverage: 94.69%.
- Dependency audit: 43 distributions, 0 known findings at audit time.
- Direct actual runtime: PASS; 9 named scenario checks, reported separately from pytest cases.
- Clean installed wheel: real network/process demonstration passed from outside the source tree; temporary environment removed.
- Scoped cleanup: every recorded direct and installed-runtime cleanup condition passed.

Measurements: [quality.json](quality.json), [direct runtime](runtime.json), [installed runtime](installed-runtime.json), and [captured demonstration](demo.txt). The two runtime executions are repeated verification, not distinct feature or test-case counts. Their timings are measurements of a tiny synthetic demonstration, not throughput or scalability benchmarks.

This authoring evidence is distinct from Linux GitHub Actions. The batch release checkpoint records the matching published SHA and successful CI run. Source fingerprints cover program, tests, runtime scripts and dependency/CI configuration; report sealing happens afterward. The authoring archive hash describes the archive built during that gate, before these measured reports were sealed. CI builds the published documentation too. Dependency audit coverage does not constitute a complete native-library or infrastructure security assessment. Personal documentation review, code walkthrough and independent practice remain pending.
