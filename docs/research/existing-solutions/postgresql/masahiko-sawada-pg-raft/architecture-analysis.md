# MasahikoSawada/pg_raft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

[Dossier](README.md) · [Architecture diagram](architecture-overview.md) · [Brief answers](analysis-brief.md) · [Six detailed answers](#six-analysis-questions)

2026-12-18; source pin `320d2cb89a5a971ed2b3f9430b16a5ed20344da1`. Scope: source trace, not product certification.

The executable PGXS path links pg_raft.o, worker.o, comm.o and dslist.o; separate raft.c is not linked. Preload registers a database-connected worker starting at RecoveryFinished. RPCs travel over libpq SQL calls into comm's shared-memory queue, then the worker dispatches them. Unlike Orochi, an actual backend/worker message bridge exists. It is not physical standby election: a server still in recovery cannot run the writable catalog worker.

Ordinary tables hold node term/vote columns and text log rows, but the vote-column replacement is broken as detailed below. The worker reconstructs volatile group state from local tables. The [startup queries](#1-raft-log-and-postgresql-wal) separate the intended tail from committed progress. Committed-only history first sets invalid tail fields; the next read can fail before RequestVote. Term tuple updates use local PG WAL; vote replacement is missing. ACK transaction settings/order remain independently untested.

The operational limit is explicit: leader proposal processing is under UNUSED, while follower AppendEntries reaches an XXX for actual append and can still return success on a matching predecessor. No command payload has thereby become a durable replicated log. Vote freshness uses term>= AND index>= rather than term-first ordering: candidate term8/index100 vs term7/index150 is rejected despite being fresher by Raft. This restricts liveness; it alone is not a safety violation.

SQL catalog persistence and queue wiring are meaningful independent mechanisms, but a full append/commit/FSM apply and snapshot installation are absent from this built prototype. Peer catalog edits do not demonstrate §6 membership. Native SQL effects, reads, 2PC outcome resolution, physical promotion, divergent-page repair and client dedup are not supplied by the message tables. Preserve this distinction rather than treating unbuilt raft.c as a completed alternate engine.

**2026-12-18 independent correction: vote column is not replaced.** `Nattrs_node_state=2`, with current_term attribute1 and voted_for attribute2. `bool replaces[2]={true}` initializes `{true,false}`. Consequently `heap_modify_tuple` replaces the term but retains the old vote, despite computing `values[voted_for]`. The actual vote handler updates memory and calls `save_node_state`; the updater starts/commits its own PG transaction only when none is already active. Dispatch later publishes `req->called` and sets the caller latch. Startup reads the persisted voted_for field back. Thus even a successfully committed update does not persist the newly granted vote. The enclosing-transaction/ACK timing remains a separate question, but cannot repair this missing column replacement. This is a source-level defect in the pinned prototype, independently corroborated against the native tuple API; no PostgreSQL double-vote or power-loss experiment was executed. The official PG16 source link verifies the API contract, not the extension's target runtime version. [column layout](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.h#L32-L34), [updater](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351), [startup reader](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L275-L305), [vote caller](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L901-L915), [save helper](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L378-L391), [dispatch completion](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L1030-L1061), [native heap_modify_tuple API](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/access/common/heaptuple.c#L1189-L1236)

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Term / vote / node configuration | Ordinary PG tables and worker memory | updater replaces term only; voted_for replacement flag false | Startup reloads old vote; successful PG tuple commit cannot persist the omitted vote update |
| Text log / committed rows / intended tail | PG log tables and worker startup queries | Startup queries the uncommitted tail and committed progress separately | Committed-only rows leave invalid tail fields after the first query. The second query can fail before a vote request. No complete log snapshot. |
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
| committed-only table → restart | committed rows durable; first query sets invalid tail fields | The committed-progress read can fail before any RequestVote. An invalid tail at startup is not an observed RPC. |
| queue receipt → worker process loss | shared queue not a durable command log | SQL RPC acceptance separate from durable protocol action |

## Six analysis questions

The answers below extend the prior source review. The [project overview](project-overview.md#1-build-scope) identifies the pin and default build. The [original study](../../masahiko-sawada-pg-raft.md#6-four-architecture-questions) covers the initial four questions.

### 1. Raft log and PostgreSQL WAL

| Boundary | Source behavior in this prototype | What it establishes |
| --- | --- | --- |
| Received / log head | The shared-memory queue accepts RPCs. Startup queries uncommitted SQL rows for `last_applied` and term. It sets both fields invalid if that query returns no row. | Queue receipt is volatile. The worker uses these fields as last-entry coordinates. They do not measure apply. |
| Raft commit barrier | Startup separately queries committed rows for `commit_index` and `commit_term`. The populated branch has the read defect below. The disabled proposal code would mark rows committed after collecting replies. | No working quorum commit frontier. The view shows rows flagged committed according to normal local MVCC. |
| Raft apply barrier | The follower compares the predecessor to its last-entry fields. It can set `success` while entry processing is still a comment. | No completed apply path for text commands. There is also no PostgreSQL standby replay frontier governed by Raft. |

**Additional source finding:** the [uncommitted-row query](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L294-L318) selects `term, index`. It uses column `1` for the index read. The [committed-row path](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L320-L342) repeats that column error. Both index reads also use row `[1]` after requiring one result. Those populated branches can fail before the worker starts its election loop.

With committed-only history, the first query sets `last_applied` and `last_applied_term` to invalid values. The second query can then fail at the committed index read. If startup succeeds and these fields remain invalid when the worker [builds a RequestVote](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L418-L431), the request carries an invalid tail. This is the condition for the [prior committed-only startup inference](../../masahiko-sawada-pg-raft.md#election-rules-worth-testing). No outgoing request was observed.

Locally committed extension rows use ordinary PostgreSQL WAL. No Raft code on this path caps WAL delivery or replay, holds `XLogFlush` or waits on an application COMMIT. There is no mapping from a Raft index to a WAL LSN or timeline. There is no repair path for PostgreSQL data or pages affected by a rejected history. See [the original physical-failover analysis](../../masahiko-sawada-pg-raft.md#physical-failover-test).

**Sources:** Startup links above; [proposal and AppendEntries limits](../../masahiko-sawada-pg-raft.md#why-an-appendentries-success-is-insufficient); [state, failures and recovery](#state-failures-and-recovery).

### 2. Client operation after a primary change

The worker needs a [majority of its configured node count](../../masahiko-sawada-pg-raft.md#election-rules-worth-testing) to become leader. That path [changes worker state and diagnostics](architecture-overview.md#2-state-and-boundaries). Peer reconnection [opens RPC connections](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L193-L231). It cannot redirect application connections. The recovery start condition also excludes voters that are still physical standbys.

No client endpoint, automatic SQL promotion, SQL write fence, connection migration, or transaction outcome service is shown. Thus a worker election alone does not establish a PostgreSQL primary change. If an external system terminates the SQL session, the client must reconnect and restore session context. If it loses a COMMIT reply, distinguish a known rollback from an unknown outcome. See [user scenarios](user-experience.md#2-connection-loss-and-unknown-commit).

**Sources:** [Original failover answer](../../masahiko-sawada-pg-raft.md#6-four-architecture-questions); [process and RPC path](architecture-overview.md#1-process-and-rpc-path).

### 3. Initial state and catch-up

The [documented setup](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L7-L27) installs the extension on an independently initialized PostgreSQL server. The [worker startup](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L253-L285) reads local identity, group peers, term and vote, or initializes missing term/vote state. This is local process recovery, with the [vote update defect](#state-failures-and-recovery).

The disabled sender leaves `next_index` catch-up [as a comment](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L724-L738). No follower append loop, InstallSnapshot, base image transfer, log-retention boundary or handoff position is present in the traced path. Copying a database could also copy local voter identity and term/vote rows. Treat that as a design hazard inferred from the schema. No supported copy, rejoin or gap-free recovery procedure is shown.

**Sources:** Setup and startup links above; [original initial-state answer](../../masahiko-sawada-pg-raft.md#6-four-architecture-questions); [log-unit and apply path](#6-log-unit-producer-and-apply).

### 4. Live membership

[`create_join_group`](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L498-L520) inserts a group row. It can [set the local node's group ID](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L526-L561). The [test helper](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L567-L577) inserts a local peer record. The worker [reloads peers for the local group](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L158-L194). At election start it [counts the peer list plus itself](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L496-L521) and [requires strictly more than half](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L571-L584).

A partial set of local edits can leave workers with different denominators. That is an inference from the local list and count, not a measured split election. No agreed configuration entry, learner promotion, transition quorum or rollback is shown. The code does not define when a new node gains a globally agreed vote, when an unavailable node loses it, or how removal of the leader completes. [Initial state transfer](#3-initial-state-and-catch-up) is also absent.

**Sources:** Group and worker code above; [upstream join and leave checklist](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L29-L45).

### 5. Replication modes and transport

| Mode or path | Inter-node data and acknowledgement | Built-in replication or SyncRep |
| --- | --- | --- |
| Default build | Workers invoke custom SQL RPCs over libpq. RequestVote exchanges election information. The leader sends AppendEntries with no entries as heartbeats. Worker dispatch can return a protocol result. | No physical or logical replication on this path. No synchronous or asynchronous PG standby mode and no native SyncRep wait tied to the RPC. |
| Code under `UNUSED` | The proposal sketch attempts local text append, sends a payload, counts results and flags local rows. The matching follower path has no entry append. | No supported alternate mode. No physical or logical PG stream, and no observed durable quorum or SQL COMMIT barrier. |

Asynchronous libpq dispatch describes RPC scheduling; it does not define asynchronous database replication. PostgreSQL transactions, shared memory and the SQL protocol provide local storage and message plumbing. No independent data stream and no completed control-state replication protocol are established.

**Sources:** [RPC path](architecture-overview.md#1-process-and-rpc-path); [empty heartbeats and disabled quorum path](../../masahiko-sawada-pg-raft.md#why-an-appendentries-success-is-insufficient).

### 6. Log unit, producer and apply

The intended log unit is one caller-supplied text message. The [SQL declaration](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L61-L79) accepts one `text` in `propose_message` and a list of `text` values in AppendEntries. A proposal places the message in the local RPC. The [disabled leader handler](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L689-L713) would append a row with term and index. The [append helper](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L386-L418) sets `committed=false` for an insert. Its separate [commit helper](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L354-L384) sets the flag through an index. Neither helper executes the message as SQL.

The [receiver unpacks the text array](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L568-L586) and [copies its values into the queued request](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L596-L621). At a [matching predecessor](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L867-L872), the follower can return success without storing that batch. The caller side has a separate result gap: [`propose_message`](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L713-L719) collects `success` from the worker but returns `true` when the queue call completes:

```c
	ret = CommReceiverCallRPC((RaftRPCRequest *) rpc, &dummy_term, &success);

	if (!ret)
		ereport(ERROR,
				(errmsg("could not propose a new message")));

	PG_RETURN_BOOL(true);
```

Its return value is not a replication result.

The [schema and view](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L22-L32) give no mapping from a row to a SQL statement, a transaction, a page, a logical change or a WAL byte range. The intended consensus object is a text log; the built implementation does not complete agreement on that log. The verified work concerns elections in the extension, with the [vote persistence and freshness limitations](#mechanism-coverage).

**Sources:** Proposal, storage, receiver and follower ranges above; [original deployment and log evidence](../../masahiko-sawada-pg-raft.md#what-the-project-demonstrates).
