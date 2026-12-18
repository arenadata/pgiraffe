# seraphico/pg-ha


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`368404b7d5996dff08e3557ea38365f214c86d17`](https://github.com/seraphico/pg-ha/tree/368404b7d5996dff08e3557ea38365f214c86d17). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/seraphico--pg-ha`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Прослежены restart reload, pending SetPg/readback, flush-mark catch-up, pre-promote sync и mode handoff. Startup независимо читает FSM/progress files: mixed-generation crash windows сохраняются. Проверен OpenRaft0.9.24 adapter contract; Rust/PG tests не запускались.

## Вывод и границы
Rust HA manager со встроенным DCS на OpenRaft, отдельным PG lifecycle manager и proxy. Raft реплицирует **KV/CAS/TTL операции leadership/configuration**, не транзакции PG. Лидер DCS и владелец PG leader lock — разные понятия. Штатный WAL может работать async (default enum), FIRST sync или ANY quorum. [Команды](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L111), [режимы](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/synchronous_mode.rs#L15-L69).

Прочитаны создание, KV FSM, persistence/apply/install, demotion при ошибке DCS, eligibility и смена sync list. Cargo build и кластер не запускались; библиотека и полное межфайловое crash recovery не аудированы.

## Журналы и реальный путь
`RaftDcs` создаёт `Raft::new` с адаптерами; есть persistent и in-memory stores. Persistent использует собственный framed `raft_log.wal` и hard-state/FSM/membership/snapshot files. Этот WAL — **не pg_wal**. SQL -> исполнение/страницы/WAL PG -> штатная репликация -> optional sync wait -> обычная MVCC-публикация на primary. DCS CAS -> Raft quorum -> KV FSM -> HA action. [Создание/выбор storage](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/raft_dcs.rs#L140-L240), [persistence](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1091-L1208).

Storage errors возвращаются Raft. Snapshot install последовательно сохраняет FSM, membership, snapshot и hard state: startup независимо читает файлы без common-generation selection: cross-file crash window сохраняется несмотря на отдельные fsync. Snapshot DCS не переносит physical backup PG. Timestamp новых Set задаёт лидер; expiration — реплицируемая команда, не независимое изменение follower по его wall clock. [Install](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1221-L1260), [timestamp](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L57).

## Sync eligibility, fencing, восстановление
При priority-sync removal сначала убирает узел из `/sync` DCS, затем из wait list PG. Addition сначала меняет PG config, затем публикует только standby, догнавшие зафиксированную flush mark. Quorum mode имеет отдельную transition machine; нельзя автоматически переносить на неё priority-правило. [Три фазы](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L894-L970). Выборы дополнительно ограничивают data-history eligibility; writable primary без lock останавливается. [Eligibility](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/election.rs#L121-L166).

Demotion пишет standby config, затем пытается immediate stop PG даже при ошибке записи; ошибка stop отмечает fencing как неподтверждённый. Недоступность DCS тоже вызывает demotion. [Demotion](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L1105-L1128), [DCS error](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L1317-L1348). После durable control decision идёт fallible local action: promotion, stop confirmation, watchdog, rewind/bootstrap составляют отдельную цепочку safety. Барьер Raft-index-to-data-LSN в прочитанном пути не найден. Обычная MVCC-публикация на primary следует за выходом из sync wait; отмена ожидания, настройки, restart и replay standby — отдельные границы ([подробнее](../pg-integration-boundaries.ru.md)).

## Доступность и лицензия

- `seraphico/pg-ha`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/LICENSE).
