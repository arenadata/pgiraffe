# pgElephant/pgraft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

pgraft embeds etcd Raft in a C PostgreSQL extension. Its Go library commits extension entries; the C worker applies KV effects. Native WAL, PostgreSQL transactions, and PostgreSQL recovery have separate boundaries. See [process layout](architecture-overview.md), the [six-question recheck](#six-question-recheck), and the [prior library experiment](#executed-library-contract-experiment).

## Prior source trace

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

## Six-question recheck

[Shared questions](../analysis-questions.md) · [Original study](../../pgelephant-pgraft.md#5-four-architecture-questions) · [Test plans](experiments.md)

The prior trace above applies to `bc816afe`. This recheck uses `835bf392` unless it names `bc816afe`. The differences below are source findings. The [Ready contract experiment](#executed-library-contract-experiment) used the library alone.

### 1. Raft log and PostgreSQL WAL

**Log head and commitment.** The adapter saves Ready's snapshot, unstable entries and HardState before peer messages. At `835bf392`, `SaveReady` [appends the batch and then updates memory](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L798-L841). The [write path syncs](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L764-L795) the extension's `node_<id>.wal`. Its [records contain length, CRC, type and serialized Raft payload](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L472-L537). The file is not PostgreSQL `pg_wal`. The comment about JSON in `processReady` does not describe this path; the [open path reads JSON only for legacy migration](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L685-L731).

The [Ready consumer](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2298-L2317) copies `HardState.Commit` to `committedIndex` after persistence. The [apply loop](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2339-L2359) hands off only `CommittedEntries`. etcd can replace a conflicting uncommitted suffix; the C worker has no speculative KV effect to undo on this path. See the [original conflict trace](../../pgelephant-pgraft.md#5-four-architecture-questions). This review does not certify durability under whole-cluster power loss.

**Apply and outcome.** At `835bf392`, Go advances only after the C queue accepts the KV entry. This [branch](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2776-L2779) measures handoff:

```go
		if !enqueueForApply(entry) {
			return false
		}
		atomic.StoreUint64(&appliedIndex, entry.Index)
```

The C worker [retains a failed slot for retry](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L593-L652) and blocks later effects until it resolves that slot. It [records an applied result or a rejection after advancing effect progress](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_apply.c#L472-L502). The C image writer [serializes writes, flushes a temporary file and uses `durable_rename`](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv.c#L775-L843). This is separate from the Go Raft store. `Advance()` and proposal completion do not prove the C effect or SQL client receipt. At `bc816afe`, the Go cursor advances even on enqueue failure, and the worker can discard a failed application. See [prior state trace](#state-failures-and-recovery).

**Failure handling.** At `bc816afe`, a persistence failure returns without `Advance`; Ready does not redeliver automatically. At `835bf392`, a [retry loop retains the captured Ready](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2222-L2253). An fsync failure marks storage unusable until restart; it is not recoverable by clearing a transient fault alone. See the [write path](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L764-L795). No inspected path delays native PostgreSQL WAL flush, replay, or SQL COMMIT. It cannot repair application relation pages or select the winning PostgreSQL timeline.

**Sources:** Linked Go storage/Ready paths; C apply worker; [original write boundary](../../pgelephant-pgraft.md#2-what-a-successful-write-means).

### 2. Client operation during leadership change

**Documentation and source.** Raft election changes the extension leader. `get_leader` returns an ID; the client maps it to a PostgreSQL endpoint and connects there. The extension's client URL settings open no listener. `CheckQuorum` enables eventual step-down after loss of quorum, but a role check is not a request-bound authority proof. `kv_get` reads local KV state. See the [original client trace](../../pgelephant-pgraft.md#5-four-architecture-questions) and [user experience](user-experience.md).

PostgreSQL may keep a session open on the old extension leader. Failure of its SQL server breaks the session; no mechanism moves session state or open transactions. At `835bf392`, the KV write API can report `NULL` on timeout and provide a call ID for status lookup. The next call creates a new ID. Neither this lookup nor Raft leader discovery resolves an arbitrary PostgreSQL COMMIT whose reply was lost. See the [client contracts for both pins](user-experience.md#3-unknown-results-and-safe-retries).

**Sources:** [Original deployment and authority](../../pgelephant-pgraft.md#1-deployment-and-authority); [original client operation](../../pgelephant-pgraft.md#5-four-architecture-questions).

### 3. Initial state and catch-up

**Verified source.** The operator supplies a running PostgreSQL instance and configures it for the existing Raft group. etcd Raft sends missing retained entries or falls back to a snapshot. At `835bf392` the [snapshot request follows entries up to its index](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L3521-L3535). The [C worker serializes or restores the KV image](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L521-L550). The [Go collector binds the image to its index and voter configuration before compaction](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L3538-L3589). The receiver [queues the restore before the later committed entries](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2322-L2355). Queue order supports a continuous KV prefix; it does not prove atomic installation across process or power failure.

At `bc816afe`, [snapshot data is `nil`](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2796-L2834). The [receiver advances the index without restoring KV](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2033-L2045). A recipient missing the compacted prefix cannot obtain those effects from that snapshot. At `835bf392`, startup [can enqueue a newer local snapshot restore](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1670-L1683). It warns if that image has no data. The [log parser and open path](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L546-L585) [reject interior CRC errors and truncate recognized torn tails](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L685-L705). No extension snapshot transfers a PostgreSQL data directory or a native redo start LSN.

**Inference.** A compacted leader may need a new snapshot that includes a newly added voter before that voter can recover. See the [original catch-up section](../../pgelephant-pgraft.md#5-four-architecture-questions) for the library recipient check. [Test the boundary](experiments.md#3-compacted-catch-up-and-interrupted-install) with a key visible only through the snapshot.

**Sources:** Linked C and Go snapshot/recovery paths; [original catch-up trace](../../pgelephant-pgraft.md#5-four-architecture-questions).

### 4. Live membership

**Verified source at `835bf392`.** SQL add proposes a direct voter change. SQL remove leaves transport in place until the change applies. The old majority commits the single change; the library updates the voter set on apply, then pgraft updates peer transport. A three-to-four addition raises the majority from two to three before the fourth node necessarily applies any KV effects. A two-voter group with one unavailable voter cannot commit a removal. The reviewed SQL API provides no separate learner admission or PostgreSQL readiness gate. See the [original live membership trace](../../pgelephant-pgraft.md#5-four-architecture-questions).

If a reply is lost, the change can still commit. Consult the current leader before another change. If the leader is a removal target, the library can block further proposals without an immediate step-down in the inspected configuration. There is no measured bound on this handover. The `bc816afe` trace also identifies ConfChange and ConfChangeV2 apply; it does not establish a safe operator lifecycle.

**Inference.** At `835bf392`, the persisted KV cursor may exceed a committed membership change that is newer than the stored snapshot's nonempty configuration. On restart, `Applied` can suppress redelivery of that change. Saved addresses and voter membership are separate. See [restart after a committed change](../../pgelephant-pgraft.md#5-four-architecture-questions) and the [restart test plan](experiments.md#4-membership-restart-and-leader-removal).

**Sources:** [Original membership and library trace](../../pgelephant-pgraft.md#5-four-architecture-questions); [prior mechanism coverage](#mechanism-coverage).

### 5. Replication modes

**Extension mode.** pgraft delivers Raft messages over its own peer listener. The adapter sends messages after local persistence and hands off only committed entries. For `kv_put`, `true` means command queue acceptance at `bc816afe` and local C effect completion at `835bf392`. A follower KV read uses local state and may lag.

**Native PostgreSQL.** No PostgreSQL walsender, WAL receiver, logical publication/subscription, or synchronous replication wait participates in this extension path. The worker's consistent-state start permits use in a PostgreSQL standby process where configured; it does not set up that standby. Any separately configured physical or logical replication has its own synchronous or asynchronous policy. No hybrid transport or commit gate is established for either pin.

**Sources:** [Original deployment trace](../../pgelephant-pgraft.md#1-deployment-and-authority); [client contracts for both pins](user-experience.md#3-unknown-results-and-safe-retries); [prior protocol boundary](#protocol-evidence-and-postgresql-boundary).

### 6. Log unit, producer and consumer

On the KV path, the C worker serializes one queued operation and submits its bytes to Go: [put](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L367-L389) or [delete](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L419-L441). The [JSON payload](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_json.c#L293-L325) contains `type`, `key`, optional put `value`, `timestamp`, and `client_id`. The [Go bridge copies and proposes those bytes](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1174-L1193). One normal entry represents one such KV operation. The Raft index and term identify the entry independently of native LSNs.

The worker changes its local KV store and records the result. The ordinary SQL text branch does not establish general SQL replication: the worker lacks a database transaction and refuses such entries. Empty normal entries and configuration entries have no KV effect. Configuration entries change voters and peer transport. Thus the group agrees on both extension KV changes and membership; it does not agree on PostgreSQL WAL bytes, pages, logical rows, or primary roles.

**Sources:** Linked producer and bridge; [prior worker evidence](#immutable-evidence); [original membership and effect trace](../../pgelephant-pgraft.md#5-four-architecture-questions).
