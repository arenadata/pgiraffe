# pgElephant/pgraft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `bc816afee21018a6836356fcc8d2cbf44753be54`. Scope: source trace, not product certification.

The built C worker owns the Go library and drains a shared command queue. Go's single Ready consumer persists snapshot/entries/HardState, sends peer messages, invokes C enqueue for committed normal entries, and calls Advance. The worker later drains that second queue into shared-memory KV. Its registration has no database connection; non-JSON SQL entries explicitly fail before SPI. This is a connected replicated KV path, not arbitrary SQL replication.

Ready storage is a JSON-backed wrapper around etcd MemoryStorage. State-file replacement syncs file and directory. Startup restores snapshot, then entries, then HardState; commits beyond available history are clamped. A load/decode failure is logged and construction continues with empty state: the same identity can lose prior vote/log promises unless separately fenced. Restart admission and corruption policy therefore matter as much as normal fsync ordering.

On persistence failure processReady returns before send/apply/Advance. It does not retain and explicitly retry the captured Ready. Etcd v3.6.0's node loop sets readyc=nil after emitting Ready until Advance; it does not redeliver the same Ready merely because the caller returned. Thus the retry comment is not the library contract: the error path can stall progress. This is distinct from intentionally refusing to ACK failed persistence, which is the correct safety direction.

`applyEntry` enqueues asynchronously, logs an enqueue error but raises Go appliedIndex anyway. C apply may return failure or throw; the worker catches errors and drops the entry. SQL failure return is also not a business outcome transaction. Therefore Go progress is delivery progress, not durable FSM completion. KV has a separate applied record/dump; no atomic Go/C effect-progress transaction exists.

Automatic snapshot uses `CreateSnapshot(applied,&confState,nil)` and compacts keeping a small tail. Receiving a snapshot raises appliedIndex without restoring C KV contents. Manual KV dump is independent and uses direct fwrite/fclose. Failure schedule: queued operation not yet applied → Go appliedIndex advances → empty-payload snapshot and compaction → fresh recipient installs metadata → applied index says N while key is absent. This is a source-derived State Machine Safety/bootstrap gap, not an executed PG cluster failure.

Committed ConfChange/V2 invokes the library configuration API. That state does not configure PG physical replication or install database contents. Proposal return means submission, not durable commitment or C apply. Local KV reads lack a demonstrated quorum/applied wait; native PG reads have no relationship to this log. Neither direct SQL sessions nor lost arbitrary COMMIT outcomes are covered.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| HardState / entries / purged snapshot boundary | Go PersistentStorage wrapping etcd MemoryStorage; node_N_state.json | JSON replacement with file/directory sync; Ready errors stop send/Advance | Load snapshot→entries→HardState; load/decode failure continues empty; prior vote can be lost |
| Go committedIndex / appliedIndex | Go atomics in Ready/applyEntry | appliedIndex advances after enqueue even on enqueue error; not C effect completion | Snapshot install raises index without C restore; captured failed Ready has no automatic retry |
| KV contents / C applied marker | C shared-memory KV and separate dump/applied helpers | Worker mutates KV after dequeue; failed apply can be dropped; dump uses fwrite/fclose | Independent from Go durable image; nil-data Raft snapshot cannot restore KV |
| Snapshot / ConfState | Go CreateSnapshot and library membership | Snapshot records Go applied index/configuration with nil FSM data; compact keeps tail | Control log boundary may survive while KV prefix is missing; no PGDATA installation |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| Figure2 persist before send | Ready checks persistence errors before send/Advance | established normal path |
| persistence retry | Ready consumed; no explicit retry before Advance | absent retry; library harness |
| apply completion | Go appliedIndex advances before C effect and on enqueue failure | partial / cursor gap |
| §7 FSM snapshot | nil data snapshot + metadata-only install | absent complete state |
| §6 membership | ConfChange API invoked; no PG data install | partial |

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
| Q16 | Go progress precedes C KV effect; SQL is explicitly refused by the worker. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [src/pgraft.c:199–209](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L199-L209)
- [src/pgraft.c:620–657](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L620-L657)
- [src/pgraft_apply.c:70–107](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_apply.c#L70-L107)
- [src/pgraft_go.go:272–369](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L272-L369)
- [src/pgraft_go.go:395–425](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L395-L425)
- [src/pgraft_go.go:1975–2055](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055)
- [src/pgraft_go.go:2131–2182](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2131-L2182)
- [src/pgraft_go.go:2791–2839](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2791-L2839)
- [src/pgraft_kv.c:460–508](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_kv.c#L460-L508)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Executed library contract experiment

An isolated [harness](experiments/ready-contract.go) ran actual etcd Raft3.6.0 on Go1.26.2. After receiving Ready it deliberately withheld Advance: ticks and a wait produced no redelivery; the control after Advance received another Ready. [Output](experiments/ready-contract-result.txt). This tests the library lifecycle, not the PG extension or an injected disk-failure cluster.

[etcd node Ready/Advance loop](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/node.go#L354-L446).


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| Ready persist failure → return | Ready consumed, not advanced; no messages sent | no automatic redelivery; explicit retry missing |
| Go cursor advance → C apply | queue pending/failed; progress already raised | worker error/drop cannot be repaired by cursor alone |
| snapshot/compact → fresh install | metadata/index exist, C KV payload absent | recipient cannot recreate removed FSM prefix |
