"""All Git operations run in per-test generated repositories."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from pydantic import ValidationError

from forgeyard import Forge, gitstore
from forgeyard.contracts import MAX_BYTES, Conflict, GitFailure

H = "harbor"


def head(lab):
    return lab.run("branches", repo=H)["main"]


def propose(lab, name="dawn", text="Hello\n", path="docs/log.md", base=None):
    return lab.run(
        "propose",
        repo=H,
        name=name,
        title="New notes",
        expected=base or head(lab),
        path=path,
        text=text,
    )


def promote(lab, proposal, **changes):
    args = dict(
        name=proposal["branch"].split("/")[1], expected=proposal["base"], tip=proposal["tip"]
    )
    return lab.run("promote", repo=H, **{**args, **changes})


def test_seed_and_immutable_snapshots(lab):
    assert [entry["repo"] for entry in lab.run("catalog")] == ["harbor", "willow"]
    before = head(lab)
    other = lab.run("branches", repo="willow")
    change = propose(lab, path="docs/trip/day.md", text="A blue boat ⛵\n")
    assert head(lab) == before
    assert lab.run("branches", repo=H) == {"main": before, "proposal/dawn": change["tip"]}
    assert set(lab.run("tree", repo=H, branch="proposal/dawn")["blobs"]) == {
        "notes/welcome.md",
        "docs/trip/day.md",
    }
    patch = lab.run("diff", repo=H, other="proposal/dawn")
    assert "+A blue boat ⛵" in patch["patch"] and not patch["truncated"]
    assert promote(lab, change) == {"previous": before, "main": change["tip"]}
    assert lab.run("read", repo=H, path="docs/trip/day.md")["text"] == "A blue boat ⛵\n"
    assert lab.run("diff", repo=H, other="proposal/dawn")["bytes"] == 0
    assert lab.run("branches", repo="willow") == other
    assert [x["commit"] for x in lab.run("history", repo=H)] == [change["tip"], before]
    with pytest.raises(Conflict):
        promote(lab, change, expected=change["tip"])


def test_stale_sibling_rejected_even_with_fresh_main(lab):
    a = propose(lab, "sun")
    b = propose(lab, "moon", "Evening")
    promote(lab, a)
    with pytest.raises(Conflict, match="heads changed"):
        promote(lab, b)
    with pytest.raises(Conflict, match="not a fast-forward"):
        promote(lab, b, expected=head(lab))
    with pytest.raises(Conflict):
        propose(lab, "stale", base=b["base"])
    assert head(lab) == a["tip"]


def test_expected_tip_and_duplicate_name(lab):
    proposal = propose(lab)
    with pytest.raises(Conflict):
        promote(lab, proposal, tip="0" * 40)
    with pytest.raises(Conflict):
        propose(lab, text="Different")
    with pytest.raises(Conflict, match="empty change"):
        propose(
            lab,
            "empty",
            path="notes/welcome.md",
            text=lab.run("read", repo=H, path="notes/welcome.md")["text"],
        )
    assert head(lab) == proposal["base"]


def test_update_ref_transaction_verifies_both_heads(lab, monkeypatch):
    a = propose(lab, "sun", "First")
    b = propose(lab, "moon", "Second")
    original = gitstore._run

    def race(path, *args, **kwargs):
        if args[0] == "update-ref":
            # Simulate a valid concurrent writer after our ancestry check, prior to CAS.
            original(path, "update-ref", "refs/heads/main", b["tip"], b["base"])
        return original(path, *args, **kwargs)

    monkeypatch.setattr(gitstore, "_run", race)
    with pytest.raises(GitFailure):
        promote(lab, a)
    assert head(lab) == b["tip"]


def test_interruption_before_ref_update_preserves_head_and_allows_retry(lab, monkeypatch):
    before = lab.run("branches", repo=H)
    original = gitstore._run

    def fail(path, *args, **kwargs):
        if args[0] == "update-ref":
            raise GitFailure("interrupted")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as scope:
        scope.setattr(gitstore, "_run", fail)
        with pytest.raises(GitFailure):
            propose(lab)
    reopened = Forge(lab.root.parent)
    assert reopened.run("branches", repo=H) == before
    change = propose(reopened)
    assert change["tip"] == lab.run("branches", repo=H)["proposal/dawn"]


def test_racing_promotions_have_one_winner(lab):
    changes = [propose(lab, "west", "Left"), propose(lab, "east", "Right")]
    gate = Barrier(2, timeout=5)

    def race(proposal):
        gate.wait()
        try:
            return promote(Forge(lab.root.parent), proposal)["main"]
        except Conflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(race, changes))
    assert outcomes.count(None) == 1 and head(lab) in outcomes


def test_bounded_utf8_diff(lab):
    propose(lab, text="ä" * (MAX_BYTES // 2))
    diff = lab.run("diff", repo=H, other="proposal/dawn")
    assert diff["truncated"] and len(diff["patch"].encode()) <= MAX_BYTES < diff["bytes"]


def test_history_and_inventory_caps(lab, monkeypatch):
    monkeypatch.setattr(gitstore, "MAX_PROPOSALS", 2)
    monkeypatch.setattr(gitstore, "MAX_FILES", 2)
    promote(lab, propose(lab))
    with pytest.raises(Conflict, match="file capacity"):
        propose(lab, "second", "Text", "other.txt")
    promote(lab, propose(lab, "second", "Text"))
    with pytest.raises(Conflict, match="proposal capacity"):
        propose(lab, "last")


def test_unknown_paths_and_actions(lab):
    with pytest.raises(LookupError):
        lab.run("read", repo=H, path="absent.txt")
    with pytest.raises(LookupError):
        lab.run("history", repo=H, branch="proposal/unknown")
    with pytest.raises(ValueError):
        lab.run("clone", repo=H)
    with pytest.raises(ValidationError):
        lab.run("tree", repo=H, remote="origin")


def test_git_timeout_is_sanitized(lab, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("secret input", 5)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(GitFailure, match="git for-each-ref failed"):
        lab.run("catalog")


def test_long_history_returns_only_ten_most_recent_commits(lab):
    revisions = []
    for i in range(11):
        proposal = propose(lab, f"edit-{i}", f"Observation {i}\n")
        revisions.append(promote(lab, proposal)["main"])
    history = lab.run("history", repo=H)
    assert [entry["commit"] for entry in history] == revisions[-10:][::-1]
