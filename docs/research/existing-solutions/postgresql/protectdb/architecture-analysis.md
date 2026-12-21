# ssudarshaniitb/protectdb: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `ab4f19d541955bc98aa0a7e36d20948d4ea32bc7`. Scope: source trace, not product certification.

The coordinator is a separate C++ executable using vendored NuRaft and libpq. Committed SQL batches enter `pg_state_machine::commit`, are parsed, assigned deterministic sequence numbers, registered as entry/item manifests in safe mode, and queued to `pg_executor`. Its libpq connections call modified BCDB submission functions; PostgreSQL background workers execute the business SQL and generate their own native WAL. Consensus entries are SQL commands, not native WAL records. Queue acceptance is not SQL completion. The result wait and durable contiguous applied prefix are separate state.

**Important revision of the earlier dossier:** the pinned public tree does not contain `safedb/src/include/bcdb/raft_apply_ledger.h` or `safedb/src/backend/bcdb/raft_apply_ledger.c`. Both worker and transaction code include that header; the BCDB Makefile requires `raft_apply_ledger.o`. A tracked-tree and repository-wide definition search found calls, but no definitions of `bcdb_raft_ledger_claim` or `bcdb_raft_ledger_finalize_ok`; no gitmodules or generator supplying them was found. Consequently the engine cannot be built as supplied and the ledger's actual SQL/durability contract is unavailable. This is a source-availability/build boundary, not a reproduced duplicate business effect.

The available worker path nevertheless establishes the intended order: start top-level transaction → ledger claim → return stored outcome for replay, or execute business SQL inside a subtransaction → classify outcome → finalize success/deterministic error → assert terminal ledger state → `finish_xact_command` → optional postcommit witness → publish result. `xact.c` calls `RecordTransactionCommit` between before/after failpoints. Claim/finalize call order supports an atomicity *intent*; without their implementation it does not prove that they use the same transaction, correct identity/locks, or durable terminal state. Unexpected/nonterminal failures have distinct handling and must not be silently converted into a terminal applied item.

Raft durability and SQL durability remain separate. Default Raft storage is durable, apply-ledger mode defaults off; safe mode requires explicit selection and changes append/result handling. Durable hard state/config use replacement plus sync; segmented logs have a durable index and async flush notification. In vendored NuRaft AppendEntries the batch callback runs before the parallel-append wait for `last_durable_index`; async storage raises that cursor only after fdatasync and notifies the library with success/failure. This traces the library/adapter ACK boundary, not the database effect. NuRaft's vote path saves state before granting a vote. Complete library concurrency/reconfiguration verification is outside this review.

On restart, `last_commit_index` returns durable contiguous SQL apply progress rather than the newest Raft callback index, permitting redelivery. Safe startup validates and seeds the prefix before serving Raft. Entry manifest registration is a separate PG transaction before execution: crash after manifest registration should leave pending work, not certify completed SQL. Crash after business COMMIT before result publication must return the saved outcome on redelivery; that conclusion remains conditional on the missing claim/finalize implementation. Kafka/result-ring publication is another asynchronous boundary and is not atomic with PG COMMIT.

Snapshot callbacks explicitly preserve only Raft metadata; the coordinator disables automatic snapshotting. No database-state installation is provided by these callbacks. Membership belongs to NuRaft and persisted configuration; matching CLI identities does not install a new member's database. Direct PG reads, stale leader SQL, volatile functions, sequences, DDL, external effects and ordinary SQL bypass need an execution/admission contract beyond common command order. No physical PostgreSQL promotion, WAL replay barrier or rewind protocol is supplied by this command path.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| NuRaft hard state / configuration | Coordinator durable_state_mgr | Serialized file replacement, fdatasync/rename/directory sync; explicit in-memory mode also exists | Reloaded independently of PG; metadata snapshots do not install database state |
| Raft SQL entries / durable log index | Coordinator segmented durable_log_store and flush thread | Append segments; async fdatasync before raising last_durable_idx and notifying NuRaft | Conflict/truncation storage path differs from SQL apply; no database undo follows from log truncation |
| Entry manifests / item outcomes / applied prefix | pg_executor SQL plus modified BCDB workers; pg_state_machine prefix atomic | Manifest registered before enqueue; intended worker claim/finalize before top-level PG COMMIT | Required ledger implementation missing; outcome recovery/atomicity unavailable; safe prefix seeds restart redelivery |
| SQL rows / result delivery | Modified PGDATA/WAL; coordinator result ring and Kafka publication | Native transaction COMMIT separate from result publication | PG crash recovery is not result delivery; metadata-only Raft snapshots cannot recreate rows |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| Figure2 stable state | NuRaft save_state + durable files; async durable-index wait | partial |
| ordered atomic SQL apply | worker claim/finalize before top-level COMMIT; implementation missing | unavailable |
| restart/redelivery | safe startup + last_commit_index contiguous durable prefix | partial |
| §7 snapshot | metadata-only callbacks; automatic disabled | absent database installation |
| §6/§8 | NuRaft configuration; result API distinct from SQL reads | partial |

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
| Q16 | Worker intends same-transaction effect/ledger finalization, but required ledger implementation is missing. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [protectdb_modules/src/pg_state_machine.cxx:351–395](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351-L395)
- [protectdb_modules/src/pg_state_machine.cxx:531–659](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L531-L659)
- [protectdb_modules/src/pg_state_machine.cxx:1035–1110](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L1035-L1110)
- [protectdb_modules/src/pg_executor.cxx:2641–2695](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_executor.cxx#L2641-L2695)
- [safedb/src/backend/bcdb/worker.c:2756–2815](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/bcdb/worker.c#L2756-L2815)
- [safedb/src/backend/bcdb/worker.c:3409–3488](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/bcdb/worker.c#L3409-L3488)
- [safedb/src/backend/access/transam/xact.c:2236–2268](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/access/transam/xact.c#L2236-L2268)
- [safedb/src/backend/bcdb/Makefile:15–29](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/bcdb/Makefile#L15-L29)
- [NuRaft/src/handle_append_entries.cxx:1026–1052](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/NuRaft/src/handle_append_entries.cxx#L1026-L1052)
- [NuRaft/src/handle_vote.cxx:367–385](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/NuRaft/src/handle_vote.cxx#L367-L385)
- [protectdb_modules/src/durable_log_store.cxx:1400–1437](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/durable_log_store.cxx#L1400-L1437)
- [protectdb_modules/src/protectdb_raft_db_coordinator.cxx:350–375](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L350-L375)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| manifest commit → worker execution | entry identity durable, business effect not complete | safe startup/redelivery must retain pending work; ledger implementation unavailable |
| business COMMIT → result publication | PG may contain terminal effect; client/result ring unknown | claim must return saved outcome; cannot verify missing ledger implementation |
| async log write → fdatasync | write accepted locally, durable index unchanged | library must not count durability before callback; errors notify failure |
