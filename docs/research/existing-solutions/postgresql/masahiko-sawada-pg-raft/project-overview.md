# Masahiko Sawada's pg_raft: project overview

English | [Русский](project-overview.ru.md)

[Dossier](README.md) · [Original study](../../masahiko-sawada-pg-raft.md)

`pg_raft` is an experimental PostgreSQL extension in C. It tests a [worker election and SQL RPC design](architecture-overview.md). Its [default build](#1-build-scope) cannot replicate database state. Its research value is in the [extension integration and failure cases](#2-research-value).

## 1. Build scope

The source pin is [`320d2cb89a5a971ed2b3f9430b16a5ed20344da1`](https://github.com/MasahikoSawada/pg_raft/tree/320d2cb89a5a971ed2b3f9430b16a5ed20344da1) (15 March 2023). The author marks the work [experimental](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L1-L5). The [checklist](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L29-L45) reports local communication and heartbeat checks. It lists log replication and group entry and exit as unfinished.

The [PGXS build](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/Makefile#L1-L14) builds `pg_raft.o`, `worker.o`, `comm.o` and `dslist.o`, links libpq, and installs the extension SQL. It does not link the separate `raft.c` or register a regression suite. The [setup procedure](admin-experience.md#1-setup) applies to separate writable PostgreSQL instances. A supported PostgreSQL version and production operating limits are unknown. See the [license boundary](README.md#sourcelicense-boundary) and [prior validation](experiments.md#1-prior-evidence).

**Sources:** Upstream README, Makefile, and the original study linked above.

## 2. Research value

The [study queue](../study-priorities.md#p5-diagnostic-examples-and-limited-prototypes) ranks this as a diagnostic prototype. It is an example of a PostgreSQL backend passing a network RPC to a background worker. It also shows why worker role, persisted vote, message receipt and SQL outcome need independent checks. See [the six questions](analysis-brief.md) and [design takeaways](design-takeaways.md) for these distinctions.

**Sources:** [Existing architecture recheck](architecture-analysis.md#mechanism-coverage) and [original election study](../../masahiko-sawada-pg-raft.md#election-rules-worth-testing).
