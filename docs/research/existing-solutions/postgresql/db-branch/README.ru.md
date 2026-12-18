# db-branch/db-branch

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`227b2b86c4fc4cd9f28e847ee77679545afd8fe5`](https://github.com/db-branch/db-branch/tree/227b2b86c4fc4cd9f28e847ee77679545afd8fe5). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/db-branch--db-branch`. Исходники проекта не изменялись.

## Scope: consensus каталога управления БД
Go service использует HashiCorp Raft для bases, branches, размещения узлов, operations, modules, credentials. Это не Raft-поток транзакций PG: SQL-БД — управляемые артефакты за engine adapter. [State/command schema](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L22-L106). Persistent mode создаёт Bolt log/stable store и file snapshots, есть явный in-memory mode. Адаптеры действительно передаются в `raft.NewRaft`. [Создание](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L107-L138).

Metadata write -> `ApplyAt` leader/forwarder -> `raft.Apply` -> FSM -> optional `OnApply` notification. Возвращённый committed index и локальный applied follower намеренно разделены. [Write path](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L299-L343), [FSM callback](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L684-L700). Snapshot/restore сериализуют каталог, не страницы PG. [Snapshot](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1376-L1387), [restore](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1419-L1435). Deep review проследил persistence callbacks exact HashiCorp1.8.0/Bolt2.4.2; полный аудит library не заявляется.

## Data/recovery/client boundary
Base replication loop переносит **base snapshots**, отдельно от Raft catalog replication. На прочитанном пути нет index-to-LSN mapping/SQL commit hook. WAL/checkpoints/MVCC остаются в PG engine. Commit каталога не означает завершённый local filesystem/runtime effect: Deep trace различает dropped `OnApply` notifications и actual base reconciliation: принятые snapshots повторно перечисляются до AddReplica; реальные transfer crash tests не выполнены. Raft snapshot не воссоздаёт отсутствующий base image и его WAL.

Это не обещанная HA replicated PG primary, поэтому отсутствие SQL replay gate/primary fencing — граница scope. Raft membership регистрирует control servers, не sync replicas PG. API/proxy routing не равно §8 dedup SQL-команд, control barrier не даёт linearizable SQL read. Q4/Q8–Q10/Q13–Q17: полезно разделение catalog/data и committed/materialized; Q1–Q3/Q19 из consensus не следуют.

Deep review проследил receive→re-enumerate→properties→AddReplica и restart reconciliation. Пять focused author tests прошли: catalog reopen/error outcome и replication full/rebuild/failure; replication использует doubles, PG/ZFS service/crash cluster не запускались. Далее: real physical-transfer crash/admission и полные membership/storage failure campaigns. Полный product safety audit не заявляется.

## Доступность и лицензия

- `db-branch/db-branch`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.


Углублённый проход18 декабря выполнил пять focused author tests: catalog reopen/error outcome и replication full/rebuild/failure. Все прошли; границы mocks/не-PG описаны в архитектурном разборе.
