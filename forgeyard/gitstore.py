"""Bare, generated repositories. No checkout, clone, external diff, or user-selected Git command."""

import os
import re
import subprocess
from pathlib import Path

from pydantic import TypeAdapter

from .contracts import (
    MAX_BYTES,
    MAX_FILES,
    MAX_PROPOSALS,
    REF,
    Conflict,
    GitFailure,
    PathName,
    Promotion,
    Proposal,
    UnsafeWorkspace,
)


def _run(directory: Path, *args: str, data: bytes = b"") -> bytes:
    environment = {
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "HOME": str(directory),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_LITERAL_PATHSPECS": "1",
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CEILING_DIRECTORIES": str(directory.parent),
    }
    for role in ("AUTHOR", "COMMITTER"):
        environment[f"GIT_{role}_NAME"] = "David Kairu"
        environment[f"GIT_{role}_EMAIL"] = "362967615+davidkairu1999@users.noreply.github.com"
    command = [
        "/usr/bin/git",
        "--no-pager",
        f"--git-dir={directory}",
        "-c",
        "core.hooksPath=" + os.devnull,
        "-c",
        "gc.auto=0",
        "-c",
        "protocol.allow=never",
        "-c",
        "commit.gpgSign=false",
        *args,
    ]
    try:
        result = subprocess.run(
            command,
            cwd=directory,
            input=data,
            env=environment,
            capture_output=True,
            timeout=5,
            check=True,
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError) as exc:
        raise GitFailure(f"git {args[0]} failed") from exc
    return result.stdout


def _oid(raw: bytes) -> str:
    value = raw.decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise UnsafeWorkspace("unexpected object ID")
    return value


def _tree(directory, files):
    """Recursively build tree objects from a bounded path-to-blob mapping."""
    records = []
    groups = {}
    for path, blob in files.items():
        name, _, rest = path.partition("/")
        if rest:
            groups.setdefault(name, {})[rest] = blob
        else:
            records.append(f"100644 blob {blob}\t{name}\0")
    for group, entries in groups.items():
        records.append(f"040000 tree {_tree(directory, entries)}\t{group}\0")
    return _oid(_run(directory, "mktree", "-z", data="".join(records).encode()))


def _commit(directory, files, title, parent=None):
    tree = _tree(directory, files)
    args = ["-p", parent] if parent else []
    return _oid(_run(directory, "commit-tree", tree, *args, data=(title + "\n").encode()))


def seed(directory: Path, description: str):
    directory.mkdir(mode=0o700)
    _run(
        directory, "init", "--bare", "--template=", "--object-format=sha1", "--initial-branch=main"
    )
    blob = _oid(_run(directory, "hash-object", "-w", "--stdin", data=description.encode()))
    commit = _commit(directory, {"notes/welcome.md": blob}, "Start the field notes")
    _run(directory, "update-ref", "refs/heads/main", commit, "0" * 40)


def branches(directory) -> dict[str, str]:
    raw = _run(
        directory, "for-each-ref", "--format=%(refname) %(objectname) %(objecttype) %(symref)"
    )
    heads = {}
    for line in raw.decode().splitlines():
        name, oid, kind, link = line.split(" ", 3)
        branch = name.removeprefix("refs/heads/")
        if (
            not name.startswith("refs/heads/")
            or link
            or kind != "commit"
            or (branch != "main" and not re.fullmatch(REF, branch))
        ):
            raise UnsafeWorkspace("unexpected reference")
        heads[branch] = _oid(oid.encode())
    if "main" not in heads or len(heads) > MAX_PROPOSALS + 1:
        raise UnsafeWorkspace("invalid branch inventory")
    return heads


def _head(refs, name):
    if name not in refs:
        raise LookupError("branch not found")
    return refs[name]


def _files(directory, revision):
    raw = _run(directory, "ls-tree", "-rz", revision)
    result = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, filename = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        if mode != b"100644" or kind != b"blob" or len(result) >= MAX_FILES:
            raise UnsafeWorkspace("unexpected tree entry")
        path = TypeAdapter(PathName).validate_python(filename.decode())
        result[path] = _oid(oid)
    return result


def _propose(directory, refs, q: Proposal):
    name = "proposal/" + q.name
    if refs["main"] != q.expected or name in refs:
        raise Conflict("main changed or proposal name taken")
    if len(refs) > MAX_PROPOSALS:
        raise Conflict("proposal capacity reached")
    files = _files(directory, q.expected)
    if q.path not in files and len(files) >= MAX_FILES:
        raise Conflict("file capacity reached")
    data = q.text.encode()
    blob = _oid(_run(directory, "hash-object", "-w", "--stdin", data=data))
    if files.get(q.path) == blob:
        raise Conflict("empty change")
    files[q.path] = blob
    tip = _commit(directory, files, q.title, q.expected)
    transaction = f"verify refs/heads/main {q.expected}\ncreate refs/heads/{name} {tip}\n"
    _run(directory, "update-ref", "--stdin", data=transaction.encode())
    return {"branch": name, "base": q.expected, "tip": tip, "path": q.path}


def _promote(directory, refs, q: Promotion):
    name = "proposal/" + q.name
    tip = _head(refs, name)
    if refs["main"] != q.expected or tip != q.tip or tip == q.expected:
        raise Conflict("expected heads changed or proposal already promoted")
    # A stale sibling cannot be promoted even if the caller supplies the new main SHA.
    base = _oid(_run(directory, "merge-base", q.expected, tip))
    if base != q.expected:
        raise Conflict("not a fast-forward")
    transaction = f"verify refs/heads/{name} {tip}\nupdate refs/heads/main {tip} {q.expected}\n"
    _run(directory, "update-ref", "--stdin", data=transaction.encode())
    return {"previous": q.expected, "main": tip}


def perform(directory, action, q):
    refs = branches(directory)
    if action == "branches":
        return refs
    if action == "propose":
        return _propose(directory, refs, q)
    if action == "promote":
        return _promote(directory, refs, q)
    head = _head(refs, q.branch)
    if action == "history":
        raw = _run(directory, "log", "--max-count=10", "--format=%H%x09%s", head, "--")
        return [
            dict(zip(("commit", "title"), line.split("\t", 1), strict=True))
            for line in raw.decode().splitlines()
        ]
    if action == "diff":
        other = _head(refs, q.other)
        raw = _run(
            directory,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--no-color",
            "--unified=2",
            head,
            other,
            "--",
        )
        return {
            "from": head,
            "to": other,
            "bytes": len(raw),
            "truncated": len(raw) > MAX_BYTES,
            "patch": raw[:MAX_BYTES].decode(errors="ignore"),
        }
    files = _files(directory, head)
    if action == "tree":
        return {"head": head, "blobs": files}
    if q.path not in files:
        raise LookupError("text file not found")
    blob = files[q.path]
    if int(_run(directory, "cat-file", "-s", blob)) > MAX_BYTES:
        raise UnsafeWorkspace("oversize blob")
    return {"head": head, "blob": blob, "text": _run(directory, "cat-file", "blob", blob).decode()}
