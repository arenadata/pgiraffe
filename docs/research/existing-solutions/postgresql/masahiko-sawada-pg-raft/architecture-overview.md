# Masahiko Sawada's pg_raft: architecture overview

English | [Русский](architecture-overview.ru.md)

[Dossier](README.md) · [Detailed analysis](architecture-analysis.md)

Two PostgreSQL instances exchange [worker RPCs](#1-process-and-rpc-path) through their normal SQL backends. Each instance has [local extension tables](#2-state-and-boundaries). No database replay path connects the instances.

```text
PostgreSQL A                          PostgreSQL B
Local tables <-> pg_raft worker       SQL backend -> shared queue -> pg_raft worker
                     |                    ^                               |
                     +--- libpq SQL RPC --+                           local tables

Reply: B worker sets result and wakes B backend; B backend replies to A worker.
```

## 1. Process and RPC path

The [preloaded module](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L48-L78) registers a database-connected worker. Its start condition is `BgWorkerStart_RecoveryFinished`. PostgreSQL [defines this as normal read-write state](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/bgworker.sgml#L115-L128). The worker [connects to `pg_raft.database` and starts as follower](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L1082-L1112).

The sender [constructs a SQL request](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L249-L283) and [calls `PQsendQuery`](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L303-L326). The receiving backend [enqueues the RPC in shared memory and waits](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L497-L538). After dispatch the worker [sets `called` and wakes the backend](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L1041-L1057). This is request completion; see [the separate durability checks](architecture-analysis.md#1-raft-log-and-postgresql-wal).

**Sources:** Worker registration, PostgreSQL worker documentation and RPC paths linked above.

## 2. State and boundaries

The [SQL schema](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L6-L32) separates local group/node configuration, term/vote state and text rows. The worker [reconstructs in-memory state on startup](architecture-analysis.md#state-failures-and-recovery). An ordinary PostgreSQL transaction can persist a local table change. It does not establish a remote append, quorum commitment or a replay position.

Leader, candidate and follower are [worker roles](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L127-L155). The role switch changes state, logs and process display. It does not change write authority for normal SQL or start physical recovery.

**Sources:** Extension SQL schema, role switch and [prior crash-window analysis](architecture-analysis.md#crasherror-windows).
