# qigao/turbodb

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`7b9e747b04c52f54c7305245b47a891a2909be07`](https://github.com/qigao/turbodb/tree/7b9e747b04c52f54c7305245b47a891a2909be07). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/qigao--turbodb`. Исходники проекта не изменялись.

## Решение по scope

Database/storage tooling и ORM с libpq backend. PG path — client adapter, не core WAL replication/Raft FSM. Source/build search не установил integrated Raft protocol. Storage infrastructure и PG driver сами по себе не доказывают интеграцию.

[Определяющий source](https://github.com/qigao/turbodb/blob/7b9e747b04c52f54c7305245b47a891a2909be07/orm/backends/postgresql/orm_postgres_libpq.c#L1-L35). Только bounded source/build/call-site проверка, без build/workload/daemon/авторских тестов. Исключение из **PG Raft implementations**, не обвинение в дефекте. Компонент не реализует log/WAL mapping, PG durability/visibility/failover, membership/bootstrap/§8 client guarantees; ответы Q1–Q20 не подразумеваются. Checkout сохранён; пересмотреть при появлении integration source.

## Доступность и лицензия

- `qigao/turbodb`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/qigao/turbodb/blob/7b9e747b04c52f54c7305245b47a891a2909be07/LICENSE).
