"""The input vocabulary is closed. Neither refs nor file names are raw Git syntax."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

REPOS = ("harbor", "willow")
MAX_BYTES = 4096
MAX_PROPOSALS = 32
MAX_FILES = 24
MAX_ISSUES = 100
REF = r"^proposal/[a-z][a-z0-9-]{0,23}$"
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
Title = Annotated[str, Field(min_length=1, max_length=96)]
PathName = Annotated[
    str, Field(pattern=r"^([a-z][a-z0-9_-]{0,23}/){0,2}[a-z][a-z0-9_-]{0,23}\.(txt|md)$")
]


class Conflict(ValueError):
    """A precondition changed or would produce an invalid transition."""


class UnsafeWorkspace(RuntimeError):
    """The workspace is absent, incomplete, or no longer recognizable."""


class GitFailure(RuntimeError):
    """A bounded Git invocation failed."""


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    repo: Literal["harbor", "willow"]


class Browse(Request):
    branch: str = "main"

    @field_validator("branch")
    @classmethod
    def named_branch(cls, value):
        if value != "main" and not re.fullmatch(REF, value):
            raise ValueError("unknown branch spelling")
        return value


class Read(Browse):
    path: PathName


class Diff(Browse):
    other: str

    @field_validator("other")
    @classmethod
    def other_branch(cls, value):
        return cls.named_branch(value)


class Titled(Request):
    title: Title

    @field_validator("title")
    @classmethod
    def printable(cls, value):
        if not value.isprintable() or not value.strip():
            raise ValueError("use one printable line")
        return value


class Proposal(Titled):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{0,23}$")
    expected: Digest
    path: PathName
    text: str = Field(min_length=1, max_length=MAX_BYTES)

    @field_validator("text")
    @classmethod
    def safe_text(cls, value):
        if not all(ch in "\n\t" or ch.isprintable() for ch in value):
            raise ValueError("text contains controls")
        if len(value.encode()) > MAX_BYTES:
            raise ValueError("blob exceeds byte limit")
        return value


class Promotion(Request):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{0,23}$")
    expected: Digest
    tip: Digest


class Transition(Request):
    issue: int = Field(ge=1, le=MAX_ISSUES * len(REPOS))
    version: int = Field(ge=1, le=2**31 - 1)
    status: Literal["open", "closed"]


SCHEMAS = {
    "branches": Request,
    "history": Browse,
    "tree": Browse,
    "read": Read,
    "diff": Diff,
    "propose": Proposal,
    "promote": Promotion,
    "open": Titled,
    "status": Transition,
    "issues": Request,
}
