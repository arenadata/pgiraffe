# ophymx/pg-agent-rs


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`5e5a1d1c9bea187f91e8522b228997b95d6b4ea2`](https://github.com/ophymx/pg-agent-rs/tree/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/ophymx--pg-agent-rs`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Прослежены receiver freeze, stable samples соседних ticks, strict reachable maximum, CAS и role execution. Условный five-node ANY1 schedule не имеет автоматического data/control intersection; это source reasoning, не воспроизведённая потеря SQL. Проверены OpenRaft0.9.25/redb4.1.0 contracts; Rust/PG tests не запускались.

## Архитектура и проверенный путь
Внешний Rust agent встраивает OpenRaft/redb для **CAS lease primary**, pause и switchover. Трафик данных идёт через PGPool и штатную физическую репликацию. В отличие от PgVisor, `RaftRuntime` действительно создаёт runtime, `Agent` подключает store и role executor к HA loop. [Создание](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L320-L366), [проводка](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/agent.rs#L532-L578), [payload](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L80-L98).

```text
lease CAS -> Raft/redb -> committed control FSM -> HA decision -> RoleExecutor
SQL -> PG/PGPool -> physical WAL -> штатный sync feedback
```

Consensus leader не обязательно владеет lease. `try_takeover` передаёт expected `(holder,term)` и timestamp proposer; FSM применяет переданное значение детерминированно. Unknown control state — ошибка, не свободный lease. Read path вызывает `ensure_linearizable` или пересылает лидеру. **Барьер защищает lease metadata, не произвольное SQL-чтение.** [Read/takeover](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L113-L147).

## Durable control state и PG data
Log/vote/commit и FSM лежат в redb; append commit предшествует callback, FSM сохраняется вместе с applied position. Snapshot install пишет FSM и snapshot metadata отдельно: нужна проверка crash window. Восстанавливается только control state, не basebackup PG. [Адаптеры](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L288-L338), [apply/install](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L558-L610). Elections/current-term commit/conflict handling поручены OpenRaft; внутренности библиотеки и полные membership operations отдельно не доказаны.

При unknown store дольше retry budget holder выдаёт demotion; nonholder не меняет роли. Executor делает stop/follow/promote и останавливает walreceiver перед candidacy, устраняя race движущегося flush LSN. [Unknown state](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L322-L346), [actions](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L187-L225). Witness недавнего обслуживания primary откладывает takeover при асимметричной доступности. [Witness](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L538-L580).

Штатный quorum commit включается как `ANY 1 (other members)` после attachment standby и автоматически не сбрасывается. **ANY 1 образует большинство только для определённых размеров pool**, не автоматически для пятиузлового data quorum. Есть operator escape `allow-async`. [Sync action](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L443-L504). SQL исполняется и меняет страницы до native sync wait, но обычная MVCC-публикация на primary следует за выходом из ожидания. Это не Raft-барьер replay WAL; см. [порядок и исключения в PG](../pg-integration-boundaries.ru.md). После demotion остановленный PG ждёт operator `cluster recover`, не автоматического destructive rebuild. [Rejoin](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L430-L437).

## Доступность и лицензия

- `ophymx/pg-agent-rs`: публичные исходники; основание лицензии: [LICENSE-APACHE (Apache-2.0)](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/LICENSE-APACHE), [LICENSE-MIT (MIT)](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/LICENSE-MIT).
