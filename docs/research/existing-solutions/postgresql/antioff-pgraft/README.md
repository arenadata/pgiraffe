# antioff/pgraft

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`5f0f24a59399d815e137793f6a1b27564d1d22d2`](https://github.com/antioff/pgraft/tree/5f0f24a59399d815e137793f6a1b27564d1d22d2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/antioff--pgraft`. No upstream files changed.

## Historical pgraft fork with different apply semantics
Packaging repository contains a complete earlier C/Go extension under `pgraft/`, including vendored etcd Raft. File comparison against the pinned standalone upstream shows non-identical Go runtime, apply code, main C and module manifest. Do not copy the newer upstream's 'SQL disabled/KV-only' conclusion to this fork.

PersistentStorage wraps MemoryStorage; Ready appends entries then hard state before sending messages, but the reviewed calls discard returned storage errors. [Ready](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1781-L1828). Normal `applyEntry` advances the Go applied cursor while only logging that data is ready for a background worker; this method itself does not execute SQL. Separately, C `pgraft_apply_entry_to_postgres` parses entries and calls `SPI_execute`. **Existence of both is not proof of a complete durable worker handoff.** [Go apply](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1954-L1975), [C SQL path](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_apply.c#L75-L116).

Manual snapshot creation uses the literal payload `pgraft_snapshot_data`, not a serialized SQL database/FSM. [Snapshot](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L2641-L2668). Topology intended: command/control log + each PG's local WAL, not physical streaming consensus. SQL ordering/determinism, atomic applied cursor with SQL COMMIT, crash recovery and snapshot-state reconstruction remain unestablished. Etcd election/current-term rules do not supply those adapter properties.

Focused fork-delta review, no PGXS/Go build or tests (`pg_config` unavailable). Q1–Q4/Q8–Q10/Q13–Q17: separate historical specimen for command-before-SQL architecture, **not an alias of current upstream**. The recheck below establishes missing worker wiring; do not treat SQL replication as operational; ordinary SQL bypass, retries/dedup, reads, membership and PGDATA bootstrap also remain open. No safety guarantee inferred from README claims.

## Recheck: SQL apply is not wired into the committed-entry path

The actual SQL function is `pgraft_apply_entry_to_postgres`, not `pgraft_apply_log_entry`. A source-wide caller search finds only `pgraft_go_apply_callback` calling it. That callback's translation unit, `pgraft_go_apply.c`, is absent from `OBJS`. The built enqueue callback exists, but Go does not call it; `pgraft_dequeue_apply_entry` has no worker caller. The worker drains a different command queue. Thus the inspected build has SQL execution helpers **without a connected committed-entry delivery path**. This narrows the previous “handoff pending” assessment; it does not demonstrate operational SQL replication. [Build](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/Makefile#L1-L6), [unbuilt bridge](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_apply.c#L12-L32), [enqueue bridge](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_callbacks.c#L13-L28), [worker](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft.c#L316-L345), [queue helper](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_util.c#L426-L460).

Search scope: tracked C/Go/header sources under `pgraft`; checked `dlsym` bindings and all apply/dequeue symbol references. No runtime test. Reconstruct this missing path before reasoning about deterministic SQL, atomic effects/progress or exactly-once execution.

## Source/license boundary

- `antioff/pgraft`: public source; license evidence: no root license file identified; permission/terms not established.
