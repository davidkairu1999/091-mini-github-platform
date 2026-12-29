# Project 091 · Mini GitHub Platform

## Engineering outcome

Forgeyard connects text browsing, issue tracking and controlled change proposals to two local field journals. Git owns branch state and commit ancestry. SQLite owns issue status. A reader can compare immutable snapshots even after another proposal moves main.

The central design problem is a stale write. Two commands can both observe a valid base. The Git transaction checks the same base again when publishing a proposal, and promotion verifies both refs plus ancestry. Issue updates express the corresponding version test in SQL. A CLI keeps the exercise focused on these consistency boundaries.

## Evidence and limits

Use the [verification procedure](verification.md) and inspect the [actual demonstration](demo.txt) for a competing promotion, an explicit rejected sibling and a closed issue restored by a separate CLI process. The [architecture](architecture.md) defines caps and failure behavior.

This lab has one local writer lock and two fixed repositories. There are no remote Git operations, identities for users, merge resolution, hosted service, arbitrary file uploads or reviewer approval. A private filesystem is a prerequisite. The exercised workload establishes local behavior only.

## Résumé evidence draft

Built an AI-assisted local Git forge with real bare-repository commits, bounded text diffs, conditional fast-forward updates and versioned SQLite issues. Exercised competing promotions, stale-write rejection and process restart recovery.

Personal review, walkthrough and independent extension remain pending. The [learning guide](learning-guide.md) records the reserved exercise.
