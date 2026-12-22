# dirac/pg-raft: brief answers to the key questions

English | [Русский](analysis-brief.ru.md)

Short answers to the seven [Analysis Questions](../analysis-questions.md). The first six summarize the 2026-12-21 research at revision `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Each answer links to evidence and limits.

## 1. How are the Raft log and PostgreSQL WAL models reconciled?

**The external Raft daemon keeps a separate ledger of WAL operations and byte copies; it materializes the committed prefix as WAL whose delivery to the local PG standby is gated by the daemon's sender.** On the primary, `fsync` mode holds WAL flush completion until Raft commit/apply, while `sync_rep` moves the wait to the COMMIT path; SQL is already executing. Raft apply creates the WAL representation, whereas PG redo separately applies it to pages.

**Limit:** ledger sync flags default to off, so ACK does not establish majority disk sync; full PGDATA repair after rejecting a suffix is not proven.

Details: [barrier mechanism](commit-barrier-analysis.md#question-1), [logs and positions](commit-barrier-analysis.md#2-positions-what-actually-advances).

## 2. How is client operation handled when the primary changes?

**The TCP proxy's main port routes new connections to the single node reporting `serving`; when the primary changes, connections from this port to the former node close.** With no ready primary, a new connection waits up to `failover_window` (30 s by default). Sessions and open transactions are not migrated; the client reconnects. A lost COMMIT reply leaves an unknown outcome; SQL retries are not deduplicated.

**Evidence and limit:** actual libpq confirmed disconnection without SQLSTATE and successful reconnection with a new session. Other drivers and a lost COMMIT reply were not separately exercised.

Details: [routing, timeouts and session state](architecture-analysis.md#client-failover), [results](experiments/lifecycle/README.md).

## 3. How does a new node obtain initial state and catch up?

**The node restores a physical backup from `DirBackupStore`, then catches up on WAL through its local sender.** Cross-machine access to the filesystem store is supplied externally. InstallSnapshot carries the ledger, not PGDATA; a separate restore is aligned with the log by checking coverage of the backup End-LSN segment. `needs_backup` blocks self-election, but not voting/replication.

**Evidence and limit:** backup/restore and a wiped member returning through InstallSnapshot were executed. This is the same ID, not a new member; interrupted installation, power loss and incompatible backup history were not checked.

Details: [copy source, coordinates and catch-up](architecture-analysis.md#initial-state), [backup and snapshot](project-overview.md#backup-snapshot-and-log-compaction).

## 4. How is live cluster membership changed safely?

**This revision has fixed membership: `config.servers` sets IDs, peers and the quorum denominator at startup. No protocol safely adds/removes voting members online.** Stopping a node does not reduce the quorum; `needs_backup` does not make it a learner. Restoring the same ID and leader `stepdown()` do not change membership.

**Limit:** this is an implementation limitation; TOML edits and rolling restarts have not been established as a safe substitute for a reconfiguration protocol.

Details: [fixed membership, voting and leadership transfer](architecture-analysis.md#membership).

## 5. Who implements replication, and is built-in PostgreSQL replication used?

**The design is hybrid: custom Raft transfers WAL between machines, while the local PG standby receives it from its daemon's C++ server through the native physical replication protocol and walreceiver.** Raft acknowledgements do not wait for PG replay. FUSE + `sync_rep` additionally uses the native PG walsender/SyncRep with a synthetic receiver, `SyncAcker`; hooks + `sync_rep` replaces that wait with a request to the daemon, and logical replication is not used in the described path.

**Limit:** synthetic `apply` feedback does not establish redo on another PG node; COMMIT waiting and log transport are distinct mechanisms.

Details: [node and local connection diagram](project-overview.md#local-standby-source), [four replication stages](commit-barrier-analysis.md#replication-mechanism).

## 6. What exactly is stored and replicated in the Raft log?

**Raft agrees on physical WAL bytes and WAL operations; client SQL statements are not replicated.** PostgreSQL executes SQL on the primary. The daemon captures the resulting WAL and stores ledger records with a Raft index/term, a `WalCommand` and, where needed, a copy of a WAL byte range. `WriteOp`/`FlushOp` specify an `offset/size` range within the identified segment; `TimelineOp` carries timeline history, while internal entries may have no WAL payload. This replicates data, not just control state.

**Granularity and apply:** one Raft entry need not match a WAL record or SQL transaction; a range may contain several WAL records or part of one. Raft apply materializes committed bytes in `raft/wal` and updates the daemon's state. The PG standby receives the permitted prefix through the local sender and separately performs physical redo; the original SQL is not re-executed.

Details: [exact log unit and application](architecture-analysis.md#6-exact-log-unit-and-application), [logs and positions](commit-barrier-analysis.md#2-positions-what-actually-advances). Code: [WAL operations](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L8-L104), [ledger entry contents](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.h#L111-L122), [Raft apply](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1274).

## 7. How do users set up, migrate and verify replication?

Initialize one shared backup store, start three nodes and connect through the proxy. Check the committed order on a fixed standby after replay. No verified procedure adopts existing PGDATA. The proposed offline copy changes the endpoint but keeps the order SQL. After a disconnect, resolve uncertain commits before retrying.

[Setup, migration and warehouse checks](adoption.md).
