# decodeRing-core/dcdr

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`381087fb1a07cf86877056cd586409d8e79d5c8e`](https://github.com/decodeRing-core/dcdr/tree/381087fb1a07cf86877056cd586409d8e79d5c8e). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/decodeRing-core--dcdr`. No upstream files changed.

## Scope decision

An application embeds OpenRaft, but its concrete FSM type and constructed database are **SqliteDatabase**, with RocksDB Raft log storage. Optional PostgreSQL/sqlx support elsewhere is not the selected Raft state machine. The apply method starts a database transaction for mutation/audit/applied metadata; this is a useful other-database pattern, not a publicly wired PG Raft adapter at this commit.

[Decisive source](https://github.com/decodeRing-core/dcdr/blob/381087fb1a07cf86877056cd586409d8e79d5c8e/decodering-raft/src/lib.rs#L24-L78). Bounded source/build/call-site verification only; no build, workload, daemons or author tests executed. This is an exclusion from the **PG Raft implementation** set, not a defect allegation. Log/WAL mapping, PG durability/visibility/failover, membership/bootstrap and §8 client guarantees are not implemented by the identified component; no Q1–Q20 answer should be inferred. Retain the pinned checkout and reclassify only if an actual integration branch/source appears.

## Source/license boundary

- `decodeRing-core/dcdr`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/decodeRing-core/dcdr/blob/381087fb1a07cf86877056cd586409d8e79d5c8e/LICENSE).
