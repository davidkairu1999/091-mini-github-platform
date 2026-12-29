"""Exercise the installed API and reopen the same private lab from a fresh CLI process."""

import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from forgeyard import Forge
from forgeyard.contracts import Conflict


def exercise(work, report):
    parent = work / ".scratch"
    parent.mkdir()
    lab = Forge(parent)
    lab.initialize()
    catalog = lab.run("catalog")
    report["catalog"] = catalog
    base = catalog[0]["main"]
    repo = "harbor"
    issue = lab.run("open", repo=repo, title="Check the tide notes")
    changes = [
        lab.run(
            "propose",
            repo=repo,
            expected=base,
            name=name,
            title=f"Describe the {color} pier",
            path="notes/welcome.md",
            text=f"# Harbor\nWatch the tide at the {color} pier.\n",
        )
        for name, color in [("dawn", "red"), ("dusk", "green")]
    ]
    before = lab.run("branches", repo=repo)
    diff = lab.run("diff", repo=repo, other="proposal/dawn")
    report.update(branches_before=before, proposals=changes, preview=diff)
    gate = Barrier(2, timeout=5)

    def promote(change):
        gate.wait()
        name = change["branch"].split("/")[1]
        try:
            new = Forge(parent).run(
                "promote", repo=repo, name=name, expected=base, tip=change["tip"]
            )
            return {"name": name, "result": "promoted", **new}
        except Conflict:
            return {"name": name, "result": "conflict"}

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(promote, changes))
    report["promotion_attempts"] = outcomes
    winner = next(item for item in outcomes if item["result"] == "promoted")
    loser = next(x for x in changes if x["tip"] != winner["main"])
    after = lab.run("branches", repo=repo)
    try:
        lab.run(
            "promote",
            repo=repo,
            name=loser["branch"].split("/")[1],
            expected=after["main"],
            tip=loser["tip"],
        )
    except Conflict as conflict:
        report["stale_sibling"] = str(conflict)
    history = lab.run("history", repo=repo)
    snapshot = lab.run("read", repo=repo, path="notes/welcome.md")
    closed = lab.run("status", repo=repo, issue=issue["id"], version=1, status="closed")
    report.update(branches_after=after, history=history, snapshot=snapshot, issue=closed)
    with subprocess.Popen(
        [sys.executable, "-I", "-m", "forgeyard", "issues", "harbor"],
        cwd=work,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        try:
            stdout, _ = process.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        finally:
            report["reader_pid"] = process.pid
            report["cleanup"]["reader_reaped"] = process.poll() is not None
    restored = json.loads(stdout)
    report["issues_after_restart"] = restored
    report["checks"] = {
        "two_generated_repositories": len(catalog) == 2,
        "proposals_leave_main_unchanged": len(before) == 3 and before["main"] == base,
        "preview_shows_change": "+Watch the tide at the red pier." in diff["patch"],
        "one_concurrent_winner": sorted(x["result"] for x in outcomes) == ["conflict", "promoted"],
        "stale_sibling_rejected": report.get("stale_sibling") == "not a fast-forward",
        "fast_forward_history": [x["commit"] for x in history] == [winner["main"], base],
        "selected_blob_visible": snapshot["head"] == winner["main"]
        and snapshot
        == lab.run("read", repo=repo, path="notes/welcome.md", branch="proposal/" + winner["name"]),
        "issues_survive_cli_restart": process.returncode == 0
        and restored == [closed]
        and closed["version"] == 2
        and closed["status"] == "closed",
        "second_repo_unaffected": lab.run("catalog")[1] == catalog[1],
    }


def main():
    started = time.monotonic()
    target = Path(
        os.environ.get("PROJECT100_EVIDENCE_DIR", Path(__file__).resolve().parents[1] / "evidence")
    )
    if target.resolve() != target or target.is_symlink():
        raise ValueError("unsafe evidence directory")
    target.mkdir(exist_ok=True)
    report = dict(
        status="FAIL",
        python=platform.python_version(),
        platform=platform.platform(),
        runtime_kind="Local Git plumbing, concurrent proposals and SQLite CLI restart",
        pid=os.getpid(),
        checks={},
        cleanup={},
    )
    work = None
    try:
        with tempfile.TemporaryDirectory(dir=target, prefix="forge-demo-") as folder:
            work = Path(folder)
            exercise(work, report)
    except Exception as exc:
        report["failure"] = type(exc).__name__
    finally:
        report["cleanup"]["temporary_lab_removed"] = work is not None and not work.exists()
        if (
            "failure" not in report
            and report["checks"]
            and all(report["checks"].values())
            and all(report["cleanup"].values())
        ):
            report["status"] = "PASS"
        report["observed_seconds"] = round(time.monotonic() - started, 6)
        body = json.dumps(report, indent=2) + "\n"
        with tempfile.NamedTemporaryFile(mode="w", dir=target, delete=False) as out:
            out.write(body)
        os.replace(out.name, target / "runtime.json")
        print(body, end="")
    return int(report["status"] != "PASS")


if __name__ == "__main__":
    sys.exit(main())
