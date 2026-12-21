# justusepostgres/pg_broker

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`ea01126292720fd5376f5f1e67f2547c74613f37`](https://github.com/justusepostgres/pg_broker/tree/ea01126292720fd5376f5f1e67f2547c74613f37). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/justusepostgres--pg_broker`. Исходники проекта не изменялись.

## Архитектура и подключение

Опциональные Rust adapters OpenRaft 0.9.25 поверх SQL PostgreSQL. Entries — broker commands, не native WAL bytes. PG WAL сохраняет локальные таблицы и broker effects. Gateway Cargo manifest не зависит от broker-cluster; Raft::new runtime в проверенных gateway/adapter paths не найден. Это storage/apply компонент, не готовый consensus broker. Control file закреплённой ревизии задаёт SQL 0.2.0: исходное упоминание default 0.1.7 требует исправления.

[crates/cluster/Cargo.toml](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/Cargo.toml#L1-L17) [crates/gateway/Cargo.toml](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/gateway/Cargo.toml#L1-L17) [crates/extension/pg_broker.control](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/pg_broker.control#L1-L4)

## Durability и ownership

Vote operations используют транзакцию PG с synchronous_commit=on, запрещают recovery/fsync-off/full_page_writes-off, ждут подтверждения COMMIT и не возвращают неопределённое/отменённое соединение в pool. Owner epochs ограждают старые локальные adapters, но не являются distributed leases или доказательством лидера. save_vote проверяет partial ordering OpenRaft и SQL CAS revision. Append вызывает LogFlushed после завершения SQL operation: это local storage callback, не remote quorum.

[crates/cluster/src/votes.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L15-L45) [crates/cluster/src/votes.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L171-L190) [crates/cluster/src/storage.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/storage.rs#L63-L140)

## Apply, snapshot и пробелы

SQL apply блокирует owner state, требует следующий точный locally committed LogId, читает сохранённый payload, выполняет broker append и обновляет applied/membership/result в одной транзакции. Повтор последнего ID возвращает сохранённый result. Поздние migrations расширяют основу; произвольный SQL сюда не относится. Есть paged snapshot capture и synced file publication, но snapshot.rs прямо исключает RaftSnapshotBuilder/install. Durable file не означает voter admission или database restore.

[crates/extension/sql/pg_broker--0.1.11--0.1.12.sql](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.11--0.1.12.sql#L40-L100) [crates/cluster/src/application.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs#L193-L205) [crates/cluster/src/snapshot.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot.rs#L1-L50) [crates/cluster/src/snapshot_file.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot_file.rs#L83-L101)

## Оценка и проверки

Выборы/репликация Figure 2 и membership §6 не удостоверяются как работающая интеграция: networking/FSM traits не завершены. Native PG COMMIT используется для persistence Raft storage, не как барьер всех пользовательских транзакций. Перенос PG-сессий и exactly-once произвольного SQL не следуют. Только source review; Rust build и extension runtime test не выполнялись, upstream logs не воспроизводились. Полезно для Q4/Q8/Q9 и Q15–Q17: local ownership, безопасное подтверждение COMMIT при cancellation, атомарные effect/progress. Далее: unknown COMMIT/retry, old owner, purge до apply, snapshot install и restart полного runtime.

[crates/cluster/src/application.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs#L1-L7) [crates/cluster/src/journal.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/journal.rs#L118-L134)

## Доступность и лицензия

- `justusepostgres/pg_broker`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
