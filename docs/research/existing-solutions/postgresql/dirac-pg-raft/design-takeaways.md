# Architectural takeaways for PGiraffe

English | [Русский](design-takeaways.ru.md)

Useful ideas, limitations and open questions for designing PGiraffe, drawn from the [dirac/pg-raft](README.md) review. Basis: inspected revision `c7e4fd01ad32cf56181e77d43352d74adfb33aef`.

## Entry format

| Category | What to record |
| --- | --- |
| 💡 Useful idea | A mechanism worth considering |
| ⚠️ Cost or risk | Maintenance, performance or recovery difficulties |
| 🚫 Unsuitable for us | A solution conflicting with a specific PGiraffe requirement; state the reason |
| ❓ Needs verification | A hypothesis, applicability claim or guarantee with insufficient evidence |

Each entry: **mechanism → benefit or problem for us → applicability → evidence**. Link to a detailed analysis, source or experiment result. Keep this format consistent across all reviewed projects.

## 💡 Hybrid replication: Raft delivery, native PostgreSQL receiving and replay

**Mechanism.** **Raft daemons deliver and agree on WAL between nodes; PostgreSQL receives and replays it locally through native mechanisms.** PG on a Raft follower is configured as a physical standby. Its walreceiver gets WAL from its own local `pg_raft_node` C++ replication server, which serves the permitted committed prefix. Walreceiver stores WAL in `pg_wal`; a separate startup/recovery process applies it through redo.

```text
Between nodes:  pg_raft_node ── Raft / WAL payload ──► pg_raft_node
Within a node:  local C++ sender → PG walreceiver → pg_wal → startup/recovery (redo)
```

**Benefit.** The hybrid reuses PostgreSQL's existing WAL receiving and physical replay mechanisms. The Raft commit barrier precedes the standby's input WAL stream: the daemon gates delivery while PG redo works natively, without checking quorum itself.

**Cost and applicability.** The design retains PG primary/standby roles and native physical WAL receiving. Our [product principles, §4](../../../../project-principles.md) rule out building the cluster on native PG replication; reuse of individual local mechanisms remains to be determined. Applying this approach to PGiraffe requires a separate architectural decision.

**Terminology.** A physical standby does not by itself imply synchronous replication. Dirac's Raft ACK does not wait for its PG redo; native SyncRep on the primary is a separate mechanism used in FUSE + `sync_rep`.

**Evidence:** [node and local connection diagram](project-overview.md#local-standby-source), [four replication stages](commit-barrier-analysis.md#replication-mechanism).

## 💡 Control PostgreSQL's existing progress points

**Mechanism.** **The external Raft layer controls PostgreSQL's existing progress points.** On the primary, with `commit_wait=fsync`, Dirac intercepts WAL flush through FUSE or WAL hooks and allows it to complete successfully only after Raft commits the corresponding prefix. SQL executes and modifies pages in memory before consensus.

**Benefit.** The native WAL-before-data rule requires an `XLogFlush(pageLSN)` before an ordinary modified permanent page can be written. An ordinary synchronous SQL `COMMIT` also waits for its commit record to be flushed. Holding WAL flush until consensus holds back the PG actions that depend on it. The useful approach for PGiraffe is to **integrate the consensus boundary into existing core dependencies**, choosing the point where Raft authorizes further progress.

**Cost and applicability.** Waiting for quorum in WAL flush delays dependent operations; the cost needs measurement. Persisting the acknowledged prefix to stable storage requires `leader_sync=true` and `follower_sync=true`. In `sync_rep` mode, local flush may complete before Raft commit, so the described dependency does not make page writes wait for quorum. The page-write protection claim is established for native `FlushBuffer`; bulk/new-storage paths can write pages without a mandatory preceding `XLogFlush`. This does not prove visible divergence, but the general prohibition on PGDATA writes before quorum does not follow. [Source boundaries](source-verification.md#pg-paths).

**Evidence:** [conceptual model and barrier conditions](commit-barrier-analysis.md#question-1), [waiting in `async_fsync`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204), [WAL-before-data in `FlushBuffer`](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4341-L4397).

## 💡 Separate the consensus log from PostgreSQL's working WAL

**Mechanism.** Dirac stores WAL operations and **independent copies of proposed WAL bytes** in its own ledger. `Ledger::append()` copies the payload into the serialized record and a separate buffer for use in memory, then writes the ledger record. After append, these copies do not change with PostgreSQL's original working WAL. Inter-node replication reads ledger records. [Copying][log-copy], [payload encoding][log-encode], [AppendEntries][log-transport].

| Representation | Role |
| --- | --- |
| `raft/ledger` | The retained portion of the Raft log: index/term, WAL operations and payload. It may also contain an uncommitted suffix; a record's presence does not establish Raft commit. |
| `raft/wal` | PG-compatible segments and timeline history. Materialized during Raft apply after commit; used by the local sender and working-WAL rebuild. During restore, a missing prefix may also come from a backup. |
| `pg/pg_wal` | PG's working WAL files: generated by the primary and populated through walreceiver on a standby. The primary may have an uncommitted suffix. `data/pg_wal` connects here through FUSE or a symlink in hooks mode. |

These are representations of one WAL history with different roles. **Consensus determines finality, not the mere presence of bytes in a directory.** Raft apply materializes WAL; PG redo separately modifies pages. [Materialization][log-apply], [backup → WAL][log-restore], [PG connection](project-overview.md#local-standby-source).

**Benefit.** The separation preserves proposed payload independently of PG's subsequent activity, gives Raft its own replication format and lets it serve a committed WAL representation to PostgreSQL. The useful principle for PGiraffe is to define each copy's role, trust boundaries and recovery direction explicitly.

**Recovery dependencies.** Being derived does not make `raft/wal` an arbitrarily disposable cache. The Raft-layer checkpoint syncs modified WAL segments, then saves the applied position in `meta`. An ordinary restart accepts that position and resumes apply beyond it as subsequent entries are recognized as committed. Compaction removes old ledger records subject to the checkpoint and backup-related WAL retention; the retained ledger may be insufficient to recreate all prior `raft/wal`. Recovery relies on checkpointed WAL, metadata and available history; rebuilding the database from scratch requires a physical backup compatible with the committed history and the necessary WAL. Term/vote are stored separately. **Recovery must cover the complete, mutually consistent set of state.** [Checkpoint][log-checkpoint], [restart][log-start], [compaction][log-compaction], [state files][log-state-files].

**Cost and applicability.** Payload is written to the ledger and then to `raft/wal`; PG's working WAL also exists. This adds copying, storage and I/O; the cost has not been measured. Copying and append do not establish stable storage: `leader_sync` and `follower_sync` default to off. This design is a candidate for comparing PGiraffe architectures; repairing already-modified PGDATA remains a separate responsibility. [Sync conditions](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L62).

**Evidence and limit.** In the saved [successful run](experiments/commit-barrier/component-results.json), `raft_ensemble_rematerialize_test` removes both `raft/wal` and `meta`, retains the ledger, and checks rematerialization. It uses `no_sync=true`, without PG; it does not establish recovery when only WAL is deleted with the checkpoint retained, after arbitrary compaction, or under power loss. [Scenario][log-rematerialize], [fixture settings][log-fixture].

## ❓ Agreeing on WAL and repairing PGDATA are separate responsibilities

**Mechanism.** On leadership loss, Dirac fences further acknowledgements through the tracker and forcibly stops PG. The ordinary rejoin path retains the former primary's PGDATA: `restart_as_standby()` rebuilds `pg_wal` from committed `raft/wal`, writes the standby configuration and starts PostgreSQL. **`rebuild_pg_wal()` repairs only the log: it does not undo the discarded suffix's physical effects on tables, indexes or transaction status.** [Leadership loss][repair-fence], [rejoin][repair-rejoin], [rebuild][repair-wal].

**Mode distinction.** With WAL flush interception active:

| Mode | Relationship between consensus and data writes |
| --- | --- |
| `fsync` | WAL flush waits for Raft commit. Native `FlushBuffer → XLogFlush(pageLSN)` holds back an ordinary permanent page write until its covering WAL is committed. This protects a particular path; it is neither page undo nor a general prohibition on PGDATA writes: bulk/new storage follows different rules. [PG paths](source-verification.md#pg-paths). |
| `sync_rep` | WAL flush may complete after a local ledger append, before Raft commit. Waiting moves to the SQL `COMMIT` path; ordinary pages may already be written to PGDATA before quorum. |

In PostgreSQL's native synchronous commit path, the order is `XLogFlush → TransactionIdCommitTree → SyncRepWaitForLSN`: by the time the wait begins, the XID is marked committed in `pg_xact` memory, although the transaction remains in ProcArray and holds locks. Restricting visibility does not prevent modified pages from being written to files. The authors justify omitting `pg_rewind` by relying on flush waiting for quorum; **that premise does not hold for `sync_rep`**. [Tracker][repair-tracker], [commit ordering][repair-commit], [authors' rationale][repair-rationale].

**Where PGDATA is actually replaced.** `PgInstance::restore()` removes the data directory's contents and copies a backup. Restore is triggered separately: for example, by InstallSnapshot/`needs_backup`, a missing initial database or required redo WAL, or a failed start after demotion. An ordinary conflicting-suffix repair through AppendEntries does not itself trigger this restore. [Data replacement][repair-restore], [startup conditions][repair-start], [rejoin conditions][repair-rejoin], [fallback][repair-fallback], [AppendEntries and InstallSnapshot][repair-peer].

**Why redo alone is insufficient evidence.** Native redo is not a general undo mechanism for discarded history. Ordinary record application may skip a page with `pageLSN >= record.EndRecPtr`; a full-page image can restore a particular page but does not guarantee repair of all divergent PGDATA. Successful `wait_ready()` checks that this PG instance accepts connections, not that its data matches the committed history. [Redo][repair-redo], [readiness check][repair-ready].

**Takeaway for PGiraffe.** For each significant path that changes physical state, establish either prevention of writes containing uncommitted suffix effects or removal of those effects when rejoining the chosen history. Once such effects have been written, rebuilding WAL alone is insufficient. The concern is specifically a suffix that Raft may discard: changes from an unfinished SQL transaction whose WAL is already Raft-committed do not by themselves require this repair.

**Verification status.** The earlier [probe with a held commit hook](experiments/commit-barrier/native-results.json) confirmed a heap-file write through checkpoint during the wait. A controllable endpoint replaced Raft; this checks the PG mechanism, not corruption in a complete cluster. No general repair of already-written discarded-suffix effects was found in the inspected path; correctness of this rejoin in `sync_rep` remains unverified. The full Figure 8 scenario and an audit of all PGDATA write paths have not been completed. [Detailed analysis](commit-barrier-analysis.md), [experiment plan](experiments.md).

[repair-fence]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[repair-rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[repair-wal]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L98-L193
[repair-tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[repair-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1502-L1567
[repair-rationale]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/node.md#L247-L256
[repair-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[repair-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L295
[repair-fallback]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[repair-peer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L984
[repair-redo]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogutils.c#L395-L450
[repair-ready]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L304-L338

[log-copy]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L917-L947
[log-encode]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L313-L340
[log-transport]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_peer_connection.cc#L71-L118
[log-apply]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1274
[log-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[log-checkpoint]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L410-L443
[log-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L77
[log-compaction]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1423
[log-state-files]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L17-L28
[log-rematerialize]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_rematerialize_test.cc#L24-L50
[log-fixture]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_test_common.h#L12-L34
