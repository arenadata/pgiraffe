# ophymx/pg-agent-rs: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `5e5a1d1c9bea187f91e8522b228997b95d6b4ea2`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Связанный lease/PG path

OpenRaft/redb согласует primary-lease CAS, pause, switchover; metadata reads используют ensure_linearizable либо forwarding. HA tick наблюдает PG/peers/lease; RoleExecutor inline выполняет promote/stop/follow. Это не WAL consensus и не SQL ReadIndex. [1](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L113-L147)[2](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)

До захвата lease мёртвого holder candidacy спрашивает reachable peers о недавнем наблюдении holder SERVING. Standby отключает walreceiver, ждёт отсутствия receiving у peers и стабильности позиций в соседних ticks. Исчезнувший rival задерживает один tick, затем при недоступности исключается. Выбор — строгий максимум reachable flushed (timeline,LSN), ID разбивает только точное равенство; затем CAS expected holder/term. Закрыты moving-position/lag-band проблемы этого пути, но множество — reachable peers, не автоматически все holders ANY1 ACK. [2](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)

Promotion journal best-effort: ошибка пишет warning и promotion продолжается. `promote_and_wait` ensure-shaped/retry; неизвестный результат сверяется по роли. Demotion использует ensure_stopped, ошибка журналируется: failed stop не fence certificate. После promotion проверяются quorum-commit policy и PGPool self-attach. ANY1 включается после подключения standby и сначала может быть disarmed — отдельная граница data guarantee. [3](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L255-L365)

## Persistence/recovery/quorum

redb хранит log/vote/commit и serialized FSM с applied/membership. Append commit предшествует callback. FSM effect/progress сохраняются одной serialized transaction; snapshot только control state. Cargo.lock: OpenRaft0.9.25/redb4.1.0; default redb Immediate. PGDATA/GUC/operation journal независимы и сверяются после restart. Raft snapshot не даёт PG baseline. [4](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L483-L613)

Schedule с дополнительной admission обязанностью: при пяти узлах ANY1 write set {старый primary A, standby B} может не пересекать lease quorum {C,D,E}. Если A/B недоступны, reachable maximum C/D/E не удостоверяет write. Freeze решает временное сравнение, не пересечение sets. Это условный source-derived schedule, не воспроизведённая потеря: deployment может ограничиваться тремя узлами/усиленными settings. Даже при трёх нужны fencing assumptions для живого old PG, privileged settings и cancellation. [2](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)[3](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L255-L365)

Rust build/distributed tests не запускались. Установлены wiring CAS/runtime, strict reachable max, receiver freeze, durable FSM/progress. Частичны general-topology intersection, stop при host pause, bootstrap admission и SQL client unknown outcome.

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

1. [`crates/pg-agent-core/src/raftconsensus.rs:113–147`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L113-L147)
2. [`crates/pg-agent-core/src/ha.rs:512–765`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)
3. [`crates/pg-agent-core/src/roleexec.rs:255–365`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L255-L365)
4. [`crates/pg-agent-core/src/raftstore.rs:483–613`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L483-L613)

Snapshot install отличается от atomic batch apply: `install_snapshot` декодирует и сохраняет `self.data`, затем пишет `META_SNAPSHOT` второй redb transaction. Crash/error между writes оставляет новый FSM/applied/membership со старым snapshot metadata. Common-generation restart selection в этом review не установлен; callback error propagation не даёт cross-write atomicity. [Install](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L596-L613).
