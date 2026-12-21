# Повторная проверка публичной документации

[English](closed-implementation-boundaries.md) | Русский

Проверено web tool 2026-12-18 по прежним vendor URLs. Это documentation evidence, не проверка закрытого source и не обновление версии исследования. Исходные исследования коллег сохранены.

| Кандидат / версия | Повторно подтверждённое заявление | Недоступное source proof |
|---|---|---|
| BiHA / Postgres Pro Enterprise 18 | Physical sync/async streaming; управляемые replication GUC и pg_biha state/config files; referee bootstrap может не включать user data. [Архитектура](https://postgrespro.ru/docs/enterprise/18/biha-architecture) | Durable vote/log ACK order, полные eligibility transitions, replay/publication gate и crash/install contract по source не проверены. |
| EDB PGD 6.4.0, прежняя версия сохранена | Quorum Commit допускает commit_decision=raft; все участники >=6.4.0. Durable и visible confirmation различаются. [Настройка](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/using-quorum-commit/) | Configuration semantics не раскрывают embedded Raft persistence/adapters/native visibility hooks. |
| PGD 6.4.0 lifecycle | Vendor описывает internal 2PC, local prepare без visibility, eager conflict resolution/reconciliation; guarantees требуют majority scope и рекомендуют PG17+. [Lifecycle](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/how-quorum-commit-works/) | Это transaction-decision coordination с logical replication, не установленный WAL-entry consensus. Для этих guarantees нет DEGRADE TO/weaker-than-majority scope. |
| HighGo HA / без версии | Indexed vendor page: agents передают DB state в Raft KV service; отдельный DB_HA — streaming sync/async/VIP, reconnect возвращает service. [Raft product](https://www.highgo.com/cloudPlatform/product/availability), [DB_HA](https://www.highgo.com/products-solutions/solutions/5) | Direct open не сработал, доступны search copies primary domain. Версионное соответствие, library/persistence/SQL eligibility/fence/component license не установлены. |
| Alibaba PolarDB PG Enterprise / update2026-10-12 | Data/redo на distributed storage; Parallel-RAFT обеспечивает storage replica consistency. [Enterprise architecture](https://www.alibabacloud.com/help/en/polardb/polardb-for-postgresql/what-is-polardb-pg-enterprise) | Exact implementation/durable ACK/PG MVCC boundary не раскрыты. Не открытый X-Paxos tree и не Neon/Paxos. |

EDB selector уже показывает 6.5.1; его guarantees не перенесены в6.4. Граница закрытого source — результат исследования, не correctness proof и не доказательство отсутствия функции.
