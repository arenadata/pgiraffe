# electricapp/pgbattery: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Полномочия и автомат переходов

Governor содержит OpenRaft; redb — авторитетное control-хранилище. Supervisor меняет конфигурацию PG через SQL; gateway направляет сессии. SQL bytes не входят в Raft log. `View::read` копирует committed membership/mode; reconciler держит supervisor lock при локальных действиях, а сетевые `Effect` выполняет затем с deadlines. Это исключает локальную гонку promotion с другой операцией, но не превращает скопированный view в новую quorum-проверку после каждого await. [1](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)

`required_sync_standbys(other)=other/2`; список `FIRST k` содержит всех committed peer voters, а не только подключённых. При фиксированных N узлах с PG primary и ceil(N/2)-1 standbys пересекают каждое строгое electoral majority. Полезность пересечения обеспечивает дополнительный WAL-position vote gate: в strict sync mode пересекающий voter отвергает кандидата позади своей живой WAL-позиции. Нужны общая lineage, правильные application names, durable sync ACK и PG-история у каждого control voter. Это не доказательство произвольных joint-membership переходов. [2](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/replication.rs#L52-L146)[3](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L597-L643)

Автомат сознательно допускает async: после leadership grace при нуле здоровых streaming voters и control quorum выбирается AsyncFallback. Сначала предлагается `CommitSyncMode(false)`; очистить PG wait list может только следующий проход, увидевший committed async. При возврате сначала устанавливается sync list, затем предлагается active mode. SQL timeout/error журналируется и перепроверяется позже. Поэтому fallback явно имеет RPO>0 даже при Raft majority. Запись sync-mode metadata сама по себе не доказывает завершение ALTER SYSTEM. [1](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)[2](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/replication.rs#L52-L146)

## Открытие записи, постоянный fence и recovery

Promotion ждёт hold-down предыдущей lease и фиксирует timeline claim через control state. Первое открытие проверяет роль/read-only/sync PG, перечитывает lease/hold-down после probe, проверяет фактическое число sync standbys либо committed async и снимает read-only. Уже writable fast path возвращает Open до отказных проверок. Постоянная авторизация поэтому зависит от отдельного fence и gateway. [1](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)[4](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252)

Renewal привязана к моменту quorum ACK: позднее наблюдение не создаёт новую полную lease. Отдельный bounded fence меняет read-only и пытается завершить клиентские backends. Scheduling и whole-host pause остаются предположениями: default GUC не отзывает уже выполняющуюся транзакцию. Прямой privileged PG client может менять настройки; Raft term не проверяется на каждом SQL COMMIT. При потере backend gateway возвращает 08006 для in-flight операции, не переисполняя неизвестный COMMIT. [4](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252)[5](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348-L391)

## Устойчивые состояния и crash windows

| Состояние / владелец | Изменение и durability | Restart / snapshot |
|---|---|---|
| Vote, metadata log / OpenRaft-redb | commit redb до return vote / LogFlushed | reopen redb; control suffix truncation |
| FSM, applied, membership / adapter | control state и progress; install пишет data/metadata/digest/progress вместе | snapshot только metadata |
| PGDATA, WAL, timeline / PG | штатные flush/replay/promotion независимо от redb | rewind с divergence budget либо base copy |
| Lease, probes, grace / governor | volatile clock observations | пересоздаются; не durable SQL certificate |

Crash после mode/claim и до ALTER/promote оставляет intent для reconciliation, не подтверждение PG effect. Promotion перед смертью процесса требует сверки с committed claim до открытия записи. Raft snapshot не исправляет divergent pages. Распределённый crash test не выполнялся. [6](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L810-L875)

## Контракт библиотек и пределы проверки

Cargo.lock закрепляет OpenRaft 0.9.25 и redb 4.4.0. OpenRaft требует durable vote до return, durable append до LogFlushed и устойчивые FSM/applied/membership либо snapshot recovery. Redb по умолчанию использует Immediate durability: append commit не равен записи только в OS cache. Контракт проверен по точным crate sources; все interleavings engine не доказаны. [7](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L74-L201)[8](https://github.com/cberner/redb/blob/7061f7e60d4573311c0636e161d417b93e9fd2b1/src/transactions.rs#L1495-L1551)

Установлены арифметика fixed-set intersection, ordering деградации, initial/continued gates, control persistence. Частично: joint voter/data changes, frozen-host fence, upgrade modes, сквозной repair redb/PG. Rust build и авторские chaos tests не запускались.

## Границы PG и протокола

WAL insert/write/flush, eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks и redo в проверенных путях остаются штатными. Orchestration перенастраивает sync и вызывает promote/rewind/clone; per-record Raft hook/custom rmgr не установлен. Обычный sync COMMIT primary ждёт до ProcArray removal; page changes/local commit status, visibility, follower replay и reply различаются. Cancellation/settings/restart требуют отдельного разбора. См. [native boundary](../pg-integration-boundaries.ru.md). Metadata barrier не обновляет старый transaction snapshot.

| Требование → реализация | Статус доказательства |
|---|---|
| Figure 2 stable vote/log до ответа | Выше разобран control adapter/library; не data certificate |
| §5.4/§5.4.2 freshness/current-term | Свойство control log; data admission отдельно |
| §6 membership | Control voters, sync ACK participants и eligibility различаются |
| §7 snapshot/install | Control snapshot не PGDATA и не repair speculative pages |
| §8 reads/retries | Общие SQL ReadIndex/durable request-result dedup/in-flight transactional migration не установлены; eligible idle-session migration отдельно описана в [client summary](README.ru.md) |

## Ответы Q1–Q20

| Q | Граница этой архитектуры |
|---|---|
| Q1 | Native WAL headers сохранены; metadata отдельно |
| Q2 | Control progress не complete-record end LSN |
| Q3 | Election/lease generation отдельно от timeline |
| Q4 | Durable control state плюс PG WAL/data, trace выше |
| Q5 | Граница control command/rule, не WAL record |
| Q6 | Native term-start publication certificate не установлен |
| Q7 | RM_RAFT_ID в проверенном path отсутствует |
| Q8 | Native term-to-WAL map не установлен |
| Q9 | Control snapshot progress/config; checkpoint отдельно |
| Q10 | Physical prefix — history/eligibility, не equal control index |
| Q11 | Offline rewind/rebuild/external rejoin; truncation control недостаточна |
| Q12 | Измеренного divergence/admission bound нет |
| Q13 | Benchmark rewind/rebuild не выполнялся |
| Q14 | Native PG может сохранять speculative pages; prevention не установлено |
| Q15 | Physical clone/catch-up отдельно от control snapshot/admission |
| Q16 | Sync wait даёт normal primary ordering, не универсальный certificate |
| Q17 | Metadata barrier не фильтрует speculative SQL snapshots |
| Q18 | Нового publication-gap механизма не установлено |
| Q19 | Native standby conflicts; own-lock ReadIndex решение не установлено |
| Q20 | Native current-term certification inherited WAL не установлена |

Статусы оценивают доказательства, не сертифицируют продукт. Пометка «частично» в основном разделе сохраняется; отсутствие вне назначения проекта не дефект.

## Закреплённые источники

1. [`src/governor/reconciler/mod.rs:234–346`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)
2. [`src/governor/reconciler/replication.rs:52–146`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/replication.rs#L52-L146)
3. [`src/governor/network.rs:597–643`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L597-L643)
4. [`src/governor/fence.rs:197–252`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252)
5. [`src/gateway/handlers/failover.rs:348–391`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348-L391)
6. [`src/governor/storage.rs:810–875`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L810-L875)
7. [OpenRaft0.9.25 storage contract](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L74-L201)
8. [redb4.4.0 durability default](https://github.com/cberner/redb/blob/7061f7e60d4573311c0636e161d417b93e9fd2b1/src/transactions.rs#L1495-L1551)

Fence возвращает `Closed::Fenced` после успешного read-only close даже при ошибке/timeout `terminate_client_backends`: `log_termination` записывает исход, не меняя return. Eviction лишь предпринят, этот статус не доказывает его успех. Для existing transactions/direct clients нужны отдельные доказательства успешного disconnect/process fencing. [Error path](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252).
