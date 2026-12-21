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
| (a) | S1 first becomes a serving primary. It then generates the selected dirty page and WAL. S1/S2 have the selected term-2 entry at index 2, but Raft has not committed it. Observe page writes before S1 crashes. |
| (b) | S1 crashes; S5 wins term-3 elections with votes from S3/S4/S5 and appends a conflicting entry |
| (c) | S5 crashes; S1 returns, wins term-4 elections and sends the old entry to S3. A majority now has it, but it is not committed; the current-term entry has not reached a majority |
| (d), replacement branch | S1 crashes in this window; S5 returns and wins new elections. Its term-3 entry replaces the uncommitted term-2 entry. Then return S1 as a standby |
| (e), control branch | Starting from (c), first let S1 commit the term-4 entry on a majority. The prefix becomes committed; S5 with its old log must not obtain majority votes |

Run **both branches, (c) → (d) and (c) → (e), in both first-series experiments**. Account for Dirac's automatic no-ops and PG promotion delayed until full leadership; record how actual terms/indexes map to the figure, WAL LSNs and the selected transaction's COMMIT record. Do not assume these coordinates map one to one.

## What to record and check

- At stage boundaries: term, ledger head, commit/apply indexes, PG role, WAL write/flush/replay LSNs, the COMMIT record and client replies.
- In stage (a), while S1 still serves and the selected WAL has not reached quorum, initiate dirty-buffer writes or a checkpoint. Observe whether a flush blocks or the modified page reaches its data file. Use a time limit and record which boundary the operation reached before the first crash.
- In stage (c), check that S1, S2 and S3 have the old entry. Verify that S1's commit index is below that entry and that the term-4 entry has not reached a majority. Use ledger observations here. S1 cannot serve the original workload as primary in this window. [Term-start entry](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L613-L638), [leadership notification](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L995-L1017).
- At the final standby rejoin in branch (d), check the committed ledger/WAL history, rows, index consistency and transaction status. Acknowledged operations must survive; transactions with a demonstrably rejected COMMIT must not become visible. Missing a client reply alone does not establish rejection. In branch (e), verify the selected prefix commits and retains its expected database effects.
- Record the actual rejoin path: WAL rebuild alone or backup restore; check whether it removes rejected-history effects from PGDATA.

## Required conclusion

For each mode establish: **is persistence of rejected state prevented, is it repaired on rejoin, or does divergence remain?** Preserve the failure sequence, configuration, log trace, client outcomes and PGDATA checks. A run that does not reach the specified ledger split is inconclusive. Success supports the tested scenarios; a violation requires reproducible divergence from committed history. This is separate from power-loss testing.

Basis: [COMMIT record before quorum](commit-barrier-analysis.md#commit-record-before-quorum), [PG role changes](architecture-analysis.md#pg-role-transitions). The [earlier lifecycle checks](experiments/lifecycle/README.md) do not execute this plan.

## Planned client check: lost COMMIT reply

**Hypothesis.** The same client disconnect can follow either a committed operation or one that never sent COMMIT to PostgreSQL. Reconnecting through Dirac restores access. Retrying under the original request ID can restore the result without repeating the database change.

**Configuration.** Use Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`, patched PostgreSQL and libpq 18.7, three fixed members, the epoll proxy, `wal_capture=hook`, `commit_wait=fsync`, `leader_sync=true`, `follower_sync=true` and `synchronous_commit=on`. Use an isolated test cluster with a relay between the test client and the proxy main port. Use a loopback-only test endpoint with libpq `sslmode=disable gssencmode=disable` so the relay can read both directions. [Dirac passes TLS through unchanged](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L25-L33). See the libpq parameters for [TLS](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-CONNECT-SSLMODE) and [GSS encryption](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-CONNECT-GSSENCMODE).

1. Establish a baseline with a committed request that stores a unique request ID and increments a counter in the same SQL transaction. Send COMMIT as a separate [simple query](https://www.postgresql.org/docs/18/protocol-flow.html#PROTOCOL-FLOW-SIMPLE-QUERY). On the same connection, require the relay trace to show the frontend `Query` for COMMIT and the backend `CommandComplete` tagged `COMMIT`. Verify the client reply and counter. Use a fresh request ID for each next trial.
2. In trial A, let COMMIT reach PostgreSQL. After the relay records the complete COMMIT reply, close the client connection without forwarding the reply. In trial B, close the connection without forwarding COMMIT; close the upstream connection as well.
3. In each trial, use the [prior controlled handover](experiments/lifecycle/README.md#libpq-observation). Wait for a different node to serve and reconnect through the same endpoint. Before retrying, read the request ID and counter from the new primary. Retry with the same request ID, incrementing the counter only if the transaction claims a new ID.
4. Record the relay boundary, driver result and SQLSTATE if present, primary before and after the change, row and counter before and after retry, and recovery time to a successful SQL statement. After each trial, remove the relay fault and verify ordinary SQL and standby replay before the next run.

**Result criteria.** The client receives no COMMIT success in either trial. Before retry, trial A must show the request and one increment, and trial B must show neither. After retry, both must show exactly one increment for the request. A missing committed result, an unexpected effect from trial B or a repeated increment is a failure. Encrypted records or a TCP close alone do not establish the injection point. Missing protocol evidence, a leaked COMMIT reply or an unconfirmed role switch invalidates the run.

**Limits.** This tests controlled handover and database changes with an application-supplied request ID. It does not establish a general SQL retry or power-loss guarantee. The [earlier libpq run](experiments/lifecycle/README.md#libpq-observation) checked a transaction that never sent COMMIT and did not lose a successful reply.
