# sealdb/metatroni


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`46b39a64a23dff843337632d52b87d3cbc078d88`](https://github.com/sealdb/metatroni/tree/46b39a64a23dff843337632d52b87d3cbc078d88). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/sealdb--metatroni`. No upstream files changed.

**Update 2026-12-18:** Fork diff identifies missing newer quorum_catchup_required/_stricter_sync/catch-up branch. A conditional old-ACK-set transition needs its own readiness proof; absence of that newer guard alone is not reproduced data loss. PySyncObj floor evidence is version-scoped; no fork runtime tests.

## Patroni family: bounded fork review
Fork extends Patroni to additional database engines; its PG HA path still uses the Patroni model. Embedded Raft adapter imports PySyncObj and configures `.journal/.dump` with dynamic membership. [Storage wiring](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/dcs/raft.py#L126-L148). It replicates DCS KV/CAS/TTL, not SQL/WAL. Compared with our pinned Patroni, this adapter lacks the newer custom PySyncObj timeout-validation and snapshot-fork configuration additions. This was verified by local file diff, not by assuming identical ancestry.

PG quorum-sync, demotion and rewind paths remain distinct from control consensus; [quorum transition entry](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/ha.py#L931-L955). Use [Patroni's architectural dossier](../patroni-raft/README.md) for the common model, **not as a proof that every newer fix is in this fork**. No second database-data Raft protocol was established.

Control log/snapshot protect DCS state; physical PG WAL/replay/MVCC and native sync acknowledgements protect user data under the configured HA policy. Voter membership, sync membership and PG clone are separate. SQL dedup/read barriers and session continuity do not follow from the adapter. Q4/Q8–Q10/Q13–Q17: relevant fork comparison; Q1–Q3/Q19 unchanged in the common architecture.

## Source/license boundary

- `sealdb/metatroni`: public source; license evidence: [LICENSE (MIT)](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/LICENSE).
