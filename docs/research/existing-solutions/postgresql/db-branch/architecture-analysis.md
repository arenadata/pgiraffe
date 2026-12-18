# db-branch/db-branch: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `227b2b86c4fc4cd9f28e847ee77679545afd8fe5`. Scope: source trace, not product certification.

This is a management-catalog Raft FSM, not a PostgreSQL write replica. Open creates HashiCorp Raft1.8.0 with Bolt log/stable storage2.4.2 and file snapshots, or explicit in-memory stores. Persistent Bolt defaults NoSync=false; StoreLogs/Set/DeleteRange use writable transactions and return Commit errors. HashiCorp persistVote writes term and arbitrary candidate bytes before grant, aborts on storage error; setCurrentTerm panics on stable-store failure. Those are actual local durability callbacks, distinct from PostgreSQL SQL effects.

ApplyAt verifies command protocol version, applies on the leader or forwards to registered leader API. applyLeader waits for Raft Apply Error, then checks FSM Response before returning index. A follower-forwarded index is committed leader progress, not local FSM application. waitApplied waits at most five seconds but returns nil on deadline expiry; GetBase/ListBases read local FSM state. Therefore callers must not interpret a successful forwarding/wait as proof of arbitrarily fresh local reads. These are catalog reads, not PG ReadIndex/MVCC.

FSM.Apply decodes command, locks catalog state, applies, unlocks, stores index, and invokes OnApply only on success outside the lock. Failed commands still advance the interpreted log index and return a deterministic error. That is a valid command outcome boundary, not automatically a lost SQL effect. The app OnApply uses a bounded nonblocking channel and may drop events during bursts; subscribers resync. Snapshot marshals a copied catalog into the library sink, cancels failed Write, closes on success; Restore decodes then replaces catalog under lock and invalidates caches. FSM.index is not included in the catalog serialization, so its local wait cursor is not itself a snapshot certificate; Raft manages its own snapshot boundary separately.

The data side has a real independent reconciliation path. replicationLoop retries base-snapshot replication after 30 seconds, five on error or notification. Replicate skips own/unready/unwanted/incompatible bases. replicateBase enumerates actual held snapshots, chooses the latest common base, receives full/incremental stream, re-enumerates actual snapshots, applies engine properties and only then records AddReplica catalog entries. With no common snapshot it destroys old copy and receives full state. Crash after receive before AddReplica can be reconciled by enumerating actual held state next pass. Failed receive returns before catalog publication. This is stronger than equating catalog commit with copy completion, but not a power-loss atomic data/index/config installation proof. Native PostgreSQL recovery and engine-specific consistent base creation still need their own contract.

Membership reconciliation changes at most one control member per pass, accounts for healthy/stable nonvoters, avoids silently shrinking voter count merely because of a brief outage, and delegates actual AddVoter/Demote/Remove to the library. Those voters are catalog servers, not PG synchronous replicas. Health stability does not certify data image installation; for this catalog scope the library controls log catch-up. PG sessions, arbitrary SQL request dedup, native WAL publication/rewind and prepared outcome recovery are outside the catalog API's purpose. Persisted operation records and idempotent reconciliation are management mechanisms, not transparent exactly-once SQL.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Vote / log / membership | HashiCorp1.8.0 with Bolt2.4.2 raft.db; optional in-memory stores | Bolt writable transactions Commit; NoSync false by default; library stores vote before grant | Library restores log/configuration; files separate from managed PG images |
| Catalog / applied index / notification | FSM State under RWMutex; atomic index; bounded OnApply channel | Apply catalog command then index even for deterministic error; successful command notifies outside lock | Catalog snapshot serializes State; Restore replaces it; atomic index not included; dropped notifications require resync |
| Snapshot data / boundary | FSM JSON copied to HashiCorp file snapshot sink | Persist cancels failed write and closes successful sink | Library owns snapshot index/term/config; catalog restore does not install PGDATA |
| Base image / replica placement | Local physical snapshot storage plus replicated AddReplica catalog | Receive full/incremental stream, re-enumerate actual held snapshots, apply properties, then AddReplica | Next pass can reconcile received-but-unpublished copy; failed receive does not publish; no atomic Raft+data install |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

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
| Q9 | File snapshot binds catalog state to library metadata; PG image/WAL retained separately. |
| Q10 | Prefix identity is protocol entry identity, not (term,endLSN). |
| Q11 | Branch/base copying is management workflow, not native HA former-primary rewind. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Base snapshot full/incremental receive is reconciled from actual held state before AddReplica; Raft catalog snapshot is separate. |
| Q16 | Catalog apply/result are in the FSM; native SQL/MVCC are managed-engine state, outside its transaction. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [go.mod:13–17](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/go.mod#L13-L17)
- [internal/infrastructure/raftstore/store.go:95–145](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L95-L145)
- [internal/infrastructure/raftstore/store.go:299–385](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L299-L385)
- [internal/infrastructure/raftstore/fsm.go:620–700](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L620-L700)
- [internal/infrastructure/raftstore/fsm.go:1376–1387](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1376-L1387)
- [internal/infrastructure/raftstore/fsm.go:1419–1435](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1419-L1435)
- [internal/app/cluster.go:207–216](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/app/cluster.go#L207-L216)
- [internal/app/cluster_loops.go:182–197](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/app/cluster_loops.go#L182-L197)
- [internal/usecase/dbbranch/replicate.go:53–167](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/usecase/dbbranch/replicate.go#L53-L167)
- [internal/usecase/membership/membership.go:69–185](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/usecase/membership/membership.go#L69-L185)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Mechanism coverage

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| stable vote/log | HashiCorp1.8 + Bolt2.4.2 default sync transactions | established local callback path |
| catalog apply | error outcome/index, OnApply outside lock | established |
| snapshot | catalog JSON + library index/config; not PGDATA | established catalog scope |
| base replication | enumerate/receive/re-enumerate then AddReplica | established normal/retry source path |
| SQL visibility/retries | managed PG independent of catalog commitment | outside catalog scope |


## Exact dependency contract

HashiCorp Raft1.8.0 `0f543c056e7e577a54b819a62116335c9661a13a`: [persistVote/setCurrentTerm](https://github.com/hashicorp/raft/blob/0f543c056e7e577a54b819a62116335c9661a13a/raft.go#L2153-L2169). Bolt2.4.2 `7915f80fb457a747c5dd50821d7de3dffa0fd9c3`: [default NoSync](https://github.com/hashicorp/raft-boltdb/blob/7915f80fb457a747c5dd50821d7de3dffa0fd9c3/bolt_store.go#L53-L90), [StoreLogs transaction](https://github.com/hashicorp/raft-boltdb/blob/7915f80fb457a747c5dd50821d7de3dffa0fd9c3/bolt_store.go#L191-L230), [Set/Commit](https://github.com/hashicorp/raft-boltdb/blob/7915f80fb457a747c5dd50821d7de3dffa0fd9c3/bolt_store.go#L260-L272).


## Executed checks

Using exact pinned source and downloaded Go1.27.3, two author tests ran for catalog persistence/reopen and failed-command response; three ran for full receive, mismatched local-copy rebuild and failure continuation. Both package commands passed. [Commands](experiments/commands.txt), [Raft output](experiments/db-branch-test.txt), [replication output](experiments/db-branch-replicate-test.txt). The Raft test uses temporary Bolt state/in-memory transport; replication uses doubles. These are not PG/ZFS integration, process-kill or power-loss tests. Source checkout remained clean.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| catalog Apply → dropped notification | catalog durable; bounded OnApply queue may drop | subscribers resync; notification is not durable action completion |
| stream receive → AddReplica crash | actual local snapshot present, catalog may lag | next enumeration records held snapshot |
| failed stream → retry | no AddReplica success on failed receive | retry uses actual snapshots/common base or rebuild |
