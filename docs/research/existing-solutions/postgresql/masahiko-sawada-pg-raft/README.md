# MasahikoSawada/pg_raft

English | [Русский](README.ru.md)

This historical C extension demonstrates worker elections over SQL RPC. Its default build does not replicate a command log or PostgreSQL WAL.

**Basis:** source recheck, 2026-12-18; [`320d2cb89a5a971ed2b3f9430b16a5ed20344da1`](https://github.com/MasahikoSawada/pg_raft/tree/320d2cb89a5a971ed2b3f9430b16a5ed20344da1). The dossier adds evidence from the same pin. No upstream files changed.

- [Project overview](project-overview.md): scope, build and evidence status.
- [Analysis brief](analysis-brief.md): seven answers at a glance. [Adoption](adoption.md): warehouse checks and migration limits.
- [Architecture overview](architecture-overview.md): processes, RPC and local state.
- [Architecture analysis](architecture-analysis.md#six-analysis-questions): six detailed answers and prior source findings.
- [User experience](user-experience.md): SQL sessions, failover and lost replies.
- [Administration experience](admin-experience.md): setup, diagnosis and recovery.
- [Design takeaways](design-takeaways.md): what to reuse, reject and verify for pgiraffe.
- [Experiments](experiments.md): prior evidence and proposed checks.
- [Original study](../../masahiko-sawada-pg-raft.md): election and PostgreSQL extension evidence.

## Finding

Local recheck of the [existing study](../../masahiko-sawada-pg-raft.md): an election/extension prototype, not native WAL consensus. The Makefile builds `worker.c` and `comm.c`; the separate `raft.c` is not a built protocol path. SQL/libpq calls hand RPCs to a worker. [comm.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L250-L282)

## State and execution

Term/vote columns and text entries live in SQL tables, but the tuple updater replaces only term: `replaces[2]={true}` leaves voted_for unchanged. A successful PG COMMIT therefore does not persist a newly granted vote. See the [independent correction](architecture-analysis.md); no PG restart/double-vote test was run. This is not replication of PG WAL through Raft. A filtered `committed` log view concerns only those message rows. The worker starts at `BgWorkerStart_RecoveryFinished` and requires a database connection: this design cannot directly elect a physical standby still in recovery. [pg_raft.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351) [pg_raft--1.0.sql](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L18-L32) [pg_raft.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L49-L78)

The leader proposal path is inside `#ifdef UNUSED`; the follower append path leaves applying received entries as an XXX comment, yet can return success when the predecessor matches. That response cannot establish persistence of a newly replicated command. A complete append/commit/apply pipeline and safe snapshot/membership path are not established. [worker.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L690-L715) [worker.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L850-L920)

The [startup recheck](architecture-analysis.md#1-raft-log-and-postgresql-wal) identifies a row and column mismatch when reading a populated log. Separately, [`propose_message` returns `true` after a completed queue call](architecture-analysis.md#6-log-unit-producer-and-apply) without checking the worker's `success` result.

## Comparison with Figure 2

Vote eligibility requires both candidate term and index to be at least local values, rather than lexicographic term-first comparison. Candidate `(term 8,index 100)` versus voter `(term 7,index 150)` is incorrectly rejected under otherwise eligible conditions: this is a liveness restriction, not by itself a safety counterexample. [Vote predicate](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L850-L920).

On committed-only history, the first startup query sets invalid last-entry fields. The next query can fail before the worker sends RequestVote. An invalid advertised tail is conditional on reaching that send path. [Startup and send evidence](architecture-analysis.md#1-raft-log-and-postgresql-wal).

Native arbitrary-SQL visibility, physical promotion, divergent-page repair, bootstrap and client retry/deduplication do not follow from these tables/RPC names. No `ReadIndex`-protected SQL route was established.

## Validation and relevance

Source review only; no extension build or election test was run. Useful for worker/RPC plumbing and negative election examples, not evidence that PGiraffe Q1–Q10 or Q11–Q20 are solved. Next tests: committed-only startup, canonical freshness ordering, append success with a nonempty payload, and durable vote before response. Missing functionality matches an unfinished prototype; it is not assessed as a production failure.

## Source/license boundary

- `MasahikoSawada/pg_raft`: public source; license evidence: no root license file identified; permission/terms not established.
