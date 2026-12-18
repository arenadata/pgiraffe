# Masahiko Sawada's pg_raft: elections in an extension

**This extension shows how to integrate and test elections.** It elects a worker role on writable PostgreSQL instances.
It does not demonstrate how to elect a recovering standby, replicate native WAL or publish SQL transactions after quorum.

Reviewed `master` at `320d2cb89a5a971ed2b3f9430b16a5ed20344da1` (15 March 2023).
This is a source review. No build, cluster test or PostgreSQL 18 compatibility test was performed.

Start with [deployment](#what-the-project-demonstrates), then check [replication](#why-an-appendentries-success-is-insufficient), [elections](#election-rules-worth-testing) and the [failure test](#physical-failover-test).

## What the project demonstrates

The author calls the project [experimental](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L1-L5).
The [checklist](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L29-L45) marks communication, node management and elections complete.
Log replication and group entry and exit remain open. The checklist reports local tests but gives no reproducible failover results.
The [build file](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/Makefile#L1-L14) registers no regression suite.
The [list test](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/dslist.c#L300-L348) checks queue operations.

| Area | Verified source behavior | Implication for the design |
| --- | --- | --- |
| Process lifetime | A [preloaded C extension registers a background worker](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L48-L78) with `BgWorkerStart_RecoveryFinished`. | [PostgreSQL 18 starts this worker in read-write state](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/bgworker.sgml#L118-L128). A physical standby needs to vote before promotion. |
| Transport | The sender [constructs a SQL RPC](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L250-L273) and [uses asynchronous libpq dispatch](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L304-L326). The receiving backend [queues the request and wakes the worker](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L497-L527). | Study the backend-to-worker handoff. Election availability would depend on database connections and worker readiness. |
| Term and vote | The [schema](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L18-L32) stores `current_term` and `voted_for` in a table. The worker [updates a heap tuple in a transaction](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351). | A read-only replica cannot use this write path. Each voter needs its own durable vote, independent of the database image it receives. |
| Log and visibility | The [log table and view](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L22-L32) store text entries and filter on `committed`. The [proposal API accepts text](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L61-L79). | Filtering message rows does not constrain MVCC snapshots of arbitrary application tables. The log index is not a native WAL record end. |

## Why an AppendEntries success is insufficient

The [heartbeat path](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L617-L625) sends an empty list.
The leader's proposal handler [opens an `#ifdef UNUSED` block](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L689-L713)
that [includes the quorum commit path](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L821-L842).
The [default build](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/Makefile#L3-L14) does not enable it.
The [follower handler](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L853-L879) can return success when the predecessor matches.
It leaves processing received entries as a comment. That reply cannot prove persistence of a new entry.

The [follower's success path](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L867-L872) shows the limit:

```c
					/* XXX: apply all received log entries */
					rpc->result.success = true;
```

**Sources:** The leader, follower and build paths above. A successful RPC here does not establish client success for a replicated transaction.

## Election rules worth testing

The worker [starts an election with its own vote](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L496-L521)
and [switches roles after a majority](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L571-L584).
Two details differ from [Raft Figure 2](https://raft.github.io/raft.pdf#page=4) and [§5.4.1](https://raft.github.io/raft.pdf#page=8).

1. **Compare the final entry term first.** The [vote predicate](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L897-L913) requires both index and term to be at least as large.
   Consider a candidate ending at `(term 8, index 100)` and a voter ending at `(term 7, index 150)`.
   Assuming all other vote conditions pass, Raft accepts the candidate. This predicate rejects it. A higher final term takes precedence over length.
2. **Advertise the durable log tail, including committed entries.** At startup the worker [loads `last_applied` from uncommitted rows only](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L294-L318)
   and [loads committed progress separately](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L320-L342).
   [RequestVote sends `last_applied` and its term](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L418-L431).
   If only committed rows exist at startup, the advertised pair starts invalid. Test this case after restart and after log recycling.

These are source-derived examples, not observed election outcomes. In the [WAL mapping](../../architecture/raft-state-mapping.md), use the last complete durable entry or the retained snapshot boundary.
Do not substitute the replay position, SQL publication horizon or CSN.

## Physical failover test

| Component | Deployment at this revision | What pgiraffe would need |
| --- | --- | --- |
| Role, RPC and queue | Stock extension design using PostgreSQL workers and libpq. SQL backends carry requests. | Reuse the queue pattern. Start voting without a writable database. |
| Group and voter state | Extension tables. [Joining inserts a group and selects the local node for update](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L498-L540). | Keep promises local. Prove when a voter change takes effect and how a repaired voter recovers the configuration. Local updates alone do not prove either rule. |
| SQL authority and physical recovery | The cited worker role and text view establish neither PostgreSQL write fencing nor automatic physical promotion. Other deployment controls are unknown. | Core must check authority, visibility, fresh snapshots, replay and promotion under the [physical WAL contract](../../architecture/extension-feasibility.md#6-implementation-choice). |

**Proposed test.** Isolate writable A from recovering B and C. With this worker start setting, B and C cannot elect each other while still in recovery.
On A, test ordinary transaction success and visibility from a second session separately. Check a fresh read after the pair takes authority.
The view predicate proves none of these properties. Before A rejoins, verify the winning history and [repair divergent files offline](../../decisions/former-primary-rejoin.md).

**Sources:** [Worker and table evidence](#what-the-project-demonstrates), [agreed safety tests](../../architecture/replication-reliability.md#7-agreed-research-scope), [fresh reads](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries).

## Research set boundary

Keep [BiHA](biha.md) for documented PostgreSQL failover behavior, [Neon](neon.md) for WAL durability and [PolarDB](polardb.md) for consensus-controlled physical replication.
Use Sawada's extension in the [extension feasibility study](../../architecture/extension-feasibility.md) for worker startup, SQL transport and election counterexamples.
Reconsider its classification if a later revision demonstrates durable physical WAL replication and safe promotion from recovery.
