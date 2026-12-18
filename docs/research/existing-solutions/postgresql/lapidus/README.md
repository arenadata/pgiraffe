# JarvusInnovations/lapidus

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`8140a6ca7d2ab46b97523726425093165a9f9435`](https://github.com/JarvusInnovations/lapidus/tree/8140a6ca7d2ab46b97523726425093165a9f9435). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/JarvusInnovations--lapidus`. No upstream files changed.

## Scope decision

Node.js change-data-capture worker constructs PostgresLogicalReceiver and forwards decoded changes to plugins. It is a logical CDC consumer; source-path/package inspection did not establish a Raft protocol, durable election state or quorum apply. PG replication/WAL exists upstream of this consumer, not as a Raft-controlled history.

[Decisive source](https://github.com/JarvusInnovations/lapidus/blob/8140a6ca7d2ab46b97523726425093165a9f9435/src/postgresql-worker.js#L1-L44). Bounded source/build/call-site verification only; no build, workload, daemons or author tests executed. This is an exclusion from the **PG Raft implementation** set, not a defect allegation. Log/WAL mapping, PG durability/visibility/failover, membership/bootstrap and §8 client guarantees are not implemented by the identified component; no Q1–Q20 answer should be inferred. Retain the pinned checkout and reclassify only if an actual integration branch/source appears.

## Source/license boundary

- `JarvusInnovations/lapidus`: public source; license evidence: [LICENSE (MIT)](https://github.com/JarvusInnovations/lapidus/blob/8140a6ca7d2ab46b97523726425093165a9f9435/LICENSE).
