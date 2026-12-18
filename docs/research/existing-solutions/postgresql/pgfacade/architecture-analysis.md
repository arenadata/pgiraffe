# 3ilib0ba/PgFacade: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `e1d2e7da1e37531943eef26e310211985c7bd03d`. Scope: source trace, not product certification.

PgFacade's Java/Quarkus orchestrator actually constructs its custom Netty RaftServerImpl and registers PgFacadeRaftStateMachineImpl. SQL travels through the PG proxy to native PostgreSQL; consensus carries instance/settings/switchover/archive/load-balancer metadata. A control operation committed is not a user transaction committed. Process state includes concurrent in-memory operation log and atomic term/vote/commit/apply counters, file-based application metadata, and independently durable managed PGDATA.

Election processor implements lexicographic freshness and one-vote predicate in memory. Term and votedFor are updated before returning VoteResponse, but no stable-state write callback exists in the traced context/log/election path. Restart reconstructs default context/log while application metadata files may survive. Persisted end-state metadata cannot recover a lost vote or the authoritative log prefix. This is a Figure2 crash-safety boundary, not a critique of merely using atomic variables for concurrent access.

Append handler rejects lower terms and checks predecessor against effective tail/available entry, processes only the first supplied operation, then may commit, shrink and reply success with the entire effectiveLastIndex. **Conflict replacement is not connected correctly:** removeAllStartingFrom deletes map entries but does not reduce realLastIndex/effectiveLastIndex; it raises firstIndex instead. The subsequent newIndex>effectiveLastIndex condition is false, so replacement is not appended and the response can still advertise the old effective tail. A positive response therefore does not necessarily certify the matching request prefix. Compacted predecessor handling also needs retained boundary term, which cannot be inferred merely from a missing map entry returning term0.

Leader commit walks candidate indices but skips old-term entries and calls FSM only for selected current-term entries. Follower commit jumps directly to min(leaderCommit,lastIndex) and calls only that entry. callStateMachine does not iterate an unapplied prefix. Thus (1) follower learns commit across multiple present entries, or (2) current-term quorum indirectly commits older entries: the numerical cursor can pass metadata commands never applied. §5.4.2 restricts direct commitment, not application of the indirectly committed prefix. Root independently inspected this path; no Java fault runtime is claimed.

Application operationCommitted catches serialization/side-effect errors, logs them, then still advances lastCommitIdx and releases awaitCommit latches. An await success therefore does not prove that the metadata file or external PG action succeeded. Restart cannot repair that merely by replaying from the in-memory applied cursor. State files are directly rewritten by Jackson/FileUtils; per-file locks prevent local races but do not atomically install all files or fsync the control protocol state. Snapshot takes three metadata chunks under locks; loadChunks overwrites them one by one, then processInstallSnapshot rebuilds runtime views. A crash mid-install can leave a mixed set of metadata files. Snapshot does not contain PG pages/WAL.

Membership is a log command that clears/replaces peer wrappers when applied. The inspected path does not implement Figure2 §6 dual-majority joint configuration or establish a different proven safe transition. The new wrappers can also reset replication progress. No data catch-up admission for a PG primary follows from control membership.

Switchover elects a standby separately from control Raft, calls SELECT pg_promote(), removes other standbys due to new timeline, and schedules old-primary deletion asynchronously. pg_rewind is TODO. There is a source-visible interval after promotion before deletion; exclusive SQL authority requires additional access/stop/fence evidence. Existing connections, direct PG clients, delayed cancellation and a paused old host cannot be fenced by the metadata role alone. Native sync replication settings may constrain acknowledgments, but do not repair the missing durable control prefix/application or prove every candidate owns the acknowledged WAL. SQL ReadIndex-to-MVCC and durable per-request results are not supplied by this command log.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Term / vote / role / log indices | RaftServerContext atomics and RaftServerOperationsLog ConcurrentHashMap | Memory updates; no stable term/vote/log callback in traced path | Constructor defaults lose prior promises; file-based final metadata is not accepted-history recovery |
| Accepted operations / conflict suffix | ConcurrentHashMap plus effectiveLastIndex/realLastIndex/firstIndex | removeAllStartingFrom deletes entries without lowering effective tail; replacement condition can skip append | ACK may advertise absent suffix; no durable truncation/reopen protocol established |
| Commit / apply / client waiters | RaftCommitProcessor cursors; FSM lastCommitIdx and CountDownLatch map | Follower jumps to one entry; leader skips old-term apply; errors caught before latch release | Cursor can pass unapplied/failed metadata; volatile waiters are not durable result state |
| Application metadata / snapshot chunks | RaftFileBasedStorage node/archive/load-balancer files | Per-file locks; direct writes; snapshot loads files sequentially | No atomic multi-file generation; crash can mix chunks; snapshot does not contain managed PGDATA |
| PG role / data | Native PG instances and asynchronous platform deletion | pg_promote before old-primary async delete; rewind TODO | Metadata restoration does not prove old PG stopped or repair divergent physical data |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | Sequential API indexes, not record-end LSN. |
| Q3 | No established protocol-epoch→PG-timeline mapping; actual native promotion actions are traced above. |
| Q4 | Specific stores and durable/volatile boundary traced above. |
| Q5 | API command/decision boundaries, not complete native WAL records. |
| Q6 | No native term-start WAL record; library/no-op evidence is separate. |
| Q7 | No dedicated native WAL consensus resource manager established. |
| Q8 | No term-to-native-WAL map supplied. |
| Q9 | Metadata files are snapshot chunks; atomic installation and persistent protocol boundary absent. |
| Q10 | Prefix identity is protocol entry identity, not (term,endLSN). |
| Q11 | Former instance deletion after promotion; pg_rewind TODO, old-primary deletion asynchronous. |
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

- [orchestration/src/main/java/com/lantromipis/orchestration/service/impl/PgFacadeRaftServiceImpl.java:76–98](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/PgFacadeRaftServiceImpl.java#L76-L98)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftServerOperationsLog.java:14–93](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftServerOperationsLog.java#L14-L93)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/model/internal/RaftServerContext.java:35–65](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/model/internal/RaftServerContext.java#L35-L65)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftElectionProcessor.java:43–112](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftElectionProcessor.java#L43-L112)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/impl/RaftServerImpl.java:469–626](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/impl/RaftServerImpl.java#L469-L626)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftCommitProcessor.java:43–146](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftCommitProcessor.java#L43-L146)
- [orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java:50–142](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java#L50-L142)
- [orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/RaftFileBasedStorage.java:63–140](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/RaftFileBasedStorage.java#L63-L140)
- [orchestration/src/main/java/com/lantromipis/orchestration/orchestrator/impl/PostgresOrchestratorImpl.java:594–630](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/orchestrator/impl/PostgresOrchestratorImpl.java#L594-L630)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Mechanism coverage

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| stable term/vote/log | memory context/map; metadata files are separate | absent crash-stable protocol path |
| matching suffix | delete leaves effective tail; replacement skipped | source-established gap; independently rechecked |
| ordered prefix apply | follower one-entry jump; leader skips inherited entries | source-established gap; independently rechecked |
| apply failure | catch then progress/latch release | error outcome not certified successful effect |
| membership/snapshot | peer replacement; sequential metadata-file install | partial; joint proof/atomic install absent |

## Crash/error windows

Source-derived, not runtime fault tests.

| Boundary | State | Recovery / invariant |
| --- | --- | --- |
| conflict delete → ACK | old tail still advertised; replacement absent | matching-prefix promise unavailable |
| apply error → waiter release | effect may fail; progress success visible | restart reconciliation/error policy needed |
| snapshot chunk1 → crash | mixed metadata files possible | no atomic set install |
| pg_promote → async old-primary delete | new primary exists before old-instance stop proven | additional fencing needed |
