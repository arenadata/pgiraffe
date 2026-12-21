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

**Cost and applicability.** Waiting for quorum in WAL flush delays dependent operations; the cost needs measurement. Persisting the acknowledged prefix to stable storage requires `leader_sync=true` and `follower_sync=true`. In `sync_rep` mode, local flush may complete before Raft commit, so the described dependency does not make page writes wait for quorum. The page-write protection claim is established for native `FlushBuffer`; other paths that modify PGDATA have not been fully audited.

**Evidence:** [conceptual model and barrier conditions](commit-barrier-analysis.md#question-1), [waiting in `async_fsync`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204), [WAL-before-data in `FlushBuffer`](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4341-L4397).

## ❓ Agreeing on WAL and repairing PGDATA are separate responsibilities

**Mechanism.** On leadership loss, Dirac fences further acknowledgements through the tracker and forcibly stops PG. The ordinary rejoin path retains the former primary's PGDATA: `restart_as_standby()` rebuilds `pg_wal` from committed `raft/wal`, writes the standby configuration and starts PostgreSQL. **`rebuild_pg_wal()` repairs only the log: it does not undo the discarded suffix's physical effects on tables, indexes or transaction status.** [Leadership loss][repair-fence], [rejoin][repair-rejoin], [rebuild][repair-wal].

**Mode distinction.** With WAL flush interception active:

| Mode | Relationship between consensus and data writes |
| --- | --- |
| `fsync` | WAL flush waits for Raft commit. Native `FlushBuffer → XLogFlush(pageLSN)` holds back an ordinary permanent page write until its covering WAL is committed. This prevents divergence rather than repairing pages; other paths that modify PGDATA have not been fully audited. |
| `sync_rep` | WAL flush may complete after a local ledger append, before Raft commit. Waiting moves to the SQL `COMMIT` path; ordinary pages may already be written to PGDATA before quorum. |

In PostgreSQL's native synchronous commit path, the order is `XLogFlush → TransactionIdCommitTree → SyncRepWaitForLSN`: by the time the wait begins, the XID is marked committed in `pg_xact` memory, although the transaction remains in ProcArray and holds locks. Restricting visibility does not prevent modified pages from being written to files. The authors justify omitting `pg_rewind` by relying on flush waiting for quorum; **that premise does not hold for `sync_rep`**. [Tracker][repair-tracker], [commit ordering][repair-commit], [authors' rationale][repair-rationale].

**Where PGDATA is actually replaced.** `PgInstance::restore()` removes the data directory's contents and copies a backup. Restore is triggered separately: for example, by InstallSnapshot/`needs_backup`, a missing initial database or required redo WAL, or a failed start after demotion. An ordinary conflicting-suffix repair through AppendEntries does not itself trigger this restore. [Data replacement][repair-restore], [startup conditions][repair-start], [rejoin conditions][repair-rejoin], [fallback][repair-fallback], [AppendEntries and InstallSnapshot][repair-peer].

**Why redo alone is insufficient evidence.** Native redo is not a general undo mechanism for discarded history. Ordinary record application may skip a page with `pageLSN >= record.EndRecPtr`; a full-page image can restore a particular page but does not guarantee repair of all divergent PGDATA. Successful `wait_ready()` checks that this PG instance accepts connections, not that its data matches the committed history. [Redo][repair-redo], [readiness check][repair-ready].

**Takeaway for PGiraffe.** For each significant path that changes physical state, establish either prevention of writes containing uncommitted suffix effects or removal of those effects when rejoining the chosen history. Once such effects have been written, rebuilding WAL alone is insufficient. The concern is specifically a suffix that Raft may discard: changes from an unfinished SQL transaction whose WAL is already Raft-committed do not by themselves require this repair.

**Verification status.** The earlier [probe with a held commit hook](experiments/commit-barrier/native-results.json) confirmed a heap-file write through checkpoint during the wait. A controllable endpoint replaced Raft; this checks the PG mechanism, not corruption in a complete cluster. No general repair of already-written discarded-suffix effects was found in the inspected path; correctness of this rejoin in `sync_rep` remains unverified. The full Figure 8 scenario and an audit of all PGDATA write paths have not been completed. [Detailed analysis](commit-barrier-analysis.md), [experiment plan](experiments.md).

## 🚫 Keep routing and retry guarantees separate

**Proposal.** Reuse the distinction between an elected leader and a server ready for SQL. Do not treat TCP rerouting as session recovery or exactly-once execution. A fresh connection cannot answer whether the last COMMIT succeeded. Publish separate guarantees for readiness, session loss and transaction outcome. [Observed session loss and proposed retry contract](user-experience.md), [lost-reply experiment plan](experiments.md#planned-client-check-lost-commit-reply).

**Comparison boundaries.** The [original study's comparison](../../dirac-pg-raft.md#comparison-with-the-three-physical-replication-references) distinguishes Dirac from three physical replication references:

- [BiHA vendor documentation](../../biha.md#3-three-different-thresholds) separates election, write availability and native synchronous replication. Use those distinct checks as a comparison baseline. Dirac agrees on data-bearing ledger entries.
- [Neon source study](../../neon.md#1-wal-and-durability) describes a Paxos-derived WAL consensus service outside SQL compute. Dirac must also explain [repair of persistent local PostgreSQL pages](../../neon.md#7-what-changes-with-local-postgresql-data-files).
- [Open PolarDB X-Paxos source study](../../polardb.md#3-sql-visibility-and-page-writes) traces consensus enforcement in server paths. Use it as a Paxos-derived comparison for page writes when Dirac moves the wait to COMMIT.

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
