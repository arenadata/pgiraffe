# qigao/turbodb

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`7b9e747b04c52f54c7305245b47a891a2909be07`](https://github.com/qigao/turbodb/tree/7b9e747b04c52f54c7305245b47a891a2909be07). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/qigao--turbodb`. No upstream files changed.

## Scope decision

Database/storage tooling and ORM with a PostgreSQL libpq backend. The checked PG path is a client adapter, not PostgreSQL core WAL replication or a Raft FSM. Source/build searches did not establish an integrated Raft protocol; having both storage infrastructure and a PG driver is insufficient evidence.

[Decisive source](https://github.com/qigao/turbodb/blob/7b9e747b04c52f54c7305245b47a891a2909be07/orm/backends/postgresql/orm_postgres_libpq.c#L1-L35). Bounded source/build/call-site verification only; no build, workload, daemons or author tests executed. This is an exclusion from the **PG Raft implementation** set, not a defect allegation. Log/WAL mapping, PG durability/visibility/failover, membership/bootstrap and §8 client guarantees are not implemented by the identified component; no Q1–Q20 answer should be inferred. Retain the pinned checkout and reclassify only if an actual integration branch/source appears.

## Source/license boundary

- `qigao/turbodb`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/qigao/turbodb/blob/7b9e747b04c52f54c7305245b47a891a2909be07/LICENSE).
