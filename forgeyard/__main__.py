"""Shell-facing interface. Print stable JSON, never raw Git diagnostics or rejected data."""

import argparse
import json
import sqlite3
import sys

from . import Forge, scratch
from .contracts import SCHEMAS, Conflict


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Browse and change two generated local Git repos.", allow_abbrev=False
    )
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("init", help="create a private lab once")
    actions.add_parser("catalog", help="list repositories and current main heads")
    for action, schema in SCHEMAS.items():
        sub = actions.add_parser(action, allow_abbrev=False)
        sub.add_argument("repo", choices=["harbor", "willow"])
        for field, details in schema.model_fields.items():
            if field == "repo":
                continue
            sub.add_argument(
                "--" + field,
                required=details.is_required(),
                default=argparse.SUPPRESS,
                type=int if field in {"issue", "version"} else str,
            )
    values = vars(parser.parse_args(argv))
    action = values.pop("action")
    try:
        forge = Forge(scratch())
        result = forge.initialize() if action == "init" else forge.run(action, **values)
    except (ValueError, RuntimeError, LookupError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"error": type(exc).__name__}), file=sys.stderr)
        return 3 if isinstance(exc, Conflict) else 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
