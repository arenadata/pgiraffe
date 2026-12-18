# antioff/pgraft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `5f0f24a59399d815e137793f6a1b27564d1d22d2`. Scope: source trace, not product certification.

This historical packaging fork contains C/Go sources and its own dependency copy. It differs from standalone pgElephant/pgraft. The linked OBJS omit pgraft_go_apply.c; that file contains the direct callback to SPI SQL execution. The built enqueue bridge is not invoked by Go applyEntry, and dequeue_apply_entry is not consumed by the worker, which drains a different command queue. Searches included C/Go/header references, dlsym names and Makefile objects. The committed normal-entry path logs availability and raises Go appliedIndex, without delivering SQL. A helper that can call SPI is therefore not a working replicated SQL pipeline.

Ready stores entries/HardState before sends, but errors from those persistence calls are ignored. PersistentStorage wraps MemoryStorage; it is not etcd's complete WAL server stack. Failure to save must not be reinterpreted as a successful durable append. No SQL-effect transaction or applied ledger can close this gap because that path is disconnected.

Manual snapshots contain the literal `pgraft_snapshot_data`; they do not carry SQL tables, KV state or complete client results. Configuration changes go to the Raft library, without data installation or native PG membership changes. Native PG WAL, MVCC, ordinary SQL, recovery and promotion remain outside the command pipeline. Restart may recover consensus metadata but cannot reconstruct an FSM that was never connected. Do not repair the missing implementation in the analysis or import newer fork behavior. Reads, request dedup, sessions and repair have no established operational contract in this build.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| HardState / entries | Historical Go PersistentStorage over MemoryStorage | Ready invokes persistence before send but discards returned errors | Restart durability cannot be inferred from those returns; historical fork differs from current standalone |
| Go applied cursor | Go applyEntry | Advances after logging availability, without calling built C enqueue | Cursor does not certify SQL; worker never drains this apply queue |
| SQL helper / local PG rows | C SPI helper in separate unbuilt bridge translation unit | Helper exists; committed-entry producer/consumer/build chain absent | No operational replicated SQL effect/progress or prepared-outcome recovery established |
| Snapshot / peer configuration | Go snapshot API / etcd membership | Manual snapshot data is literal pgraft_snapshot_data | Not SQL/KV state; no complete database restore from snapshot |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| commit-to-SQL | unbuilt direct callback; no Go enqueue/worker dequeue | absent connected path |
| durable ACK | Ready persistence returns discarded | partial / failure gap |
| §7 snapshot | literal placeholder data | absent complete state |
| §6/§8 | library membership separate from PG data/read/session | partial |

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

- [pgraft/Makefile:1–6](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/Makefile#L1-L6)
- [pgraft/src/pgraft_go.go:1781–1828](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1781-L1828)
- [pgraft/src/pgraft_go.go:1954–1975](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1954-L1975)
- [pgraft/src/pgraft_go_apply.c:12–32](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_apply.c#L12-L32)
- [pgraft/src/pgraft_go_callbacks.c:13–28](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_callbacks.c#L13-L28)
- [pgraft/src/pgraft.c:316–345](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft.c#L316-L345)
- [pgraft/src/pgraft_util.c:426–460](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_util.c#L426-L460)
- [pgraft/src/pgraft_go.go:2641–2668](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L2641-L2668)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| Ready persistence error → send | error discarded at storage boundary | positive message need not certify durability |
| Go apply → cursor advance | no built connected SQL handoff | restart cannot infer absent SQL effect from progress |
| placeholder snapshot → compaction | literal payload, no database state | cannot bootstrap SQL from that snapshot |
