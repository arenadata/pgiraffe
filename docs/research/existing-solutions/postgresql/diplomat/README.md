# WeAreFarmGeek/diplomat

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`313f94ff2582c7eb161e2aa775182db10ad14285`](https://github.com/WeAreFarmGeek/diplomat/tree/313f94ff2582c7eb161e2aa775182db10ad14285). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/WeAreFarmGeek--diplomat`. No upstream files changed.

## Scope decision

Ruby HTTP client for Consul operator Raft endpoints. Its methods GET configuration/POST transfer-leader; they do not implement Raft or a PG storage/apply adapter. Consul's consensus is external. A Ruby dependency mentioning Raft must not be counted as a PostgreSQL consensus engine.

[Decisive source](https://github.com/WeAreFarmGeek/diplomat/blob/313f94ff2582c7eb161e2aa775182db10ad14285/lib/diplomat/raft.rb#L1-L25). Bounded source/build/call-site verification only; no build, workload, daemons or author tests executed. This is an exclusion from the **PG Raft implementation** set, not a defect allegation. Log/WAL mapping, PG durability/visibility/failover, membership/bootstrap and §8 client guarantees are not implemented by the identified component; no Q1–Q20 answer should be inferred. Retain the pinned checkout and reclassify only if an actual integration branch/source appears.

## Source/license boundary

- `WeAreFarmGeek/diplomat`: public source; license evidence: [LICENSE (BSD-style)](https://github.com/WeAreFarmGeek/diplomat/blob/313f94ff2582c7eb161e2aa775182db10ad14285/LICENSE).
