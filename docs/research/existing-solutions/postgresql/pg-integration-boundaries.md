# Native PostgreSQL boundaries in a consensus integration

English | [Русский](pg-integration-boundaries.ru.md)

**Substantive recheck2026-12-18:** [depth assessment and corrections](architecture-recheck.md), [all 58 dossiers](architecture-recheck-matrix.md). Useful selected architecture paths; full lifecycle and all available source are not uniformly closed.

**Deep update 2026-12-18:** [root problems](integration-problems.md), [current per-project coverage](deep-coverage.md). Native source ordering below is retained; integration table reflects new evidence.

Source recheck, 2026-12-17. This corrects an overgeneralization in the first source pass: **physical application, durable local commit, MVCC visibility and a successful client reply are different events**. See the [corpus quality review](quality-review.md).

## Normal synchronous COMMIT on the primary

For an ordinary WAL-logged transaction, the inspected PostgreSQL 16 path is:

```text
SQL execution / changes to shared pages / WAL generation
 -> commit WAL record -> local WAL flush -> pg_xact commit status
 -> SyncRepWaitForLSN, when configured and required
 -> RecordTransactionCommit returns
 -> ProcArrayEndTransaction -> release locks -> normal COMMIT response
```

`RecordTransactionCommit` explicitly says that the transaction is still running in ProcArray and holds locks during the synchronous wait. `CommitTransaction` removes it afterwards. Thus **pg_xact being marked committed does not by itself mean that ordinary new MVCC snapshots already see those tuples while the backend is waiting**. SQL execution before agreement cannot be substituted for an argument about publication. [Wait ordering](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/access/transam/xact.c#L1458-L1515), [ProcArray ordering](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/access/transam/xact.c#L2261-L2291).

This is a trace of the normal commit branch, not every transaction or every PostgreSQL version. Prepared transactions, parallel/subtransactions, nontransactional operations and external effects need their own paths.

## Why this still is not the Raft apply rule

| Boundary | What native synchronous replication establishes | What remains for a consensus integration |
| --- | --- | --- |
| Normal primary visibility | A required synchronous wait precedes ProcArray removal. | Connect that ACK to the chosen history and membership; enforce settings and authority. |
| Cancellation and settings | The wait can be skipped or cancelled; cancellation does not roll back an already local commit. | Define fail-closed behavior, unknown outcomes and whether publication may continue without the intended certificate. |
| Durable pages and restart | Execution changes pages before waiting; locally flushed commit WAL can survive even if the required remote ACK never arrived. | Recovery/rejoin must select the authoritative history and repair divergent data. ProcArray is volatile and cannot be the recovery certificate. |
| Physical standby | Receiving/flushing/replaying WAL are distinct positions; a standby can replay a commit record before the primary obtains its full configured ACK set. | Gate the relevant replay/publication or prove that serving/selection/fencing rules make this safe. |
| Client reply | Successful normal COMMIT waits for the configured sync condition. | Specify loss policy, eligibility after failover, session behavior and retry deduplication separately. |

The cancellation branches explicitly warn that the transaction committed locally but might not have reached the standby; they leave the wait rather than undoing the transaction. Sync settings also have fast-exit paths. [Settings](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/replication/syncrep.c#L149-L178), [cancellation](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/replication/syncrep.c#L245-L283).

Consequently, a useful design question is **which existing PostgreSQL boundary can enforce each required guarantee, and which extra durable certificate or gate is needed**. Counting “two versus three heads” alone cannot answer it. Primary execution is concurrent and speculative; it is not standby redo with a single apply cursor. Raft `commitIndex` is each server's knowledge of the committed prefix and can lag on followers; it is not a synchronously identical variable on every node.

## Concrete integration mechanisms established in this corpus

| Implementation | Native functionality reused or changed | Established agreement/PG connection | Current evidence boundary |
|---|---|---|---|
| [dirac](dirac-pg-raft/architecture-analysis.md) | FUSE or patched WAL/commit hooks; native standby redo | Both fsync/sync_rep modes, sync flags and committed-WAL materialization traced; ledger install restart validated in source | Physical page repair and PGDATA restore durability require fault tests |
| [Neon](neon-safekeepers/architecture-analysis.md) | Modified compute, native SyncRep and walsender feedback | Quorum commitLsn feedback; acceptor restart syncfs, term/history and staged bootstrap traced | Compute/pageserver publication and complete membership/retention lifecycle partial |
| [PolarDB X-Paxos](polardb-x-paxos/architecture-analysis.md) | Core XLogFlush, walreceiver, startup/promotion | Normal physical-flush→descriptor ACK and core wait/recovery traced | Term/vote metadata lacks fsync; special append/membership/baseline branches partial |
| [ShardPG](shardpg/architecture-analysis.md) | PartWAL/buffer/transaction hooks, custom redo, SPI projections | Durable data/descriptor ACK, native prepared verdicts and baseline producer/replay/admission source paths traced | Full patched-PG crash/concurrency/transport/fork coverage remains incomplete |
| [ProtectDB](protectdb/architecture-analysis.md) | Modified BCDB/PG executor | Committed batches enter executor; safe-ledger intent/claim/finalize call sites traced | Required ledger source/header absent in pin; atomicity/build and complete snapshots cannot be certified |
| [Orochi](orochi-db/architecture-analysis.md) | Optional extension worker, native prepared participants | Intended decision path mapped, including fail-open wait/error behavior | Worker-local pointer is unavailable to backend submit/peer RPC; no connected end-to-end decision consensus established |
| HA control planes | Native streaming/SyncRep settings, promote/stop/rewind/basebackup | Project-specific quorum transitions, eligibility and fence actions traced | Control authority, acknowledged data and SQL publication require a joint proof; direct-session/host-pause tests incomplete |
| PG-backed Raft stores | Native SQL transactions/WAL | Actual adapter callback/effect/progress boundaries distinguished per implementation | Working adapter is not full Raft runtime; broken adapters and missing snapshot/install paths explicit |

Each linked dossier supplies pinned paths and its verification limits. These are integration findings, not claims that the whole implementation is correct. Native commit/syncrep, exact Neon PG16 adapter sources and the separate heap_modify_tuple API check are pinned in [dependency evidence](review-dependency-sources.json); individual downloads are not additional full repository checkouts.

**Executed baseline:** [PG17.6 primary/standby visibility, cancellation and local crash recovery](experiments/native-syncrep-boundaries.md).
