# Vern-AllWorks-LLC/alohadb: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `8d19750889d8269bbeefa65627479d676b5ff115`. Focused source review; complete lifecycle audit remains unfinished.

## Executable scope

Core WAL-as-log prototype is compiled and shared memory registered; sender/receiver loops call RaftTick when configured. Repository symbol search finds no caller of RaftInit, so initialized remains false and tick exits. commitCV is broadcast but no backend waits on it. RaftLogRecordTermStart and RaftLogIsCommitted have no consumers beyond definitions/declarations in inspected source. The author also states settings have no effect. This is a meaningful integration design fragment, not a working Raft SQL commit path or verdict on unrelated AlohaDB features.

Sources: [src/backend/replication/raft/raft.c:99–122](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L99-L122), [src/backend/replication/raft/raft.c:391–410](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L391-L410), [README.md:1882–1888](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#L1882-L1888).

## Log identity and durable state

RaftLogGetLastLSN returns native flush position; separate CopyData metadata carries terms/positions while WAL streaming carries bytes. currentTerm/votedFor reset in shared memory on fresh postmaster. TermMap is process-private static 64 ranges; missing entry falls back to currentTerm. It is not a durable or shared history map and cannot prove prefix identity after restart. RaftAdvanceCommitIndex takes RaftCtl spinlock then calls fallback acquiring the same lock: if initialized and commit advances with no range, this path self-deadlocks. Source-derived inactive-path defect, not runtime reproduced.

Sources: [src/backend/replication/raft/raft.c:73–90](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L73-L90), [src/backend/replication/raft/raft_log.c:29–123](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L29-L123), [src/backend/replication/raft/raft.c:309–328](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L309-L328).

## Append, publication and lifecycle

Append metadata describes WAL already written or to be written; follower can update commit cursor independently of physical redo. Follower response transport helper is a stub. Becoming leader broadcasts heartbeats but does not invoke PG promotion, append a durable term-start or fence old SQL authority. Native local commit, ProcArray, redo and checkpoints remain ordinary PG paths with no established consensus gate. Stable vote/log-before-reply, current-term proof, ordered committed-only redo, dynamic membership, data snapshot install, truncation/page repair and SQL read authority are absent in this prototype scope. No invented restart path fills these missing consumers.

Sources: [src/backend/replication/raft/raft_rpc.c:191–240](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L191-L240), [src/backend/replication/raft/raft_rpc.c:346–389](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L346-L389), [src/backend/replication/raft/raft.c:192–216](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L192-L216).

## State ownership and recovery

| State and owner | Durability | Mutation / allowed regression | Recovery / snapshot |
| --- | --- | --- | --- |
| RaftCtl; postmaster shm | Volatile | Term/vote/commit; tick inactive | Fresh postmaster resets |
| TermMap; process private | Volatile 64-range static | Unwired record helper | No reconstruction |
| Native WAL/PGDATA | Ordinary PG path | No consensus wait consumer | Native recovery, no Raft certificate |

## State and crash windows

Ownership and durability are separate: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state and PGDATA are not one atomic write. Losing volatile cursors is safe only when recovered from authoritative history. The table records the limits of established evidence.

| Requirement → path | Persistence/error/restart → evidence status |
| --- | --- |
| RaftInit → tick | No registered caller found; absent|
| Stable term/vote → shared memory | Reset on postmaster start; absent|
| CommitCV → backend wait | Broadcast without consumer; absent|
| Snapshot/repair/bootstrap | Not implemented in inspected prototype|

## Q1–Q20 answers

| Q | Mechanism or boundary |
| --- | --- |
| Q1 | Native WAL unchanged |
| Q2 | Intended WAL LSN index |
| Q3 | Term separate but volatile |
| Q4 | Shared-memory term/vote insufficient |
| Q5 | Comments propose record entries; wiring incomplete |
| Q6 | Term-start helper unwired |
| Q7 | No dedicated rmgr established |
| Q8 | Private 64-range map not recoverable |
| Q9 | No durable snapshot boundary |
| Q10 | Fallback term cannot prove prefix |
| Q11 | No repair lifecycle |
| Q12 | No admission policy |
| Q13 | No repair cost evidence |
| Q14 | No consensus page-persistence gate |
| Q15 | No data-complete installation |
| Q16 | No backend commit waiter |
| Q17 | No SQL read barrier |
| Q18 | No publication barrier |
| Q19 | No request-bound wait |
| Q20 | Leader transition lacks PG promotion/certification |

## Validation and incomplete coverage

No fork build, runtime protocol test or PostgreSQL cluster was run. This is a C PostgreSQL-core prototype: missing Rust/Cargo tooling is irrelevant. Runtime consensus validation first needs an actual initialization/response/waiter path; current evidence is symbol/build wiring and source traces. Native PostgreSQL correctness outside the prototype was not audited.

[Brief dossier and previously checked sources](README.md).
