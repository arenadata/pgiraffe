# rs-alireza/shahrah: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `ac057a6c7bf45395f33e74ff47d61486bd03ddfb`. Scope: source trace, not product certification.

The PG-wire sharding proxy optionally starts a real OpenRaft node when SHAHRAH_RAFT_ID/configuration is set; otherwise topology is a local file. Node::start supplies the same JSON Store as log storage/state machine, TCP JSON network and snapshot policy256 entries/retain128. Raft commands are SetTopology(TOML) and KeyMoved(key). Committed state contains topology, moved-key sequence/retained notices, applied LogId and membership, not SQL rows/WAL. A500ms watcher parses committed topology into ArcSwap and invalidates local key-cache notices.

OpenRaft is exactly0.9.25, lockfile checksum a97014fb78acb77be3a40ac2da305f6dd3a6b243f3a908ace87d29b3972eaafd; downloaded source .cargo_vcs_info gives8815cdba2826f74e848acef361ad03f93bb1c3f8. Its storage-v2 contract requires vote persisted on disk before save_vote returns and appended entries on disk before LogFlushed callback. Adapter holds inner write lock, mutates vote/log/FSM, serializes one Durable image, writes temporary file, renames and returns; append invokes callback afterward. Error propagates, but **no file/directory sync** occurs. Rename gives namespace replacement, not power-loss durability. Memory is already changed on write failure; the library must treat storage error as fatal rather than continue from assumed old state. No runtime power-loss test was run.

Restart is also fail-open: any read error gives Durable::default; JSON decode failure unwrap_or_default does likewise. Restarting the same voter identity can therefore lose promises, log and FSM after a corrupt/unreadable file. It does not distinguish absent pristine state from corruption. This is a separate recovery-policy gap from missing fsync.

Unlike metadata-placeholder snapshots, build_snapshot serializes the whole Machine with applied LogId/membership/topology/retained moved notices. Installation decodes Machine, replaces it and flushes the Durable image; it does not install PGDATA. It does not check embedded last_applied/membership against supplied SnapshotMeta in this adapter. In-memory current snapshot cache/counter restart empty; persisted Machine is used by applied_state. Completeness is meaningful for this bounded control FSM; it does not promise complete historical moved-event retention. At most4096 notices survive. A watcher paused beyond retention advances moved_seq to current even if some invalidations were dropped; routing recovery depends on cache expiry/directory refresh, not complete event replay.

Membership actually calls blocking add_learner and change_membership(members,false), delegates quorum transition to OpenRaft; this differs from manually replacing voter arrays. The watcher attempts to stop on an error from raft.is_initialized, but this exact API only reports whether the node was initialized; it is not a quorum/read-lease or current-membership check, and Ok(false) is ignored by that if-let-Err branch. A partitioned proxy can keep its last topology without a fresh authority round trip. This does not imply every local route is wrong, but it does not establish linearizable routing changes under a partition.

SQL remains native on independent backend shards. The relocation path does use a required first consensus announcement before moving, then independent PG operations and directory CAS/update; after directory changes a second announcement failure logs a warning that other proxies can use cached old routes until expiry. This is useful explicit degraded behavior, not an atomic Raft+SQL transaction. Crash after row/directory effects before final announcement needs relocation/data reconciliation. Raft snapshots/learners do not install shard rows or resolve prepared transactions. SQL ReadIndex/MVCC, dedup/result IDs, in-flight transaction migration and PG primary fencing are external to topology consensus. No transparent exactly-once SQL claim is established by moved-key announcements.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Vote / ordered entries / purge boundary | Durable JSON Store under inner RwLock | Mutate memory, write temporary, rename; no file/directory sync; append callback afterward | Any read/decode error resets empty same identity; crash-stable vote/log contract absent |
| Topology / last_applied / membership | Machine inside same Durable JSON image | Apply ordered batch then flush same image; storage error returned | Embedded state survives only as file does; machine replacement not independently checked against supplied SnapshotMeta |
| Moved notices / moved_seq / proxy cache | Machine retains4096 notices; proxy watcher/local directory | Append notice then bounded retention; watcher forgets keys every500ms and advances sequence | Pause beyond retention may miss invalidations; repair depends on cache expiry/directory refresh |
| Snapshot bytes / current snapshot cache | JSON Machine snapshot; in-memory snapshot/cache counter | Build serializes bounded Machine; install replaces Machine and flushes Durable | Cache/counter reset on reopen; snapshot covers control FSM, not shard PGDATA |
| Shard SQL rows / relocation directory | Independent native PG backends | Required first Raft notice, separate row/directory operations, second notice may warn on failure | No atomic Raft+SQL outcome/progress; control snapshot cannot resolve physical relocation crash |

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
| Q9 | Full bounded control Machine snapshot includes applied LogId/membership; no fsync. |
| Q10 | Prefix identity is protocol entry identity, not (term,endLSN). |
| Q11 | No native divergent-primary rewind policy in this path. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Control snapshot/learner catchup implemented; PG shard data install outside its scope. |
| Q16 | Routing consensus and native SQL effects are separate; relocation first/second notices are not one transaction. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [Cargo.lock:1140–1164](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/Cargo.lock#L1140-L1164)
- [crates/proxy/src/main.rs:263–283](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/main.rs#L263-L283)
- [crates/topology/src/node.rs:76–119](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/node.rs#L76-L119)
- [crates/topology/src/node.rs:147–203](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/node.rs#L147-L203)
- [crates/topology/src/store.rs:48–88](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L48-L88)
- [crates/topology/src/store.rs:108–165](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L108-L165)
- [crates/topology/src/store.rs:172–229](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L172-L229)
- [crates/topology/src/store.rs:245–294](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L245-L294)
- [crates/topology/src/store.rs:313–336](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L313-L336)
- [crates/proxy/src/cluster.rs:96–156](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/cluster.rs#L96-L156)
- [crates/proxy/src/relocate.rs:317–333](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/relocate.rs#L317-L333)
- [crates/proxy/src/relocate.rs:435–473](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/relocate.rs#L435-L473)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Exact library contract

OpenRaft0.9.25: [stable vote](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L74-L79), [LogFlushed contract](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L108-L126), [is_initialized meaning](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/raft/mod.rs#L682-L688).


## Mechanism coverage

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| stable vote/log | write+rename; no sync | absent power-loss persistence contract |
| restart | read/decode failure -> empty | absent fail-closed recovery |
| FSM apply | full Durable image after ordered entry loop | established normal path; durability caveat |
| membership | OpenRaft learner/change_membership calls | established delegation; not PG data admission |
| snapshot | whole bounded Machine serialized/installed | established control scope; no PG state |
| fresh route authority | is_initialized is not quorum check | absent quorum-to-SQL barrier |

## Crash/error windows

Source-derived, not runtime fault tests.

| Boundary | State | Recovery / invariant |
| --- | --- | --- |
| rename → power loss | new bytes/name not explicitly synced | vote/log/FSM promise may disappear |
| corrupt/read-denied file → restart | empty Durable for same ID | previous vote/log state forgotten |
| PG directory update → second announcement error | SQL effect independent; old proxy cache remains | warning/expiry policy; no atomic result |
| watcher pause beyond4096 notices | some invalidations no longer retained | cache expiry/refresh required |
