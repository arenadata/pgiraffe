# hyperiondb/hyperiondb


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`e19a55a1a0aa52dbe52fcc5c6bf8438403403f77`](https://github.com/hyperiondb/hyperiondb/tree/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/hyperiondb--hyperiondb`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Прослежены persistent decision/snapshot restart и supervisor adoption/timeline-rejoin. OpenRaft0.9.25 follower-revert feature даёт warning вместо build-dependent debug assertion, не repair PG history. Candidate ancestry/old-session/paused-worker fence частичны; pgrx/PG test не запускался.

## Вывод и границы
pgrx-расширение `pg_replica` 0.7.7 встраивает OpenRaft 0.9.25 как **управляющий контур выбора primary**. Команда — `Decision {seq, primary}`, не WAL и не SQL. Лидер Raft может отличаться от выбранного PG primary. Архитектура: отдельный устойчивый журнал управления плюс штатный физический WAL; commit-index барьер в replay WAL не добавлен. Разбор исходников; Rust/pgrx build и PG integration test не выполнялись.

```text
gossip (LSN, recovery, sequence) -> решение Raft -> локальный supervisor
SQL -> WAL PostgreSQL primary -> физические standby -> штатный sync ACK
JSON log/vote Raft + JSON FSM решения -> metadata snapshot (не backup PG)
```

## Исполнение и устойчивость
`Raft::new` действительно получает persistent adapters; heartbeat 250 мс, выборы 1000–2000 мс, snapshot не сохраняет предыдущие записи. [Создание](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/raft_node.rs#L53-L85). Vote, commit progress и append сериализуются; callback окончания записи вызывается после persistence. FSM сохраняет решение, last-applied и membership до публикации supervisor. Проверяются sync файла, rename и sync каталога; повреждённое существующее состояние вызывает panic, не незаметный bootstrap. [Log](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L35-L154), [apply/install](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L236-L302), [restart/fsync](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L338-L370).

Snapshot содержит только управляющую FSM и membership. Его установка публикует решение о primary, не переносит страницы PG. Peers задают начальный состав; рабочая процедура динамической смены состава не установлена. В OpenRaft включён `loosen-follower-log-revert`; гарантии выборов/commit библиотеки отдельно не аудировались. [Snapshot](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L191-L222), [dependency/features](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/Cargo.toml#L1-L42).

## Граница PostgreSQL
Лидер опрашивает живые узлы и выбирает максимальный скалярный LSN, при равенстве — primary и node ID. Решение не содержит сертификат сохранности WAL или ancestry timeline. Предложение требует большинства живых наблюдений. [Выбор](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L452), [payload/порядок](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/failover.rs#L37-L76). Это отдельная задача от freshness в §5.4: OpenRaft защищает **журнал решений**, а интеграция должна доказать сохранность выбранной **истории данных**.

Supervisor проверяет недавние контакты с peers (окно 1200 мс). При потере полномочий сохраняет sync-настройки: сначала fencing, затем `synchronous_standby_names`, затем разрешение записи. Комментарий явно запрещает сбрасывать sync names при ожидающем commit. Fencing — `ALTER SYSTEM default_transaction_read_only=on`, без проверки поколения на каждом commit. [Полномочия](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L455-L477), [порядок настройки](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L635-L713). SQL execution, MVCC и replay остаются штатными; при обычном синхронном COMMIT транзакция остаётся в ProcArray и удерживает блокировки до выхода из ожидания. Отмена ожидания, ослабленные настройки и crash recovery требуют отдельного разбора ([порядок в PG](../pg-integration-boundaries.ru.md)). Нужна политика session override `synchronous_commit` и cancellation.

## Отказы, восстановление, клиент
Конкретный непроверенный сценарий: открытая read-write транзакция переживает изменение default-read-only после изоляции. В девяти Rust-модулях не найден per-commit fencing token. Решение о новом primary поэтому ещё не доказывает остановку записей старого. При зависании supervisor требуется настраиваемый внешний deadman watchdog. Это обязательство доказательства, не воспроизведённый split brain. Timeline history используется в `diverged` при rejoin, но не в `choose_primary`; больший численный LSN разных историй не доказывает наличие всех подтверждённых транзакций. Rejoin поручен скрипту, не установке Raft snapshot. [Эксплуатационные условия](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/config.rs#L91-L148), [divergence](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/failover.rs#L59-L76).

Миграция PG-wire сессий, дедупликация по serial number и SQL ReadIndex barrier не установлены. Клиенту нужны reconnect и разрешение неизвестного исхода транзакции. Contact lease сам по себе не реализует линеаризуемое чтение §8, особенно со старым repeatable-read snapshot.

## Доступность и лицензия

- `hyperiondb/hyperiondb`: публичные исходники; основание лицензии: [LICENCE (AGPL-3.0)](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/LICENCE).

**Перепроверка helper source:** shipped rejoin/watchdog прослежены. Inplace stop failure игнорируется; failed rewind может перейти к destructive reclone; final start failure может скрыться log. Watchdog пытается read-only/reload без confirmed process/backend fence. Deployed settings unknown. [Трасса](architecture-analysis.ru.md).
