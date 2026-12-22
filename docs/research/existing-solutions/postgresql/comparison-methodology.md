# How to extend the PostgreSQL replication comparison

English | [Русский](comparison-methodology.ru.md)

Compare mechanisms and their limits under the same conditions. The [nine-dossier report:5–17](approach-comparison.md) is the worked example. Its counts describe that sample. The steps below guide future updates.

| Step | Result |
|---|---|
| [1. Fix the sample](#1-fix-the-sample) | List of dossiers, changes, revisions and modes |
| [2. Record evidence](#2-record-evidence) | One checkable claim per row |
| [3. Compare paths](#3-compare-paths) | Six answers and a maintenance assessment per dossier |
| [4. Count dossiers](#4-count-dossiers) | Named sets, overlaps and gaps |
| [5. Verify the update](#5-verify-the-update) | Two editions with the same evidence and counts |

## 1. Fix the sample

Before analysis, fetch the research repository and each available upstream repository with `git fetch <remote> --tags`. Record the previous and proposed full commit IDs. Run `git diff --name-status <old> <new>` in each repository. List added, changed, renamed and removed dossiers, source files, documentation and saved results. For a first review, inventory the selected revision with `git ls-tree -r --name-only <new>`. If a fetch fails, identify the last available revision.

Use the [inventory](README.md) to find candidates. Include a system when its dossier covers the [six questions](analysis-questions.md) with evidence or explicit gaps and identifies client and operator tasks. Record exclusions and reasons. Count one dossier per system. Translations, studies, versions and modes share its ID.

Pin the dossier revision separately from the server, extensions and dependencies. For vendor material, record the release, URL and access date. Record deployment, topology, defaults and active settings. Keep incompatible versions in separate [evidence rows](#2-record-evidence).

**Sources:** [Report:17](approach-comparison.md), [version example:69](approach-comparison.md#3-initial-state), [questions:59–61](analysis-questions.md).

## 2. Record evidence

Copy this row for each property and mode. The BiHA example uses vendor documentation.

| ID / release / mode | Question / property | Mechanism and effect | Evidence / location | Limit |
|---|---|---|---|---|
| BiHA / Enterprise 18 / `proxima` P2L | 2 / product routing | Proxy selects `LEADER_RW` | docs: [biha/user-experience.md:9–13](biha/user-experience.md) | Timing without a writable leader is unknown |

Label **source** for a checked code path, **docs** for documented behavior and **test** for a saved observation. For tests, cite the setup, fault, result and untested cases. Mark deductions as **inference** and proposed actions as **proposal**. Neither proves implementation. Keep conflicting evidence visible until the revision or mode explains it.

Link local files with line ranges. For GitHub code, open each range at the verified full SHA. Link each range separately as `https://github.com/OWNER/REPO/blob/COMMIT_SHA/PATH#LSTART-LEND`. Check the caller and active branch before claiming a guarantee.

**Sources:** [Report:17,31](approach-comparison.md#1-commit-and-replay), [BiHA architecture:25–31](biha/architecture-analysis.md), [BiHA client:9–13](biha/user-experience.md).

## 3. Compare paths

For each mode, follow one write from request to recovery. For each [question](analysis-questions.md), identify the component, native PostgreSQL function, trigger and visible effect. Compare the benefit with its cost. Give one failure sequence and state what can still progress. Use the linked report sections as examples.

| Topic | What to check |
|---|---|
| [1. Commit and replay](approach-comparison.md#1-commit-and-replay) | Separate receipt, write, flush, agreement, apply, redo and client reply. Which step blocks? After promotion, who repairs a divergent suffix or affected pages? |
| [2. Client failover](approach-comparison.md#2-client-failover) | Who detects failure, isolates the old writer and selects the new one? Trace reconnection, open transactions and session restoration. How can the client check a lost COMMIT reply before retry? |
| [3. Initial state](approach-comparison.md#3-initial-state) | Identify the donor, database copy, voter snapshot and resume position. Check retention, history identity and restart after an interrupted copy or log gap. |
| [4. Membership](approach-comparison.md#4-membership) | Separate responders, voters and promotion candidates. Compute quorums before, during and after a change. Check failed admission, leader removal and removal of an unreachable voter. |
| [5. Transport](approach-comparison.md#5-transport) | Trace peer transport separately from local delivery and native commit waits. Who acknowledges what? Check asynchronous operation, loss of responders and disabled disk sync. |
| [6. Log contents](approach-comparison.md#6-log-contents) | Trace one entry from producer to consumer. Identify payload, granularity and apply effect. If agreement covers only control state, trace database recovery separately. |
| [7. Maintenance](approach-comparison.md#7-maintenance) | List core changes, services, storage and dependencies. Identify who installs, monitors, upgrades and restores each component. Check version mismatch and rollback. Separate measured work from estimates. |

Cross-check election versus data durability in [BiHA:6–8](../biha.md), WAL ranges in [Neon:32](../neon.md) and separate flush and append paths in [PolarDB:70](../polardb.md). Match revisions before using a study as [evidence](#2-record-evidence).

**Sources:** [Questions:7–59](analysis-questions.md), [report:19–137](approach-comparison.md), studies linked above.

## 4. Count dossiers

Set `N` to the number of included IDs from [step 1](#1-fix-the-sample). Define the property, accepted evidence and eligible modes before counting. List matching IDs and report distinct matches over `N`. Count each ID once per property. Only exhaustive, mutually exclusive groups must sum to `N`.

Mark **unknown** when evidence cannot decide, **absent** when evidence rules out the path in scope and **inapplicable** when the question has no object. Keep all three out of the positive count and in `N`. Report each status separately. A gap means no verified example.

- **Overlap.** Product routing: Dirac, Neon, BiHA. Explicit multi-host examples: PostgreSQL, pg_auto_failover, PolarDB, BiHA. BiHA lists several proxy ports. The union is `(3 + 4 − 1)/9 = 6/9` ([report:39–40](approach-comparison.md#2-client-failover)).
- **Optional path.** Source checks give `5/9` main native waits. Including the optional second wait in PolarDB gives `(5 + 1)/9 = 6/9`. Keep BiHA documentation separate ([report:102](approach-comparison.md#5-transport)).
- **Gap.** Require evidence that a floating IP moves between hosts. A proxy or stable name does not qualify. Zero matching IDs gives `0/9` ([report:57](approach-comparison.md#2-client-failover)). Keep HighGo outside both counts. Its VIP and Raft descriptions lack a verified common version. Recheck that version and address ownership before inclusion.

**Sources:** [BiHA client:9–13](biha/user-experience.md), [HighGo inventory:259–263](README.md#21-highgo-ha--highgo), report rows linked above.

## 5. Verify the update

1. Recheck the affected [rows](#2-record-evidence). Record old and new revisions, changed IDs, classifications, counts and reasons in the update notes. List unresolved gaps and the next check for each.
2. Rebuild every [set](#4-count-dossiers) from the rows. Recalculate all denominators, overlaps and zero counts. Update the title, summary, tables, examples and sources in both languages together. Identify historical examples by their original sample.
3. Have another reader reconstruct the sets from the dossiers without using the published totals. Resolve differences against the cited lines.
4. Check each edition independently. Open links and anchors, inspect cited lines and render tables. Compare section order, IDs, modes, evidence labels, test status, limits and arithmetic across languages. Run `git diff --check` and inspect new files too.

**Sources:** [English report:5–17](approach-comparison.md), [Russian report:5–17](approach-comparison.ru.md), [questions:59](analysis-questions.md).
