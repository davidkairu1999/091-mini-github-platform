# Where state lives

`forgeyard.__main__` maps command-line fields onto the strict, closed schemas in `contracts.py`. `Forge.run` validates before taking a bounded advisory lock on a private manifest. It checks file types, owners, layout, generated Git configuration hashes, and absence of object alternates or packs. Then one operation goes to a generated bare repository or SQLite. The lock serializes cooperating commands across both journals, trading parallelism for simple capacity checks and consistent local reads.

`init` constructs two seeded bare repositories and a database under a unique private staging directory. It renames the prepared directory into place. Repeated initialization fails. The catalog fixes the names `harbor` and `willow` but always reads current heads from Git. No cached branch table exists.

## Command contract

All commands except `init` and `catalog` take a repository name as their first argument. Optional `--branch` defaults to `main`. Proposal names begin with a lowercase letter followed by up to 23 lowercase letters, digits or hyphens. A branch is `main` or `proposal/<name>`. A commit ID is a full, lowercase 40-digit hexadecimal Git object name.

| Command | Required options | Result |
| --- | --- | --- |
| `branches` | none | Current branch-to-commit map |
| `history` | none | Up to ten commits with subjects from the selected branch |
| `tree` | none | Selected head and flattened paths to blob IDs |
| `read` | `--path` | Head, blob ID and UTF-8 text on the selected branch |
| `diff` | `--other` | Unified patch from the selected branch to another branch, with both heads, full byte count and a truncation flag |
| `propose` | `--name --expected --path --title --text` | Created branch, base, tip and edited path |
| `promote` | `--name --expected --tip` | Previous and new main heads |
| `open` | `--title` | New issue at version 1 |
| `issues` | none | This repository's issues ordered by ID |
| `status` | `--issue --version --status` | Updated issue at the next version |

Commands print JSON on success and return 0. A conflict returns 3. Syntax errors from argument parsing return 2. Validation, missing data and storage failures return 1. A failed Git transaction may indicate a competing writer outside the supported CLI. Re-read the heads before retrying. No raw Git diagnostics are emitted through the CLI.

Paths have at most two directories, then a file ending in `.txt` or `.md`. Each component stem starts with a lowercase letter, then up to 23 lowercase letters, digits, underscores or hyphens. Titles are printable single lines up to 96 characters. Text is nonempty printable UTF-8 with tabs and line feeds permitted, capped at 4,096 bytes. A repository permits 24 files per tree, 32 retained proposals and 100 issues. The bounded input tree constrains diff generation. Only a valid UTF-8 prefix of at most 4,096 bytes is returned.

## Git write protocol

1. Snapshot direct branch refs and validate the expected main. Read the parent tree with `ls-tree -rz`. All file entries must be regular blobs. There is no working tree or mutable index.
2. Pipe new text to `hash-object -w --stdin`. Rebuild nested trees bottom-up with `mktree -z`, retaining existing blob IDs. Use `commit-tree` with one parent. A no-op edit is rejected.
3. Submit `verify main` and `create proposal/<name>` together via `update-ref --stdin` using full refs. Failure before publication can leave unreachable objects, never a partial published edit.
4. To promote, compare both supplied heads against the current refs. Reject identical heads and require the merge base to equal main. In one Git transaction, verify the proposal tip and update main conditional on its old commit. The proposal branch remains inspectable. Only a fast-forward is supported.

A repository may contain two child commits from the same base. Once one wins promotion, the second has a stale base. Supplying today's main ID for that second child still fails the ancestry test.

## Issue protocol and boundaries

SQLite stores `issues(id, repo, title, status, version)`. IDs span both journals. A guarded SQL update requires a matching repository, ID, version and a different target state. Both `open` and `closed` are valid states. An outdated writer gets a conflict. The transaction spans one issue operation. There is no atomic operation across Git and SQLite.

The application supplies fixed Git arguments, a private environment, an explicit bare Git directory and a five-second timeout per child. It ignores inherited Git configuration, disables templates, hooks, prompts, protocols, external diffs and text conversion, and never evaluates stored text. No author-supplied command is run. The lock deadline is three seconds and the SQLite busy timeout is two seconds.

This single-user model assumes a trusted machine and private parent directory. File checks cannot protect against a malicious same-user process racing or replacing the lab. Do not import, manually edit, garbage collect, pack or attach remotes to the generated repositories. Abrupt interruption can leave stale Git lock files or unreachable objects. Preserve evidence and recreate a disposable lab if necessary.
