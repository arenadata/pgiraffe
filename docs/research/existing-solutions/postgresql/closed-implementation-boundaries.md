# Public documentation boundary recheck

English | [Русский](closed-implementation-boundaries.ru.md)

Checked 2026-12-18 with the web tool against existing vendor URLs. This is documentation evidence, not source validation or a current-version upgrade. Original colleague studies remain unchanged.

| Candidate / reviewed version | Reverified public claim | Unavailable implementation proof |
|---|---|---|
| BiHA / Postgres Pro Enterprise 18 | Physical sync/async streaming; controlled replication GUCs and pg_biha state/config files; referee bootstrap can omit user data. [Architecture](https://postgrespro.ru/docs/enterprise/18/biha-architecture) | Durable vote/log ACK order, complete eligibility transitions, replay/publication gate and full crash/install contract remain unverified from source. |
| EDB PGD 6.4.0, deliberately retaining reviewed version | Quorum Commit syntax permits commit_decision=raft; all participants must run >=6.4.0. Durable and visible confirmation modes differ. [Using Quorum Commit](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/using-quorum-commit/) | Public configuration semantics do not expose exact embedded Raft persistence/adapters or native visibility hooks. |
| PGD 6.4.0 lifecycle | Vendor describes internal 2PC, local prepare without visibility, eager conflict resolution and reconciliation; documented guarantees assume a majority scope and recommend PG17+. [Lifecycle](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/how-quorum-commit-works/) | This is transaction-decision coordination over logical replication, not established WAL-entry consensus. No DEGRADE TO or weaker-than-majority scope for those guarantees. |
| HighGo HA / unversioned | Vendor indexed page identifies agents reporting DB state to a Raft KV service. Separate indexed DB_HA page describes streaming sync/async and VIP movement, with reconnect restoring service. [Raft product](https://www.highgo.com/cloudPlatform/product/availability), [DB_HA](https://www.highgo.com/products-solutions/solutions/5) | Direct web opens failed; primary-domain search copies were accessible. No release-to-release equivalence, library, persistence, SQL eligibility/fence proof or exact component license established. |
| Alibaba PolarDB PostgreSQL Enterprise / page updated 2026-10-12 | Vendor locates data/redo on distributed storage and names Parallel-RAFT for storage replica consistency. [Enterprise architecture](https://www.alibabacloud.com/help/en/polardb/polardb-for-postgresql/what-is-polardb-pg-enterprise) | Does not disclose exact storage protocol implementation, durable ACK details or PG MVCC/publication boundary. Not the independently inspected open X-Paxos tree and not Neon/Paxos. |

The EDB version selector now also lists 6.5.1; this recheck does not transfer6.5 guarantees into6.4. Closed protocol boundaries are valid research outcomes, not proofs of correctness and not evidence that a feature is absent.
