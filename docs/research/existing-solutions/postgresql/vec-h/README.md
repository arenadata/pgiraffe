# mageirakos/vec-h

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`a6b62a0e502d11301634ae4b22788db75057a442`](https://github.com/mageirakos/vec-h/tree/a6b62a0e502d11301634ae4b22788db75057a442). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/mageirakos--vec-h`. No upstream files changed.

## Scope decision

Vector-search benchmark artifact. `raft::neighbors` references refer to the GPU/ANN RAFT ecosystem with cuVS/Faiss, **not the consensus algorithm**. Separate PG/pgvector loading scripts populate benchmark data. No Raft-consensus PG integration is established.

[Decisive source](https://github.com/mageirakos/vec-h/blob/a6b62a0e502d11301634ae4b22788db75057a442/maxvec/src/maximus/indexes/faiss/faiss_index.cpp#L13-L24). Bounded source/build/call-site verification only; no build, workload, daemons or author tests executed. This is an exclusion from the **PG Raft implementation** set, not a defect allegation. Log/WAL mapping, PG durability/visibility/failover, membership/bootstrap and §8 client guarantees are not implemented by the identified component; no Q1–Q20 answer should be inferred. Retain the pinned checkout and reclassify only if an actual integration branch/source appears.

## Source/license boundary

- `mageirakos/vec-h`: public source; license evidence: no root license file identified; permission/terms not established.
