# VALKV-LABS/pgcluster

[English](README.md) | Русский

**Углубление 2026-12-18:** controller lease/agent watchdog прослежены через heartbeat publication, timeout/delay, safe mode и failed stop. Это условный fencing, не наблюдённое power isolation; требование всех standby replies в SyncStrict может блокировать promotion. [Подробности](architecture-analysis.ru.md).

**Подробный разбор:** [архитектура, отказы и восстановление](architecture-analysis.ru.md).

**Основание:** разбор исходников, 2026-12-17; [`6941cb7045f6b723d7f8a2e9a4d80bb5df13c798`](https://github.com/VALKV-LABS/pgcluster/tree/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/VALKV-LABS--pgcluster`. Исходники проекта не изменялись.

## Архитектура и реальная интеграция
Rust controller/proxy + `vk-agent` на PG hosts. OpenRaft согласует topology, primary/LSN/timeline, modes, backup manifests. Sled хранит control log/vote, строки идут через native PG WAL. Runtime в `raft/mod.rs`, **не** placeholder `raft/node.rs`: создаёт SledLogStorage и изначально пустую memory FSM topology. [Создание](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/mod.rs#L100-L155), [команды](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/commands.rs#L8-L55).

Vote/append вызывают sled flush до return. Но apply/InstallSnapshot меняют только memory topology/membership/last-applied и watchers; snapshot builder тоже возвращает bytes без persistence поколения snapshot. После purge полный restart требует durable compacted FSM; эти методы её не сохраняют. [Log](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/storage.rs#L157-L189), [apply](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L104-L136), [install/get](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L177-L223). Условный риск: compact -> restart всех controllers -> retained tail не восстанавливает отброшенную topology. Не воспроизведено; нужен restart test. Гарантии библиотеки не исправляют потерянный snapshot adapter.

## WAL eligibility и порядок failover
Выбор активно опрашивает received/replayed LSN. `SyncStrict` запрещает promotion, пока **все standby не ответили**: `ANY 1` не сообщает, кто держит последний commit. Ranking — scalar LSN/priority. [Кандидат](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/candidate.rs#L13-L108). Это обмен availability на data evidence, не стандартное голосование Raft по WAL.

Failover вызывает/проверяет PG promote **до** предложения `SetPrimary`; при ошибке proposal продолжает, new timeline временно hardcoded 1. [Порядок](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/mod.rs#L73-L116). Нужно доказать, что fencing/access не позволят promoted-but-unpublished PG обслуживать неавторизованный трафик. Lease controller независимо опрашивает большинство voters и отсчитывается от начала round; это reachability, само по себе не unique SQL authority. [Lease](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/lease.rs#L78-L121). Agent heartbeat/safe-mode/hard-stop имеют timeout/probe-error/failed-stop limits: is_running().await.unwrap_or(false) пропускает stop при ошибке observation. [Ветка watchdog error](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/main.rs#L123-L143). Metadata command не создаёт Raft-барьер replay WAL. Native sync wait может задерживать обычную MVCC-публикацию на primary; отмена ожидания, restart и replay standby требуют отдельного разбора ([подробнее](../pg-integration-boundaries.ru.md)).

## Lifecycle, клиент, PGiraffe
PG seed/repoint/slots/backup отделены от control snapshots; состав controllers отличается от data nodes PG. SQL session/unknown COMMIT не становятся дедуплицированными из-за replicated topology. Прицельный source review без Rust build/tests/services; изолированная Rust build не подготовлена. Q4/Q8–Q10/Q13–Q17: полезны явный опрос всех возможных ACK holders и порядок promotion/publication. Q1–Q3/Q19 открыты. Далее: durable compacted-FSM restart, timeline ancestry, partial promote/SetPrimary failure, stop confirmation agent, sync fallback/proxy failover.

## Доступность и лицензия

- `VALKV-LABS/pgcluster`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/LICENSE).
