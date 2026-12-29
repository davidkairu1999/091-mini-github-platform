"""A small local forge for generated fictional field notes."""

import fcntl
import hashlib
import json
import os
import sqlite3
import stat
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path

from . import gitstore
from .contracts import MAX_ISSUES, REPOS, SCHEMAS, Conflict, UnsafeWorkspace

LAB = "forgeyard-v1"
SEEDS = {
    "harbor": "# Harbor\nWatch the tide at the blue pier.\n",
    "willow": "# Willow\nA path runs beside the orchard.\n",
}


def _ordinary(path):
    info = path.lstat()
    if info.st_uid != os.geteuid() or not (
        stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    ):
        raise UnsafeWorkspace("unexpected owner, link or file type")


def _inspect(root):
    # Check every entry before handing the generated tree to native Git or SQLite.
    allowed = {"manifest.json", "issues.db", "issues.db-journal", *REPOS}
    for path in root.iterdir():
        if path.name not in allowed:
            raise UnsafeWorkspace("unrecognized workspace entry")
    for n, path in enumerate(root.rglob("*")):
        _ordinary(path)
        if n > 2048:
            raise UnsafeWorkspace("workspace entry bound exceeded")
    if not (root / "issues.db").is_file():
        raise UnsafeWorkspace("issue database missing")
    result = {}
    for repo in REPOS:
        path = root / repo
        if {entry.name for entry in path.iterdir()} != {"HEAD", "config", "refs", "objects"}:
            raise UnsafeWorkspace("unrecognized bare repository layout")
        if (path / "HEAD").read_bytes() != b"ref: refs/heads/main\n":
            raise UnsafeWorkspace("unexpected default branch")
        if any((path / "objects/info").iterdir()) or any((path / "objects/pack").iterdir()):
            raise UnsafeWorkspace("unexpected object indirection or pack")
        result[repo] = hashlib.sha256((path / "config").read_bytes()).hexdigest()
    return {"format": 1, "config": result}


def _issues(root, action, q):
    with closing(sqlite3.connect(root / "issues.db", timeout=2)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.row_factory = sqlite3.Row
        if action == "issues":
            return [
                dict(r)
                for r in db.execute("SELECT * FROM issues WHERE repo=? ORDER BY id", (q.repo,))
            ]
        db.execute("BEGIN IMMEDIATE")
        if action == "open":
            count = db.execute("SELECT COUNT(*) FROM issues WHERE repo=?", (q.repo,)).fetchone()[0]
            if count >= MAX_ISSUES:
                raise Conflict("issue capacity reached")
            issue = db.execute(
                "INSERT INTO issues(repo,title) VALUES(?,?)", (q.repo, q.title)
            ).lastrowid
        else:
            issue = q.issue
            updated = db.execute(
                "UPDATE issues SET status=?, version=version+1 "
                "WHERE id=? AND repo=? AND version=? AND status!=?",
                (q.status, issue, q.repo, q.version, q.status),
            )
            if updated.rowcount != 1:
                raise Conflict("unknown issue, stale version or unchanged status")
        return dict(db.execute("SELECT * FROM issues WHERE id=?", (issue,)).fetchone())


class Forge:
    """Use a trusted private parent. No operation accepts a repository location."""

    def __init__(self, parent: Path):
        parent = parent.absolute()
        if parent.resolve(strict=True) != parent or not parent.is_dir():
            raise UnsafeWorkspace("invalid parent")
        self.root = parent / LAB

    def initialize(self):
        if self.root.exists() or self.root.is_symlink():
            raise Conflict("workspace already exists")
        with tempfile.TemporaryDirectory(dir=self.root.parent, prefix=".forge-") as stage:
            fresh = Path(stage) / LAB
            fresh.mkdir(mode=0o700)
            for name, text in SEEDS.items():
                gitstore.seed(fresh / name, text)
            with closing(sqlite3.connect(fresh / "issues.db")) as db:
                db.execute("""CREATE TABLE issues(
                    id INTEGER PRIMARY KEY, repo TEXT NOT NULL, title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed')),
                    version INTEGER NOT NULL DEFAULT 1)""")
            (fresh / "manifest.json").write_text(json.dumps(_inspect(fresh)))
            try:
                fresh.rename(self.root)
            except OSError as exc:
                raise Conflict("workspace initialization raced") from exc
        return {"generated": list(REPOS)}

    @contextmanager
    def _locked(self):
        _ordinary(self.root)
        if self.root.resolve() != self.root or self.root.stat().st_mode & 0o077:
            raise UnsafeWorkspace("private workspace required")
        marker = self.root / "manifest.json"
        _ordinary(marker)
        with os.fdopen(os.open(marker, os.O_RDONLY | os.O_NOFOLLOW), "rb") as lock:
            until = time.monotonic() + 3
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= until:
                        raise Conflict("workspace busy") from None
                    time.sleep(0.01)
            if _inspect(self.root) != json.loads(lock.read(1024)):
                raise UnsafeWorkspace("configuration changed")
            yield

    def run(self, action, **fields):
        if action == "catalog" and not fields:
            with self._locked():
                return [
                    {"repo": r, "main": gitstore.branches(self.root / r)["main"]} for r in REPOS
                ]
        if action not in SCHEMAS:
            raise ValueError("unsupported action or fields")
        request = SCHEMAS[action].model_validate(fields)
        with self._locked():
            if action in {"issues", "open", "status"}:
                return _issues(self.root, action, request)
            return gitstore.perform(self.root / request.repo, action, request)


def scratch():
    directory = Path.cwd() / ".scratch"
    if directory.resolve() != directory or directory.is_symlink():
        raise UnsafeWorkspace("redirected scratch directory")
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory
