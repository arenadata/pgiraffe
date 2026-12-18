# patroni/patroni


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab`](https://github.com/patroni/patroni/tree/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/patroni--patroni`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Quorum resolver/catch-up/interrupted transitions прослежены; 19 pinned авторских unit tests прошли. Проверен точный разрешённый минимум PySyncObj0.3.8; real-journal restart harness воспроизвёл забытый vote. Это не вывод обо всех installed dependencies и не Patroni cluster split brain.

## Архитектура
Опциональный Raft DCS Patroni использует PySyncObj для TTL/CAS KV store. SQL и физический WAL PG в этот log не попадают. Raft leader, владелец DCS leader key и PG primary — разные роли. `KVStoreTTL` действительно создаётся с `.journal`, `.dump`, dynamic membership и manual ticking. [Конфигурация](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L168). Разрешённый минимум PySyncObj0.3.8 проверен отдельно, см. обновление выше; installed-version durability требует проверки конкретной поставки. Зависимость/CAS не доказывают consensus данных.

```text
leader/config/sync keys Patroni -> PySyncObj journal + dump
SQL -> штатный PG WAL -> streaming -> optional sync ACK
HA loop -> DCS lock + candidate policy -> promote/stop/rewind
```

Leader acquisition — replicated set-if-absent с TTL, renewal требует предыдущего владельца; `/sync` меняется version-CAS. Expiration — replicated deletion с проверкой прежнего значения, не безусловная локальная мутация follower. [Leader/sync APIs](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L479-L521), [expiry](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L293-L313). DCS snapshot содержит ключи, не PGDATA; новому PG нужны clone/backup/WAL. Raft membership не выдаёт автоматически PG failover eligibility.

## Data quorum и видимость
`process_sync_replication` выбирает отдельный quorum state resolver. Заявленный поддерживаемый invariant: `quorum + sync >= |quorum_pool ∪ sync_pool|`; transition code меняет DCS/PG настройки в заданном порядке. Multisync addition сначала настраивает PG, затем публикует DCS; removal делает наоборот. [Переходы](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1115). Candidate selection отдельно проверяет sync/quorum policy: failover не сводится к любому владельцу DCS lock. [Eligibility](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1874-L1886).

Штатные `SyncRepWaitForLSN`, walsender/receiver, MVCC/replay не изменены. Async допускает потерю подтверждённых транзакций, sync зависит от session settings и candidate policy. Data Raft commit-index/apply barrier не добавлен. Штатный синхронный COMMIT обычно ждёт до удаления транзакции из ProcArray primary; этот существующий порядок нельзя смешивать с отменой ожидания, restart и независимым replay standby ([подробнее](../pg-integration-boundaries.ru.md)). Physical follower может replay received WAL без сертификата DCS.

## Полномочия, восстановление, клиент
Demotion различает fast/offline/immediate, проверяет divergent history, учитывает незавершённый restart task. Watchdog продлевается при успешном lock renewal; это не безусловная защита от любых пауз. Native `pg_rewind` учитывает восстановление недостающего WAL. [Demotion](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1904-L1941), [watchdog](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L435-L461), [rewind](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/rewind.py#L467-L505). DCS change не переносит PG sockets/транзакции. Routing/reconnect/deduplicated retry требуют client/proxy; metadata FSM не реализует §8 для SQL.

## Доступность и лицензия

- `patroni/patroni`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/LICENSE).
