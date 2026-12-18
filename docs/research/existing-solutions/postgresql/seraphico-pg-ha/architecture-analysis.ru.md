# seraphico/pg-ha: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `368404b7d5996dff08e3557ea38365f214c86d17`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Две истории и quorum executor

Raft защищает DCS KV/CAS/TTL metadata, native PG WAL — пользовательские эффекты. Leader lock, Raft leader и PG primary различаются. Priority mode удаляет DCS eligibility до удаления PG sync participant; при добавлении сначала настраивает PG и публикует только caught-up узлы. Quorum mode реализован отдельным executor, не простой заменой FIRST на ANY. [1](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L894-L970)

`QuorumExec::cycle` после restart сначала делает reload и возвращается. Следующий цикл читает SHOW, replication status и /sync. Pending SetPg записывается до ALTER/reload; последующие циклы подтверждают SHOW либо повторяют/write back до нового ослабления. Так учитывается успешная запись файла при timeout/error reload. Mark берётся из наблюдаемого effective shape; свежий mark запрещает понижать q в том же цикле. Caught-up требует voter flush >= mark без lag allowance. Перед каждым DCS/PG action проверяется lease; один PG action завершает цикл из-за асинхронного reload. Ошибка либо DCS `Ok(false)` прерывает последовательность. [2](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/quorum_sync.rs#L586-L799)[3](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/quorum/mark.rs#L38-L76)

Finalization чужого /sync идёт до planner. Перед promotion executor устанавливает и подтверждает `ANY n' (V')` ещё в recovery; ошибка запрещает promotion. Priority→quorum сначала пишет quorum representation; quorum→priority требует V=S,q=0,n=|S| до FIRST/handoff. Переход к async ждёт catch-up оставшихся voters перед очисткой control eligibility. Неразумные/wildcard значения заменяются без ослабления q. Strict при нехватке standbys ставит blocking placeholder. Отдельные (V,q) election и (S,n) ACK состояния меняются упорядоченно, но не одной транзакцией. [2](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/quorum_sync.rs#L586-L799)

## Выборы и fence

Live quorum vote выполняется до lease anchor и lock acquisition. Сохранённый quorum-kind /sync действует даже после изменения desired mode на async. Неeligible primary останавливается; неудачный прежний stop повторяется до следующих выборов. Demotion пишет standby config и пытается stop даже при ошибке записи. Paused mode явно меняет lease rule; для hung primary нужен configured watchdog. Это локальные действия authority, не generation check каждого COMMIT. [4](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/election.rs#L78-L194)

## Persistence и restart

Persistent store содержит framed raft_log.wal и отдельные atomic JSON hard state, FSM, membership/applied и snapshot. WAL replay восстанавливает entries/purge; неверная identity или нечитаемое существующее состояние запрещают startup. JSON: fsync temp→rename→fsync directory. Apply сначала сохраняет FSM, затем membership/applied; install дополнительно последовательно пишет snapshot/hard state. Startup загружает файлы независимо, не выбирая общую installed generation. [5](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L606-L749)[6](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1171-L1260)

Crash между FSM и membership оставляет новое состояние со старым reported cursor; install может смешать поколения. Это установленное crash window, не воспроизведённая потеря SQL. Детерминированный replay и retained log могут исправить отдельные batches, но общая idempotence/generation consistency не следует из отдельных fsync. Старые Set с now=0 используют локальные wall clocks; новые entries содержат leader-stamped time. [6](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1171-L1260)[7](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L150)

OpenRaft закреплён на 0.9.24; storage contract требует совпадающий prefix FSM/applied/membership. Проброс ошибки не делает несколько файлов атомарными. Доступны также volatile constructors. Control snapshot не содержит PG pages: clone/rewind/admission отдельны. Rust build, fault injection и PG tests не запускались; полный planner state space и crash outcomes остаются частичными.

## Границы PG и протокола

WAL insert/write/flush, eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks и redo в проверенных путях остаются штатными. Orchestration перенастраивает sync и вызывает promote/rewind/clone; per-record Raft hook/custom rmgr не установлен. Обычный sync COMMIT primary ждёт до ProcArray removal; page changes/local commit status, visibility, follower replay и reply различаются. Cancellation/settings/restart требуют отдельного разбора. См. [native boundary](../pg-integration-boundaries.ru.md). Metadata barrier не обновляет старый transaction snapshot.

| Требование → реализация | Статус доказательства |
|---|---|
| Figure 2 stable vote/log до ответа | Выше разобран control adapter/library; не data certificate |
| §5.4/§5.4.2 freshness/current-term | Свойство control log; data admission отдельно |
| §6 membership | Control voters, sync ACK participants и eligibility различаются |
| §7 snapshot/install | Control snapshot не PGDATA и не repair speculative pages |
| §8 reads/retries | Общие SQL ReadIndex/durable request-result dedup/transaction migration не установлены |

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

1. [`crates/pg-ha-core/src/ha/mod.rs:894–970`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L894-L970)
2. [`crates/pg-ha-core/src/ha/quorum_sync.rs:586–799`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/quorum_sync.rs#L586-L799)
3. [`crates/pg-ha-core/src/quorum/mark.rs:38–76`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/quorum/mark.rs#L38-L76)
4. [`crates/pg-ha-core/src/ha/election.rs:78–194`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/election.rs#L78-L194)
5. [`crates/pg-ha-dcs/src/store.rs:606–749`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L606-L749)
6. [`crates/pg-ha-dcs/src/store.rs:1171–1260`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1171-L1260)
7. [`crates/pg-ha-dcs/src/state_machine.rs:25–150`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L150)
