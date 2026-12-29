import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

import forgeyard
from forgeyard import Forge
from forgeyard.__main__ import main
from forgeyard.contracts import Conflict


def test_issue_scope_version_and_restart(lab):
    title = "Marina's fence; DROP TABLE issues"
    issue = lab.run("open", repo="harbor", title=title)
    assert issue == dict(id=1, repo="harbor", version=1, title=title, status="open")
    for repo, version, status in [
        ("harbor", 1, "open"),
        ("harbor", 2, "closed"),
        ("willow", 1, "closed"),
    ]:
        with pytest.raises(Conflict):
            lab.run("status", repo=repo, issue=1, version=version, status=status)
    assert lab.run("issues", repo="willow") == []
    closed = lab.run("status", repo="harbor", issue=1, version=1, status="closed")
    reopened = Forge(lab.root.parent)
    assert reopened.run("issues", repo="harbor") == [closed]
    assert reopened.run("status", repo="harbor", issue=1, version=2, status="open")["version"] == 3


def test_issue_capacity_per_repository(lab, monkeypatch):
    monkeypatch.setattr(forgeyard, "MAX_ISSUES", 1)
    lab.run("open", repo="harbor", title="A")
    with pytest.raises(Conflict, match="capacity"):
        lab.run("open", repo="harbor", title="B")
    assert lab.run("open", repo="willow", title="C")["id"] == 2


def test_issue_concurrent_close(lab):
    lab.run("open", repo="harbor", title="Tide")
    barrier = Barrier(2, timeout=5)

    def close(_):
        barrier.wait()
        try:
            return lab.run("status", repo="harbor", issue=1, version=1, status="closed")["version"]
        except Conflict:
            return -1

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(close, range(2))) == [-1, 2]


def test_cli_roundtrip(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    assert main(["init"]) == 3
    capsys.readouterr()
    assert main(["branches", "harbor"]) == 0
    base = json.loads(capsys.readouterr().out)["main"]
    assert (
        main(
            [
                "propose",
                "harbor",
                "--name",
                "land",
                "--title",
                "Find shore",
                "--expected",
                base,
                "--text",
                "Sail",
                "--path",
                "log.txt",
            ]
        )
        == 0
    )
    tip = json.loads(capsys.readouterr().out)["tip"]
    assert main(["promote", "harbor", "--expected", base, "--tip", tip, "--name", "land"]) == 0
    assert main(["read", "harbor", "--path", "../hidden"]) == 1
    error = capsys.readouterr().err
    assert "ValidationError" in error and "hidden" not in error
