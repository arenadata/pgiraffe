# MasahikoSawada/pg_raft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `320d2cb89a5a971ed2b3f9430b16a5ed20344da1`. Scope: source trace, not product certification.

The executable PGXS path links pg_raft.o, worker.o, comm.o and dslist.o; separate raft.c is not linked. Preload registers a database-connected worker starting at RecoveryFinished. RPCs travel over libpq SQL calls into comm's shared-memory queue, then the worker dispatches them. Unlike Orochi, an actual backend/worker message bridge exists. It is not physical standby election: a server still in recovery cannot run the writable catalog worker.

Ordinary tables hold node term/vote columns and text log rows, but the vote-column replacement is broken as detailed below. Worker volatile group state is reconstructed from those tables. Startup loads last-entry term/index from uncommitted rows separately from committed progress; committed-only history can advertise an invalid tail. Term tuple updates use local PG WAL; vote replacement is missing. ACK transaction settings/order remain independently untested.

The operational limit is explicit: leader proposal processing is under UNUSED, while follower AppendEntries reaches an XXX for actual append and can still return success on a matching predecessor. No command payload has thereby become a durable replicated log. Vote freshness uses term>= AND index>= rather than term-first ordering: candidate term8/index100 vs term7/index150 is rejected despite being fresher by Raft. This restricts liveness; it alone is not a safety violation.

SQL catalog persistence and queue wiring are meaningful independent mechanisms, but a full append/commit/FSM apply and snapshot installation are absent from this built prototype. Peer catalog edits do not demonstrate §6 membership. Native SQL effects, reads, 2PC outcome resolution, physical promotion, divergent-page repair and client dedup are not supplied by the message tables. Preserve this distinction rather than treating unbuilt raft.c as a completed alternate engine.

**2026-12-18 independent correction: vote column is not replaced.** `Nattrs_node_state=2`, with current_term attribute1 and voted_for attribute2. `bool replaces[2]={true}` initializes `{true,false}`. Consequently `heap_modify_tuple` replaces the term but retains the old vote, despite computing `values[voted_for]`. The actual vote handler updates memory and calls `save_node_state`; the updater starts/commits its own PG transaction only when none is already active. Dispatch later publishes `req->called` and sets the caller latch. Startup reads the persisted voted_for field back. Thus even a successfully committed update does not persist the newly granted vote. The enclosing-transaction/ACK timing remains a separate question, but cannot repair this missing column replacement. This is a source-level defect in the pinned prototype, independently corroborated against the native tuple API; no PostgreSQL double-vote or power-loss experiment was executed. The official PG16 source link verifies the API contract, not the extension's target runtime version. [column layout](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.h#L32-L34), [updater](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351), [startup reader](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L275-L305), [vote caller](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L901-L915), [save helper](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L378-L391), [dispatch completion](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L1030-L1061), [native heap_modify_tuple API](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/access/common/heaptuple.c#L1189-L1236)

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Term / vote / node configuration | Ordinary PG tables and worker memory | updater replaces term only; voted_for replacement flag false | Startup reloads old vote; successful PG tuple commit cannot persist the omitted vote update |
| Text log / committed rows / advertised tail | PG log tables and worker startup queries | Startup loads uncommitted tail separately from committed progress | Committed-only rows can produce invalid advertised tail; no complete log snapshot |
| Incoming RPC queue | comm shared-memory queue written by SQL/libpq calls | Enqueue then worker dispatch; queue is not the durable log | Queue loss is separate from PG table recovery; physical standby cannot run writable RecoveryFinished worker |
| Replicated effect / applied progress | Built worker path | Leader proposal under UNUSED; follower actual append XXX | Complete replicated SQL apply/progress and member/data snapshot absent |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| process bridge | libpq SQL -> shared queue -> worker | established |
| vote persistence | actual handler calls updater, but voted_for replacement flag is false | absent correct vote-column persistence; source-level |
| replicated append | UNUSED proposal; follower append XXX | absent completed path |
| freshness | term AND index; rejects valid fresher shorter candidate | partial / liveness restriction |
| §6/§7/§8 | no completed data/member/client lifecycle | absent |

Statuses apply to the stated paths, not product certification. Uninspected library behavior is not promoted to an established guarantee.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | Sequential API indexes, not record-end LSN. |
| Q3 | Protocol term separate from timeline; native promotion mapping absent. |
| Q4 | PG table term update is real; vote-column replacement is missing despite transaction/ACK success. |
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

- [Makefile:1–12](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/Makefile#L1-L12)
- [pg_raft.c:49–78](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L49-L78)
- [comm.c:1–20](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L1-L20)
- [comm.c:250–282](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L250-L282)
- [pg_raft.c:310–351](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351)
- [worker.c:290–342](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L290-L342)
- [worker.c:690–715](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L690-L715)
- [worker.c:850–920](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L850-L920)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| matching predecessor → success | new entry append remains XXX | response cannot attest new command persistence |
| committed-only table → restart | committed rows durable; uncommitted tail query empty | advertised last-entry pair can be invalid |
| queue receipt → worker process loss | shared queue not a durable command log | SQL RPC acceptance separate from durable protocol action |
