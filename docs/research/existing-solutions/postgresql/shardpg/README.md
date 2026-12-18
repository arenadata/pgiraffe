# xinrongpeng14-web/shardpg

**Deep recheck, 2026-12-18:** Source traces now cover RDL/physical ACK boundaries, prepared verdict ordering, maintenance FULL/FPI/CLOG/MVCC/END baselines and receipt-before-hardstate-before-ACTIVE learner admission. These are selected source-established mechanisms; end-to-end failure/concurrency and complete distributed SQL coverage remain partial.

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-18; [`4f4e5453497d6eed1a7fa5944cda488f1e6429fa`](https://github.com/xinrongpeng14-web/shardpg/tree/4f4e5453497d6eed1a7fa5944cda488f1e6429fa). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/xinrongpeng14-web--shardpg`. No upstream files changed.

## Finding and scope

PG16/Citus multi-group fork/extension experiment, not full-cluster vanilla WAL Raft. Group 0 manages control state; data groups associate partition WAL with consensus descriptors. The inspected branch contains substantially more than the older README body and historical P6 audit describe. In particular, current code includes a durable membership machine; the old claim “no joint consensus” cannot be applied to this revision unchanged.

```text
patched PG WAL capture -> partition physical stream (ParWAL)
                      <-> identity-bound RDL descriptors / ingress evidence
                          -> per-group Raft commitment -> physical/application effects
control group 0 -> routing/membership; transaction verdicts -> shard state
```

## Logs, durability and Raft

RDL is an independent event log, not a renaming of native `pg_wal`. Its API distinguishes Raft entries from physical ingress evidence. The latter does not advance log index or commitment; it binds a local incarnation and physical PLSN to bytes before adoption/reconciliation. This is a concrete response to the two-store crash gap. [pg-raft-src/include/raft_durable_log.h](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L114)

`write_event` writes header/payload and calls fdatasync before publishing the offset. `rdl_commit` persists a separate commitment event. Hardstate uses a temporary file, file sync, rename and directory sync. Failure handling can poison a journal rather than classify an uncertain write as absent. [pg-raft-src/src/raft_durable_log.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4162-L4225)

The vote freshness helper compares final term first, then index. Election persists its new term/self-vote before requesting peer votes, and rechecks the effective membership before accepting a win. Commit candidates come from membership-aware peer progress and must have the current term. Follower commitment is capped at the last entry matched by this request, not the unrelated local tip. These are source findings corresponding to Figure 2 and §5.4; they are not an end-to-end safety proof. [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5034-L5046) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L18420-L18510) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16031) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20558)

## Native PostgreSQL boundary

The project adds WAL insert and buffer/recovery hooks and custom partition storage/replay. It uses PG workers, libpq RPCs, SPI projections and transaction callbacks, while introducing shard transaction/visibility state. Do not equate shard-primary switching with native whole-instance promotion.

`PartWALXactCallback` runs pre-commit/pre-prepare work. Partition flush replicates data before emitting/replicating the transaction marker. The reviewed code intentionally avoids publishing a committed marker for work whose quorum attempt failed. Local native commit and distributed shard verdict are separate decisions. [pg-partdist-src/src/pg_partdist.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L85-L215) [pg-partdist-src/src/wal/partwal_sync.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2540-L2607)

SQL metadata is a projection: follower ACKs are intended to rely on durable RDL plus matching physical ParWAL rather than wait for a SQL-table update. The apply code itself records why an RPC transaction rollback and shared-memory applied progress can diverge. Trace actual rebuild/reconciliation paths before treating `last_applied` as durable SQL completion. [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20558) [pg-raft-src/src/raft_apply.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_apply.c#L328-L415)

## Membership, recovery and client limits

The current membership module counts old and new majorities independently and separates effective appended configuration from committed configuration. The inspected administrative capability helper enables changes for control group 0; data-group physical admission and retirement are separate work. The presence of a joint arithmetic helper alone is not proof of complete live data-group reconfiguration. [pg-raft-src/src/raft_membership.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L291-L308) [pg-raft-src/src/raft_membership.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838)

Identity-bound RDL, unresolved ingress/conflict fences, snapshots and physical baselines jointly govern repair. An RDL snapshot alone does not establish that relation files match it. Native `pg_rewind` is not a substitute for shard-level physical repair. Validate installation, incarnation preservation and replay before read/vote admission. [pg-raft-src/include/raft_durable_log.h](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L114)

No transparent client transaction migration or SQL exactly-once retry guarantee was established in this focused path review. Prepared verdict and baseline/admission ordering are source traced; concurrent recovery, DDL, child XIDs and reads after switching still need integration tests. Historical issue lists are author reports; some mechanisms have since changed.

## Executed checks and open work

Executed locally on the pinned checkout:
- `python3 pg-raft-src/test/test_membership_machine.py`: 1 test passed; compiles the C membership module and checks append/commit/truncate plus quorum arithmetic.
- `TEST_TMPDIR=<external run directory> python3 pg-raft-src/test/test_raft_durable_log.py`: 2 tests passed; isolated event-log recovery, locking, injected I/O failures and recovered-view reuse.

Logs are retained under the external run directory as `shardpg-membership-test.log` and `shardpg-rdl-test.log`. These are rerun upstream module tests, not cluster tests, actual power-loss tests or a verification of the full 40,833-line consensus translation unit. No PG/Citus build or container was started; supplied binaries/data were excluded from checkout.

For PGiraffe, the trace distinguishes descriptor identity, physical bytes, transaction verdict and SQL projection progress. Normal/error/restart source ordering is established in the named paths; next checks are actual interrupted baseline/admission, prepared-outcome delivery, idle failover and transport/fork/concurrency fault tests. This remains a partial architecture review.

## Source/license boundary

- `xinrongpeng14-web/shardpg`: public source; license evidence: no root license file identified; permission/terms not established.
