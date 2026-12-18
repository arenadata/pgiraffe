# Vern-AllWorks-LLC/alohadb

**Deep recheck, 2026-12-18:** The core prototype remains inactive: initialization, response transport and backend wait consumers are missing on the inspected executable path. Deep analysis records durable-state, term-map and publication gaps without treating it as operating SQL replication.

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-18; [`8d19750889d8269bbeefa65627479d676b5ff115`](https://github.com/Vern-AllWorks-LLC/alohadb/tree/8d19750889d8269bbeefa65627479d676b5ff115). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/Vern-AllWorks-LLC--alohadb`. No upstream files changed.

## WAL-as-Raft prototype in PostgreSQL core; not a working commit path
This fork contains a ~1700-line core prototype: Raft index is WAL LSN; physical bytes stay in ordinary WAL streaming and separate CopyData messages carry term/position/leaderCommit metadata. No extra SQL payload log is intended. **The pinned README explicitly says `replication_mode=raft` settings have no effect yet**. Source inspection confirms major unwired paths. [Author limitation](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#L1882-L1888), [metadata-envelope design](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L224-L240).

Build includes raft/config/log/RPC objects, shared-memory registration exists, and sender/receiver loops call `RaftTick` in Raft mode. But repository-wide symbol searches find **no call to `RaftInit`**, no consumer waiting on `commitCV`, and no call to `RaftLogRecordTermStart` or `RaftLogIsCommitted` outside their definitions/declarations. `RaftTick` exits while `initialized=false`. There is no Raft wait in `xact.c` or gate on recovery publication found in this path. [Initialization](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L99-L122), [tick guard](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L391-L410), [notification-only commit](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L309-L328). Thus a comment about waking waiting backends is not an implemented waiter.

## Representation and durability
`currentTerm/votedFor` initialize in shared memory and have no durable hard-state store here. Comments call them persistent, but shared memory does not survive a fresh postmaster. Term mapping is a **process-private 64-range static array**, falling back to currentTerm when a mapping is missing; neither stable history nor interprocess term agreement follows from this. [Shared reset](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L73-L90), [map](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L29-L92), [record helper](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L97-L123).

Commit uses majority flushed LSN and an intended current-term check. That check relies on the incomplete term map, so §5.4.2 is not established by its presence. Calling the fallback while already holding `RaftCtl->mutex` also re-enters that spinlock: with no map entry, the inspected path would self-deadlock if initialized/triggered. [Caller](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L309-L328), [fallback](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L78-L89). Source-derived, not runtime reproduced.

## Replication, failure and lifecycle gaps
AppendEntries describes WAL as already written **or to be written**, checks prior LSN/term, then advances the separate commit cursor; it does not repair page state or enforce replay <= quorum commit. [Follower](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L346-L389). A follower-to-sender message helper explicitly leaves a send path as a stub. [Transport](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L191-L220). Becoming Raft leader broadcasts heartbeats but does not itself run PG promotion or record a new durable term boundary. [Role](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L192-L216).

Native PG SQL execution, MVCC visibility, local commit, timeline/recovery and streaming are otherwise the data path. The prototype supplies no established conflicting-tail repair, full-restart election safety, physical snapshot install, joint-membership, client retry deduplication or SQL ReadIndex. Static configured membership cannot replace §6's safe transition protocol.

## PGiraffe relevance and verification
Directly relevant **WAL + metadata**, no duplicate WAL payload: Q1–Q4/Q8–Q10/Q13–Q17/Q19. Particularly useful as a checklist of missing links: persistent terms, shared LSN-to-term history, initialization, waiters, replay/publication gates, promotion and repair. It cannot be used as evidence that simply adding Raft fields to walsender solves those questions.

Read all log helpers and core control paths, targeted RPC/transport and symbol/build call sites; no PG fork build/services/author tests run. Remaining: implement/verify wiring before runtime protocol tests; malformed framing, sender per-peer routing and crash/power-loss tests require a subsequent pass. This is a source review of an unfinished prototype, not a correctness verdict on the full AlohaDB product.

## Source/license boundary

- `Vern-AllWorks-LLC/alohadb`: public source; license evidence: [COPYRIGHT (PostgreSQL-style)](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/COPYRIGHT), [LICENSE (MIT)](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/LICENSE).
