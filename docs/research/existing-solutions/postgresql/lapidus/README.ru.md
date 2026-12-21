# JarvusInnovations/lapidus

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`8140a6ca7d2ab46b97523726425093165a9f9435`](https://github.com/JarvusInnovations/lapidus/tree/8140a6ca7d2ab46b97523726425093165a9f9435). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/JarvusInnovations--lapidus`. Исходники проекта не изменялись.

## Решение по scope

Node.js CDC worker создаёт PostgresLogicalReceiver и передаёт decoded changes plugins. Это logical CDC consumer. Source/package inspection не установил Raft protocol/durable elections/quorum apply. PG WAL/replication находятся upstream consumer, не под управлением Raft.

[Определяющий source](https://github.com/JarvusInnovations/lapidus/blob/8140a6ca7d2ab46b97523726425093165a9f9435/src/postgresql-worker.js#L1-L44). Только bounded source/build/call-site проверка, без build/workload/daemon/авторских тестов. Исключение из **PG Raft implementations**, не обвинение в дефекте. Компонент не реализует log/WAL mapping, PG durability/visibility/failover, membership/bootstrap/§8 client guarantees; ответы Q1–Q20 не подразумеваются. Checkout сохранён; пересмотреть при появлении integration source.

## Доступность и лицензия

- `JarvusInnovations/lapidus`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/JarvusInnovations/lapidus/blob/8140a6ca7d2ab46b97523726425093165a9f9435/LICENSE).
