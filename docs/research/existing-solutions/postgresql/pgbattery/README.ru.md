# electricapp/pgbattery


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4`](https://github.com/electricapp/pgbattery/tree/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/electricapp--pgbattery`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Прослежены voter-derived sync list, commit-async до clear и возврат sync до mode publication. Fixed-set аргумент исключает RPO>0 fallback; continued writable authority зависит от отдельного fence/gateway. Проверены OpenRaft0.9.25/redb4.4.0 contracts; Rust/chaos tests не запускались.

## Архитектура и границы проверки
Внешние Rust governor, supervisor PG и PG-wire gateway. OpenRaft согласует метаданные кластера, redb хранит log/vote/snapshots. SQL-данные передаются штатным физическим WAL. Это **control log + PG WAL**, не перенос SQL/WAL entries через Raft. Прицельно прочитаны создание, storage adapters, vote gate, lease, write gate, fencing, failover. Rust не собирался: Cargo недоступен. Большой набор авторских chaos tests не запускался.

```text
metadata command -> OpenRaft -> redb -> cluster FSM -> governor/supervisor
SQL -> gateway -> штатный PG primary -> WAL streaming -> sync standby ACK
```

[Тип/payload](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L40-L76), [создание](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L230-L314). Cluster FSM хранит voter/learner intent, lineage, sync mode, primary term, claimed timeline. Apply index предотвращает повтор metadata-команд, не заменяет client transaction deduplication key. [State](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L23-L116), [apply](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L710-L735).

## Persistence и граница протокола
Append сериализует записи в redb transaction и делает commit до OpenRaft callback. Vote явно запрашивает immediate durability; membership сохраняется вместе с applied position, snapshot install — с data/metadata/digest/progress. [Append store](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L461-L500), [callback/error](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L1289-L1345), [applied/snapshot](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L1510-L1607), [snapshot transaction](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L810-L875). Snapshot содержит control FSM, не страницы PG. Выборы, matching/current-term commit и joint membership предоставляет OpenRaft; его внутренности отдельно не доказывались. Add-learner/change-membership действительно вызываются. [Membership](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L1053-L1071).

## WAL, promotion, видимость
RPC handler проверяет **живую WAL-позицию до голосования OpenRaft**. Strict sync допускает нулевое отставание, async — заданный бюджет. Порядок timeline опирается на committed timeline-claim/promotion discipline, не только численное сравнение. [Gate](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L597-L643), [dispatch](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L734-L782), [threshold](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L982-L1017).

Promotion ждёт истечения старого lease и проверяет роль/timeline PG. Открытие записи проверяет актуальный lease, hold-down и наличие нужных synchronous standby; `PrimaryOpened` отдельно разрешает gateway routing. [Promotion](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/follow.rs#L115-L160), [write gate](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L680-L753). Lease продлевается от времени quorum ACK, не выдаёт устаревшему контакту новый полный интервал. Отдельная ограниченная по времени fence task включает read-only и пытается завершить клиентские backend. [Lease](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/lease.rs#L108-L177), [fence](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252).

SQL execution и MVCC visibility остаются штатными, Raft apply barrier нет. Доказательство управления должно охватить session overrides, cancellation, прямой PG-port, зависания процессов и условия безопасного порядка timelines. Это вопросы интеграции, не опровержение OpenRaft. Rewind ограничен бюджетом divergent WAL и временем; PG backup/rejoin отделён от Raft snapshot. [Repair](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/crates/pgbattery-supervisor/src/process/rewind.rs#L1-L105).

## Клиент и PGiraffe
Idle replayable сессия может переподключиться за сохранённым gateway connection. In-flight запросы/транзакции не повторяются вслепую: SQLSTATE 08006 и unknown outcome, включая COMMIT. [Путь disconnect](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348-L391). Это прямо соответствует разделению вопроса босса на connection, outcome и deduplicated retry (§8).

## Перепроверка: открытие записи и продление полномочий

`open_writes` проверяет lease/hold-down/sync readiness перед переводом fenced primary в writable. Но при уже установленном `state.read_only.settled(false)` возвращает `WriteGate::Open` до соответствующих отказных проверок. Продолжение работы зависит также от отдельной fence task и проверок gateway: этот метод не перепроверяет полномочия для каждого уже открытого состояния. Это уточнение цепочки вызовов, **не доказанный обход fencing**. Гонки, задержки планирования и подтверждение остановки требуют тестов. [Fast path](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L707-L743), [отдельный fence](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252). Исполнение/изменения страниц и MVCC-публикацию тоже нужно различать ([порядок PG](../pg-integration-boundaries.ru.md)).

## Доступность и лицензия

- `electricapp/pgbattery`: публичные исходники; основание лицензии: [LICENSE_COMMERCIAL (see text)](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/LICENSE_COMMERCIAL), [LICENSE (AGPL-3.0)](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/LICENSE).

`LICENSE_COMMERCIAL` явно описывает коммерческое предложение, Enterprise binary/private-source repository. Разбор относится только к pinned public tree; гарантии закрытых возможностей не проверялись.
