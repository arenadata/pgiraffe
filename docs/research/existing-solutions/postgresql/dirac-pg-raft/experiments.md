# Experiments: Figure 8 and the former primary's return

English | [Русский](experiments.ru.md)

**Status: plan, 2026-12-21. The experiments described here have not been executed.**

## Goal

Use a real PostgreSQL + Dirac cluster to check consistency after replacing an uncommitted history: **can the former primary return as a standby without retaining visible or structurally significant effects of the rejected history in PGDATA?** Check Raft ledger, working WAL and database state separately.

## First series: two WAL-hook experiments

| Experiment | Settings | Boundary under test |
| --- | --- | --- |
| 1. Hooks + fsync | `wal_capture=hook`, `commit_wait=fsync` | Request `F` holds WAL flush until Raft commit/apply; check whether the corresponding page writes are held |
| 2. Hooks + sync_rep | `wal_capture=hook`, `commit_wait=sync_rep` | Flush can return after local append; request `C` separately waits for Raft progress. Check persistence and repair of rejected-WAL effects |

Both experiments use the same PostgreSQL build with Dirac's patch and the `pg_raft_wal` module. **In hooks + `sync_rep`, a custom `sync_rep_wait_hook` implements waiting through request `C`; native PG walsender and `SyncAcker` are not used for this wait.**

### Why start with hooks

Explicit requests `F` and `C` are easier to correlate with Raft indexes, WAL LSNs and page writes. This series excludes the FUSE mount, file-handle behavior and sync-call delivery. It also excludes the additional native PG walsender → `SyncAcker` → replication-feedback chain. This lets us first investigate how the **quorum wait location** affects PGDATA and rejoin. [Four-mode details](commit-barrier-analysis.md#four-modes).

Five nodes S1–S5, each running PG and `pg_raft_node`. Versions, workload, `wal_capture=hook` and other settings stay identical. Use `leader_sync=true`, `follower_sync=true`, `synchronous_commit=on` for the baseline; record remaining WAL GUCs and PG/Dirac revisions. Change `commit_wait`; Dirac generates its associated wait settings. Control Raft message delivery and failures to reach the intended window.

### Next series: repeat on FUSE

After the initial pair, repeat the same scenario and both branches with **FUSE + `fsync`** and **FUSE + `sync_rep`**, fixing `wal_capture=fuse`. Keep the same verification criteria. This additionally checks the alternative WAL I/O path and, for `sync_rep`, native PG walsender/SyncRep with synthetic `SyncAcker`.

**First-series results apply to the patched PG hook integration. They do not automatically extend to FUSE.** This is a plan for the next series, not an already obtained confirmation for the other modes.

## Model to reproduce: Figure 8

![Figure 8: conflicting uncommitted entries and two branches after state c](diagrams/raft-figure-8.png)

Source: Diego Ongaro, John Ousterhout, *In Search of an Understandable Consensus Algorithm*, [Figure 8, p. 8; §5.4.2](../../../../../raft.pdf#page=8). The illustration was extracted from the PDF with its original caption. Numbers inside cells are **entry terms**; numbers above are **log indexes**, not SQL transaction numbers.

| Stage | Controlled state |
| --- | --- |
| (a) | S1 partially replicates a term-2 entry at index 2: S1/S2 have it, but Raft has not committed it |
| (b) | S1 crashes; S5 wins term-3 elections with votes from S3/S4/S5 and appends a conflicting entry |
| (c) | S5 crashes; S1 returns, wins term-4 elections and sends the old entry to S3. A majority now has it, but it is not committed; the current-term entry has not reached a majority |
| (d), replacement branch | S1 crashes in this window; S5 returns and wins new elections. Its term-3 entry replaces the uncommitted term-2 entry. Then return S1 as a standby |
| (e), control branch | Starting from (c), first let S1 commit the term-4 entry on a majority. The prefix becomes committed; S5 with its old log must not obtain majority votes |

Run **both branches, (c) → (d) and (c) → (e), in both first-series experiments**. Account for Dirac's automatic no-ops and PG promotion delayed until full leadership; record how actual terms/indexes map to the figure, WAL LSNs and the selected transaction's COMMIT record. Do not assume these coordinates map one to one.

## What to record and check

- At stage boundaries: term, ledger head, commit/apply indexes, PG role, WAL write/flush/replay LSNs, the COMMIT record and client replies.
- In the critical window: initiate dirty-buffer writes/checkpoint and determine whether they block or modified pages already reach data files. Record blocking as a result rather than allowing it to hang the entire experiment.
- After S1 returns: check the committed ledger/WAL history, rows, index consistency and transaction status. Acknowledged operations must survive; transactions with a demonstrably rejected COMMIT must not become visible. Missing a client reply alone does not establish rejection.
- Record the actual rejoin path: WAL rebuild alone or backup restore; check whether it removes rejected-history effects from PGDATA.

## Required conclusion

For each mode establish: **is persistence of rejected state prevented, is it repaired on rejoin, or does divergence remain?** Preserve the failure sequence, configuration, log trace, client outcomes and PGDATA checks. Success supports the tested scenarios; a violation requires reproducible divergence from committed history. This is separate from power-loss testing.

Basis: [COMMIT record before quorum](commit-barrier-analysis.md#commit-record-before-quorum), [PG role changes](architecture-analysis.md#pg-role-transitions). The [earlier lifecycle checks](experiments/lifecycle/README.md) do not execute this plan.
