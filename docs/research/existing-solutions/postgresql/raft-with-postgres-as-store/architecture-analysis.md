# ArturMarekNowak/RaftWithPostgresAsStore: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `15c76f2c51959d05bceaa641acccdbff7d26c2b2`. Scope: source trace, not product certification.

ConfigureRaft builds HashiCorp Raft1.7.3 with one PostgresAccessor as LogStore, StableStore, FSM and SnapshotStore. Each service process reaches a local PostgreSQL database through GORM; the local database WAL is persistence for Raft tables, not consensus payload. Startup requests singleton BootstrapCluster and discards its future; NewRaft errors are logged without reliably stopping the following use. Bootstrapping is not a documented multi-member joining/rejoin protocol here.

The exact dependency contract exposes an active incompatibility: HashiCorp `requestVote` loads LastVoteTerm and LastVoteCand, then `persistVote` saves term and arbitrary candidate address bytes before granting. Adapter Set converts every byte slice to one uint64, losing all bytes after eight and panicking below eight. Get uses PutUint64 on an empty slice and panics for a stored value. Therefore candidate identity round-trip is broken on the actual vote path, not only a theoretical generic StableStore rule. SetUint64 also discards SQL errors and returns nil. The library treats nil as successful persistence; it cannot detect swallowed I/O failure.

StoreLogs propagates Create errors, but DeleteRange panics; a conflicting suffix replacement or compaction reaches an unimplemented path. FirstIndex/LastIndex treat zero RowsAffected as empty even when SQL failed, conflating error and no history. FSM Apply performs update/create without checking errors and returns nil; no atomic effect/applied record is written. GORM default transactions do not make those separate calls a complete Raft/FSM transaction. PG synchronous settings are not forced, unlike the pg_broker adapter.

Snapshot/Create/Open/Restore panic. Existing-state restore calls and periodic snapshot/compaction are therefore unsupported, independently of election safety. Crash after application write before callback completion has no durable result ledger. An upsert can reduce duplicates for this map operation but is not exactly-once arbitrary SQL. Direct reads simply query local rows without quorum/apply proof. Native PostgreSQL recovery preserves local tables under its configuration; it does not repair the adapter encoding, arbitrate leaders, or migrate client sessions.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| term / last-vote term / candidate | GORM StableLog rows via PostgresAccessor | SetUint64 ignores SQL errors; Set converts arbitrary bytes to uint64; Get writes into empty slice | Actual HashiCorp vote path can truncate/panic; successful local return not durable promise |
| Raft entries | GORM Log rows | StoreLogs propagates Create errors; First/Last can conflate SQL error with empty; DeleteRange panics | No implemented suffix deletion/compaction; native PG row recovery cannot fix adapter encoding |
| FSM key/value rows | GORM Fsm rows | Apply update/create ignores SQL errors; no effect/progress transaction | Upsert alone not exactly-once; no durable saved client outcome |
| Snapshots | Snapshot table metadata/List exists, Create/Open/Snapshot/Restore panic | No complete snapshot writer/reader or FSM restore | No implemented snapshot catch-up or database-state install |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| Figure2 vote | Set truncates candidate bytes; Get panic; errors swallowed | absent working contract |
| matching suffix | library DeleteRange invokes panic | absent |
| effect/progress | FSM ignores SQL error; no atomic ledger | absent |
| §7 snapshot | Create/Open/Restore/Snapshot panic | absent |
| §8 reads | GetValue local SQL without authority barrier | absent barrier |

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
| Q16 | Effect/progress coupling is explicit only where traced; ordinary MVCC is separate. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [setup/raft.go:13–40](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/setup/raft.go#L13-L40)
- [internal/database/postgres_accessor.go:49–113](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L49-L113)
- [internal/database/postgres_accessor.go:127–174](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L127-L174)
- [internal/database/postgres_accessor.go:176–215](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L176-L215)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Exact library contract

HashiCorp Raft1.7.3 = `c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe`: [vote load/grant](https://github.com/hashicorp/raft/blob/c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe/raft.go#L1686-L1734), [persistVote/setCurrentTerm](https://github.com/hashicorp/raft/blob/c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe/raft.go#L2130-L2146), [suffix delete/store](https://github.com/hashicorp/raft/blob/c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe/raft.go#L1525-L1550).


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| stable SQL failure → nil | library sees success despite failed write | vote promise can be forgotten; library cannot detect swallowed error |
| stored candidate → Get | candidate encoded as uint64; destination empty | restart/vote read can panic; no recovery contract |
| FSM write → ignored error | application success returned without checked effect | no atomic result/progress ledger; retry semantics partial |
