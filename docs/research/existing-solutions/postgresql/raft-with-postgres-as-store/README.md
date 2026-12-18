# ArturMarekNowak/RaftWithPostgresAsStore

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`15c76f2c51959d05bceaa641acccdbff7d26c2b2`](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/tree/15c76f2c51959d05bceaa641acccdbff7d26c2b2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/ArturMarekNowak--RaftWithPostgresAsStore`. No upstream files changed.

## Architecture and log mapping

HashiCorp Raft 1.7.3 is constructed with one PostgresAccessor serving FSM, LogStore, StableStore and SnapshotStore. Each service persists local application/log tables through GORM. This is Raft backed by PostgreSQL, not consensus over the database’s physical WAL. Startup unconditionally requests a singleton bootstrap; joining and existing-state behavior need validation.

[setup/raft.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/setup/raft.go#L13-L40) [internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L127-L168)

## Storage contract failures

StableStore.SetUint64 performs UPDATE/CREATE but ignores database errors and returns nil. Figure 2 requires an actual durable vote before acknowledgement; this adapter can claim success after failed persistence. Get allocates an empty byte slice and passes it to binary.LittleEndian.PutUint64, which cannot encode eight bytes there. Set interprets arbitrary StableStore bytes as uint64, violating the generic byte-value interface. These are source-established paths; no live PostgreSQL test was executed.

[internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L176-L215)

## Apply, recovery and client boundary

FSM Apply updates/inserts application rows but ignores errors and has no atomic durable applied-progress transaction. Snapshot/Create/Open/Restore and DeleteRange panic as unimplemented. Therefore snapshot catch-up, compaction and robust restart are incomplete regardless of the library’s normal protocol. PG local commit durability is configuration-dependent; the adapter does not force its settings. Native SQL/walsender/recovery/promote/pg_rewind and PG-driver sessions are not governed by this command API. Missing replies need retry/outcome policy not supplied by an upsert alone.

[internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L49-L113) [internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L171-L174)

## Assessment

Source review only; no build or DB test. Study the storage-interface failure examples for Q4/Q8/Q9 and atomic apply for Q16, but do not use this as a completed WAL-Raft solution. Test failed stable writes, restart/Get, snapshot request and crash between application effect and progress. Deep review pinned HashiCorp1.7.3 and traced its actual candidate-byte vote persistence callers; no full library audit or live PG test was performed.

## Source/license boundary

- `ArturMarekNowak/RaftWithPostgresAsStore`: public source; license evidence: no root license file identified; permission/terms not established.
