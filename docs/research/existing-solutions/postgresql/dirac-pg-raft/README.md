# dirac/pg-raft

[Brief dossier: short technical answers to all five key questions](analysis-brief.md).

[Start here: project purpose, programs and data path](project-overview.md).

[Architectural takeaways for PGiraffe: useful ideas, limitations and open questions](design-takeaways.md).

Usage models: [user experience](user-experience.md) and [deployment and administration experience](admin-experience.md).

[Experiment plan: Figure 8, fsync / sync_rep and the former primary’s return](experiments.md).

**Deep recheck, 2026-12-18:** The deep trace distinguishes fsync and sync_rep barriers and follows ledger install/restart plus needs_backup admission. Physical restore uses in-place rsync without explicit sync in that copy path; speculative-page repair and interrupted restore remain fault-test obligations.

**Five-question recheck, 2026-12-21:** [coverage and remaining checks](architecture-analysis.md#coverage-of-the-five-analysis-questions). Client failover, physical bootstrap and fixed membership were clarified; [six upstream cases and a libpq scenario](experiments/lifecycle/README.md) were executed.

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

[Commit-barrier and replication analysis](commit-barrier-analysis.md): [short answer to Question 1](commit-barrier-analysis.md#question-1), [answer to Question 5](commit-barrier-analysis.md#question-5), the quorum → WAL → PG permission chain, native PG18.7 callers and build/runtime evidence.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-18; [`c7e4fd01ad32cf56181e77d43352d74adfb33aef`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dirac--pg-raft`. No upstream files changed.

## Finding and scope

Direct physical-WAL integration with a custom C++ Raft engine. This is not SQL-command replication. One Raft entry describes a WAL operation and can carry a byte range, not necessarily one complete PostgreSQL record. The current storage is a ledger containing entry metadata and WAL payload; `raft/wal` is a derived, committed materialization. Do not equate its layout with PGiraffe's one-record/one-entry proposal.

```text
PostgreSQL pg_wal -> FUSE or patched WAL hooks -> NodeWalTracker
                  -> Raft ledger (index, term, operation, WAL bytes)
                  -> quorum -> materialize raft/wal -> local WAL sender
                                                    -> standby WAL receiver/redo
```

## Persistence and Raft rules

- `leader_sync=false` and `follower_sync=false` are defaults. They allow acknowledgements without a durable ledger flush; background sync is weaker than Figure 2's stable-storage requirement. For a durable-quorum comparison enable both. This is a configuration finding, not a measured loss. [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81)
- Term/vote use checked replacement files: write temporary file, fsync, rename and sync parent directory. `TermFile::vote` refuses a different vote in the same term and persists before updating memory. This storage is separate from replaceable WAL. [src/raft/ledger.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963)
- RequestVote compares `(lastTerm,lastIndex)` lexicographically. Election adds a current-term empty entry. This addresses §5.4.2 without first requiring PostgreSQL promotion to generate a term marker. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754)
- Append verifies the predecessor through the ledger adapter; with follower sync enabled it syncs before success. The leader counts its own `durable_idx`, requires the candidate commit entry's term to equal its leadership term, then applies in order. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L952) [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274)
- Membership is fixed by the configured server list. Safe online reconfiguration is absent from the inspected Raft/config paths; `needs_backup` does not exclude a member from voting. [Evidence](architecture-analysis.md#membership).

## PostgreSQL integration and visibility

`async_publish` batches pending byte ranges. In default `commit_wait="fsync"`, `async_fsync` completes only after the Raft handler succeeds. This places a network wait in PostgreSQL's WAL-flush path. The primary has already executed SQL and changed shared pages; it does not execute SQL from committed Raft entries. In `sync_rep` mode the flush callback can complete after local append and the SQL commit waits elsewhere. [src/node/node_wal_tracker.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204) [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81)

For FUSE plus `sync_rep`, a synthetic standby feeds committed progress into native synchronous replication. The author's config explicitly notes cancellation can expose a locally committed transaction before quorum. Hook mode adds a PG patch and an uninterruptible request-based commit wait, but a session using `synchronous_commit=local/off` can skip the patched call. Trace prepare/commit-prepared/abort-prepared and asynchronous settings before claiming coverage of every outcome. [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81) [src/pg_raft_wal/pg_raft_wal.c](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L284) [patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163)

Committed application writes WAL bytes before notifying the node. `Node::on_applied` advances local senders using the committed flush position. Thus consensus-replica receipt and PostgreSQL standby replay are different stages; this implementation can keep uncommitted payload out of an ordinary standby's input. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485)

## Promotion, repair, snapshots and clients

Promotion waits for the local standby to receive and flush through the selected WAL, installs committed history files, promotes and waits for the new history to commit. A checkpoint is attempted before declaring service; its failure is only logged. Leadership loss fences the tracker and kills PostgreSQL. Rejoin rebuilds `pg_wal` and restarts as standby, falling back to backup when needed. [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849)

**Unresolved repair obligation:** WAL reconstruction alone cannot erase divergent relation pages. In flush-gated mode, test whether every permanent write path is protected. In `sync_rep` mode, inject a checkpoint after the local flush returns but before quorum; kill, rejoin and verify actual rows, indexes and transaction status. The inspected restart path does not call `pg_rewind`; do not infer general physical undo from successful WAL replacement. This is a derived fault scenario, not an observed corruption. [src/node/node_wal_tracker.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849)

Snapshot transfer installs ledger state and cooperates with a separate physical backup/restore. Compaction is constrained by applied/checkpoint state; the Raft snapshot is not simply a PostgreSQL checkpoint. Verify interrupted image installation and preservation of local vote separately. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869) [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1310-L1385)

The proxy cuts existing main-port bridges on primary change. It does not migrate open SQL transactions or deduplicate arbitrary SQL retries. A lost commit reply remains an uncertain outcome. No request-bound SQL ReadIndex barrier was established in the inspected proxy/raft paths. [src/proxy/proxy.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L440-L457)

## Validation and relevance

The initial review was static. The subsequent commit-barrier review built PG18.7 and the C++ components: 56 component cases and the upstream three-node test in all four modes passed. Power-loss tests and complete speculative-PGDATA repair remain untested; the new report states the exact validation scope.

For PGiraffe: Q1–Q10 gain a concrete comparison with an operation/payload ledger and independent current-term no-op; Q11/Q14 require page-level rejoin evidence; Q15 gains backup-plus-log installation; Q16/Q17 gain separate receipt, commitment and physical replay. Next discriminating tests: durable flags versus majority power loss; cancellation/settings bypass; checkpoint before quorum in `sync_rep`; repeated promotion without the archive; stale-primary reads; interrupted snapshot install. Full protocol correctness remains unproven; dynamic membership is not implemented in this revision.

## Source/license boundary

- `dirac/pg-raft`: public source; license evidence: [LICENSE (MIT)](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/LICENSE).
