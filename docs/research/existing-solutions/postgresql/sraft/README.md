# X3no21/SRAFT

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`b06f74bdab0a3a9d6616e1bd26a020a5113490a0`](https://github.com/X3no21/SRAFT/tree/b06f74bdab0a3a9d6616e1bd26a020a5113490a0). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/X3no21--SRAFT`. No upstream files changed.

## Scope decision

Raft-style ESP32 authentication/PUF firmware; PostgreSQL is used by the monitoring/measurement server as an ordinary SQLAlchemy logging database. Firmware consensus does not replicate that PostgreSQL WAL or transactions. Keep the research protocol separate from the telemetry sink.

[Decisive source](https://github.com/X3no21/SRAFT/blob/b06f74bdab0a3a9d6616e1bd26a020a5113490a0/scripts/server/monitoring_server.py#L28-L40). Bounded source/build/call-site verification only; no build, workload, daemons or author tests executed. This is an exclusion from the **PG Raft implementation** set, not a defect allegation. Log/WAL mapping, PG durability/visibility/failover, membership/bootstrap and §8 client guarantees are not implemented by the identified component; no Q1–Q20 answer should be inferred. Retain the pinned checkout and reclassify only if an actual integration branch/source appears.

## Source/license boundary

- `X3no21/SRAFT`: public source; license evidence: [LICENSE (MIT)](https://github.com/X3no21/SRAFT/blob/b06f74bdab0a3a9d6616e1bd26a020a5113490a0/LICENSE).
