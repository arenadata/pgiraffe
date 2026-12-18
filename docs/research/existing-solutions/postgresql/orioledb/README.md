# orioledb/orioledb

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`a9c794eb2e9a9dad11af52807b7fead8d3dea14e`](https://github.com/orioledb/orioledb/tree/a9c794eb2e9a9dad11af52807b7fead8d3dea14e). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/orioledb--orioledb`. No upstream files changed.

## Replication-friendly storage, no Raft engine in this checkout
README says the row-level WAL architecture is optimized for future Raft replication; this is a design/applicability statement, not an implemented Raft protocol. [Exact claim](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/README.md#L32-L35). Source/build inspection finds row-level WAL generation and parallel recovery, but no Raft log/vote/term/current-term commitment implementation. Native code calls PG logging primitives; undo and row-level representation are meaningful storage differences from heap WAL, not automatically a consensus layer. [WAL source](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/src/recovery/wal.c#L14-L64).

Topology established: OrioleDB row-level logging carried through PostgreSQL WAL/recovery machinery; no second Raft log or durable consensus metadata identified. Q1–Q3/Q8/Q13–Q17: potentially relevant undo/parallel-apply substrate, but snapshots, membership, leader fencing, client retries and SQL ReadIndex need an actual consensus integration. Native storage/SQL correctness is outside this bounded check.

Verified README against tracked source/build symbols; no build/tests/services run, and the user's working OrioleDB/Postgres checkout was not changed. Keep as a **storage-engine candidate**, not an existing complete Raft-for-PG implementation. Next: if a separate replication branch/repository is provided, pin and analyze it; do not infer hidden code from future-tense architecture.

## Source/license boundary

- `orioledb/orioledb`: public source; license evidence: [LICENSE-APACHE.txt (Apache-2.0)](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/LICENSE-APACHE.txt), [LICENSE-POSTGRESQL.txt (PostgreSQL-style)](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/LICENSE-POSTGRESQL.txt).
