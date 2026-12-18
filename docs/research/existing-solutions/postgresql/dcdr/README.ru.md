# decodeRing-core/dcdr

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`381087fb1a07cf86877056cd586409d8e79d5c8e`](https://github.com/decodeRing-core/dcdr/tree/381087fb1a07cf86877056cd586409d8e79d5c8e). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/decodeRing-core--dcdr`. Исходники проекта не изменялись.

## Решение по scope

Application встраивает OpenRaft, но concrete FSM/созданная БД — **SqliteDatabase**, Raft log в RocksDB. Optional PostgreSQL/sqlx в других модулях не является выбранной Raft FSM. Apply открывает транзакцию для mutation/audit/applied metadata. Полезный пример для other-database research, не подключённый PG Raft adapter этой ревизии.

[Определяющий source](https://github.com/decodeRing-core/dcdr/blob/381087fb1a07cf86877056cd586409d8e79d5c8e/decodering-raft/src/lib.rs#L24-L78). Только bounded source/build/call-site проверка, без build/workload/daemon/авторских тестов. Исключение из **PG Raft implementations**, не обвинение в дефекте. Компонент не реализует log/WAL mapping, PG durability/visibility/failover, membership/bootstrap/§8 client guarantees; ответы Q1–Q20 не подразумеваются. Checkout сохранён; пересмотреть при появлении integration source.

## Доступность и лицензия

- `decodeRing-core/dcdr`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/decodeRing-core/dcdr/blob/381087fb1a07cf86877056cd586409d8e79d5c8e/LICENSE).
