"""Authorization is deliberately narrow. Commands operate only on the two generated repositories."""

import os
import subprocess

import pytest
from pydantic import ValidationError

from forgeyard import LAB, Forge, scratch
from forgeyard.contracts import (
    Diff,
    Proposal,
    Read,
    Transition,
    UnsafeWorkspace,
)

VALID = {
    "repo": "harbor",
    "title": "Boat",
    "text": "Sail",
    "name": "tide",
    "path": "docs/log.txt",
    "expected": "a" * 40,
}


@pytest.mark.parametrize(
    "path",
    [
        "../other.txt",
        "/private.txt",
        ".git/config",
        "docs//file.md",
        "folder/../a.txt",
        "one/two/three/four.txt",
        "--help",
        "docs/a\x00.txt",
        r"docs\file.md",
        "run.sh",
        "cmd;exit.txt",
        "notes.txt\n",
    ],
)
def test_reject_non_literal_paths(path):
    with pytest.raises(ValidationError):
        Read(repo="willow", path=path)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("name", "main\nupdate refs/heads/main"),
        ("name", "-q"),
        ("name", "abc.def"),
        ("repo", "../harbor"),
        ("expected", "HEAD"),
        ("expected", "a" * 39),
        ("title", "\t"),
        ("title", " "),
        ("title", "x" * 97),
        ("text", ""),
        ("text", "\x00"),
        ("text", "\x1b[2J"),
        ("text", "\u202e"),
        ("text", "é" * 2049),
    ],
)
def test_proposal_rejects_invalid_requests(key, value):
    with pytest.raises(ValidationError):
        Proposal.model_validate({**VALID, key: value})


def test_reject_raw_revision_and_loose_issue_types():
    for name in ["main~1", "-c", "HEAD:notes", "proposal/../main", "refs/heads/main"]:
        with pytest.raises(ValidationError):
            Diff(repo="harbor", other=name)
    with pytest.raises(ValidationError):
        Transition(repo="harbor", issue=True, version=1, status="closed")
    with pytest.raises(ValidationError):
        Transition(repo="harbor", issue=1, version=1, status="to-do")


def test_git_environment_is_independent_and_noninteractive(tmp_path, monkeypatch):
    bogus = tmp_path / "not-a-repo"
    for variable in [
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_EXEC_PATH",
        "GIT_INDEX_FILE",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_CONFIG_GLOBAL",
        "GIT_TEMPLATE_DIR",
    ]:
        monkeypatch.setenv(variable, str(bogus))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.hooksPath")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", str(bogus))
    original = subprocess.run
    commands = []

    def observe(args, **options):
        env = options["env"]
        assert args[0] == "/usr/bin/git" and "core.hooksPath=/dev/null" in args
        assert options["timeout"] == 5 and not options.get("shell", False)
        assert env["GIT_ALLOW_PROTOCOL"] == "" and env["GIT_CONFIG_NOSYSTEM"] == "1"
        assert env["GIT_CONFIG_GLOBAL"] == os.devnull and "GIT_CONFIG_COUNT" not in env
        assert not any(v == str(bogus) for v in env.values())
        commands.append(args)
        return original(args, **options)

    monkeypatch.setattr(subprocess, "run", observe)
    lab = Forge(tmp_path)
    lab.initialize()
    before = lab.run("branches", repo="harbor")
    lab.run("propose", **{**VALID, "expected": before["main"], "text": "$(echo synthetic)"})
    assert not bogus.exists()
    assert all(not any("synthetic" in x for x in c) for c in commands)


@pytest.mark.parametrize("filename", ["harbor/HEAD", "harbor/config", "issues.db", "manifest.json"])
def test_links_refused(lab, filename):
    original = lab.root / filename
    held = lab.root.parent / "held"
    original.rename(held)
    original.symlink_to(held)
    with pytest.raises(UnsafeWorkspace):
        lab.run("catalog")


def test_unsafe_alternates_and_config_are_refused(lab):
    alt = lab.root / "harbor/objects/info/alternates"
    alt.write_text("external")
    with pytest.raises(UnsafeWorkspace):
        lab.run("catalog")
    alt.unlink()
    config = lab.root / "harbor/config"
    config.write_text(config.read_text() + "\n[include]\n path = fake\n")
    with pytest.raises(UnsafeWorkspace):
        lab.run("catalog")


def test_marker_and_permissions(lab):
    lab.root.chmod(0o755)
    with pytest.raises(UnsafeWorkspace):
        lab.run("catalog")
    lab.root.chmod(0o700)
    (lab.root / "extra").touch()
    with pytest.raises(UnsafeWorkspace):
        lab.run("catalog")


def test_nonowned_root_and_scratch_refused(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    real = tmp_path / "private"
    real.mkdir()
    alias = tmp_path / ".scratch"
    alias.symlink_to(real, target_is_directory=True)
    with pytest.raises(UnsafeWorkspace):
        Forge(alias)
    with pytest.raises(UnsafeWorkspace):
        scratch()
    assert not (real / LAB).exists()
