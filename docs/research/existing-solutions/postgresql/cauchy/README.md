# wienerlabs/cauchy

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`31fea86987c43d23066e3828a7e1dae9f18509a7`](https://github.com/wienerlabs/cauchy/tree/31fea86987c43d23066e3828a7e1dae9f18509a7). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/wienerlabs--cauchy`. No upstream files changed.

## Scope decision

CRDT eventual-convergence system, not a leader/quorum Raft state machine. The inspected LWW register resolves by timestamp then node ID. No PG WAL/consensus adapter found in the tracked tree/build. Eventual convergence does not provide Raft's committed-prefix semantics.

[Decisive source](https://github.com/wienerlabs/cauchy/blob/31fea86987c43d23066e3828a7e1dae9f18509a7/src/crdt/lww_register.c#L26-L43). Bounded source/build/call-site verification only; no build, workload, daemons or author tests executed. This is an exclusion from the **PG Raft implementation** set, not a defect allegation. Log/WAL mapping, PG durability/visibility/failover, membership/bootstrap and §8 client guarantees are not implemented by the identified component; no Q1–Q20 answer should be inferred. Retain the pinned checkout and reclassify only if an actual integration branch/source appears.

## Source/license boundary

- `wienerlabs/cauchy`: public source; license evidence: [LICENSE (MIT)](https://github.com/wienerlabs/cauchy/blob/31fea86987c43d23066e3828a7e1dae9f18509a7/LICENSE).
