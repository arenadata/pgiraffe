# justusepostgres/pg_broker: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `ea01126292720fd5376f5f1e67f2547c74613f37`. Scope: source trace, not product certification.

The optional broker-cluster Rust crate implements OpenRaft 0.9.25 log-storage callbacks over extension SQL. The gateway manifest does not link this crate; no complete Raft::new transport/FSM runtime is established. Application and snapshot modules explicitly describe their incomplete trait/runtime status. This is a local storage/application adapter, not deployed PostgreSQL consensus.

`VoteStorage::claim` creates a durable writer epoch while preserving vote state. Every operation opens a PG transaction, forces synchronous_commit=on, checks writable/fsync/full_page_writes, applies a statement/lock timeout, disables statement timeout before COMMIT, and waits for confirmation. A cancellation or unknown COMMIT discards the pool connection via Unconfirmed; only confirmed completion returns it to the pool. Owner epochs serialize local adapter ownership and fence stale handles, not remote leaders or a paused process with a different PG database. save_vote validates OpenRaft partial ordering and a SQL revision CAS; journal handles share the owner. Append collects one transaction's entries and reports LogFlushed only after confirmed completion. Storage errors propagate instead of creating an ACK.

SQL `broker_raft_partition_apply` locks the owner, requires consecutive index, checks a locally stored committed boundary and exact LogId, then reads the actual journal payload. Blank, membership and constrained broker append are different cases. Append checks expected offset/topic identity and uses replicated appended_at_ms rather than follower wall time. Effect, membership, saved result and applied marker commit in one PG transaction. Retrying the latest applied ID returns its result after owner validation; this is bounded replay, not arbitrary request-ID dedup for all historical SQL. The durable committed boundary is supplied by the missing runtime; a trusted local SQL call marking committed does not prove a distributed quorum.

The 0.1.15 migration wraps the earlier apply function with transaction-scoped private authorization and guards bound partitions against out-of-band mutations. Read the migration chain rather than treating 0.1.12 as the current complete interface. Control defaults to SQL0.2.0. Superuser remains trusted. Purge guards refuse deleting unapplied entries. Snapshot capture stages local data and publishes synced files, but no RaftSnapshotBuilder/install implementation connects those artifacts to learner admission and remote FSM replacement.

Crash before SQL COMMIT rolls back both record and cursor. Crash after successful COMMIT but before adapter reply leaves an unknown caller outcome; owner claim and replay of the exact latest LogId can recover the saved result. A new arbitrary SQL request is not automatically equivalent. No native PG replication, promotion, physical rewind, ReadIndex-to-MVCC barrier or PG session migration follows from these tables. Existing author tests exercise rollback/replay/reopen, stale owners and failure not advancing marker; they were read, not rerun here.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Vote / writer epoch / revision | broker.raft_votes; VoteStorage handle cache | PG row lock/CAS; confirmed synchronous_commit transaction; old epoch fenced | Owner claim preserves vote; ambiguous COMMIT discards connection, not durable state |
| Entries / committed / purged boundary | broker Raft journal tables; JournalStorage | One confirmed PG transaction per operation; LogFlushed only afterward | SQL guards prevent committed-boundary regression/purge beyond applied; network quorum producer absent |
| Broker records / applied LogId / membership / result | Bound partition tables and broker.raft_partition_state | Exact next stored committed entry applied with effect/result/marker in one transaction | Abort rolls all back; latest exact-ID replay returns stored result; not full historical request dedup |
| Local snapshot capture / file | Snapshot SQL staging plus snapshot_file | Local capture and synced file publication | No RaftSnapshotBuilder/install or remote admission runtime; files do not install a new member |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| stable vote/log callback | confirmed PG transaction; errors propagate; LogFlushed afterward | established adapter path |
| effect/progress | SQL owner lock + stored committed LogId + atomic row/result/marker | established constrained apply |
| runtime quorum | no linked complete transport/FSM runtime | absent |
| snapshot install | local capture/file only; missing Raft trait/install | absent remote install |
| client retry | latest applied LogId result; no arbitrary SQL identity | partial |

Statuses apply to the stated paths, not product certification. Uninspected library behavior is not promoted to an established guarantee.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | Sequential API indexes, not record-end LSN. |
| Q3 | Protocol term separate from timeline; native promotion mapping absent. |
| Q4 | Specific stores and durable/volatile boundary traced above. |
| Q5 | API command/decision boundaries, not complete native WAL records. |
| Q6 | No native term-start WAL record; library/no-op evidence is separate. |
| Q7 | No dedicated native WAL consensus resource manager established. |
| Q8 | No term-to-native-WAL map supplied. |
| Q9 | Snapshot/config recovery limits above; no native checkpoint certificate. |
| Q10 | Prefix identity is protocol entry identity, not (term,endLSN). |
| Q11 | No native divergent-primary rewind policy in this path. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Data-complete install absent/unavailable as specified above. |
| Q16 | Constrained broker effect, membership, applied LogId and saved result commit in one PG transaction; network/FSM runtime absent. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [crates/cluster/src/votes.rs:15–45](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L15-L45)
- [crates/cluster/src/votes.rs:160–190](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L160-L190)
- [crates/cluster/src/storage.rs:63–140](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/storage.rs#L63-L140)
- [crates/cluster/src/application.rs:193–205](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs#L193-L205)
- [crates/extension/sql/pg_broker--0.1.11--0.1.12.sql:40–100](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.11--0.1.12.sql#L40-L100)
- [crates/extension/sql/pg_broker--0.1.14--0.1.15.sql:82–95](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.14--0.1.15.sql#L82-L95)
- [crates/cluster/src/snapshot.rs:1–50](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot.rs#L1-L50)
- [crates/cluster/src/snapshot_file.rs:83–101](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot_file.rs#L83-L101)
- [tests/test_raft_apply.py:35–95](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/tests/test_raft_apply.py#L35-L95)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| apply SQL → transaction abort | record/result/applied changes uncommitted | PG rolls back all in one transaction |
| COMMIT durable → reply lost | record/result/applied stored; caller unknown | discard connection; latest exact LogId replay recovers result |
| new owner claim → old handle write | writer epoch changed; vote preserved | owner row check fences old handle transaction |

## Two-sided local transaction evidence

The transaction boundary is implemented by `votes::operation`: `transaction()` → local durability/settings checks → query → disable statement timeout → timed `tx.commit()`; only confirmed completion takes the object out of `Unconfirmed`. SQL0.1.15 wraps the existing implementation copied to private `raft_partition_apply_inner`, installs a current-xid authorization row, calls the inner function and deletes the row. The inner0.1.12 body reads stored journal payload and updates effect/result/applied state inside that same caller transaction. This supports the constrained local atomicity claim; it is not evidence that the missing runtime produced a real quorum certificate. [transaction/guard](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L15-L45), [authorization/triggers](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.14--0.1.15.sql#L1-L53), [wrapper/private body](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.14--0.1.15.sql#L74-L115), [effect/result/applied body](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.11--0.1.12.sql#L40-L101).
