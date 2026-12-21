# euforia/sql-raft

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`bb4ab091b98eaccbfa1677107f1822a6062183ae`](https://github.com/euforia/sql-raft/tree/bb4ab091b98eaccbfa1677107f1822a6062183ae). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/euforia--sql-raft`. Исходники проекта не изменялись.

## Исторический HA-эксперимент
Go wrapper создаёт старый HashiCorp Raft с Bolt stable/log, file snapshots, JSONPeers. FSM только печатает entries, snapshot пишет `{}`, restore пустой. **SQL/WAL не являются FSM.** [Создание](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L95-L113), [FSM](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/fsm.go#L13-L82).

Реальный путь реагирует на Raft role observations: state manager start/reassign/demote/promote PG resource. Demotion останавливает PG и запускает follower; promote вызывает native `pg_ctl`. Basebackup выполняется лишь при отсутствующем PG_VERSION, затем пишется recovery.conf. [Dispatch](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/state.go#L166-L210), [follower init](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L160-L201), [demote/promote](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L283-L310). Raft `AddPeer`/forwarding отделён от PG catch-up. [Join](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L180-L198).

Архитектура: election/control log + native PG WAL. SQL/MVCC/streaming/client commit остаются PG; на пути observer нет quorum-certified WAL prefix, data freshness vote или SQL apply barrier. Перезапись recovery.conf не исправляет divergent PGDATA: нужен rewind/rebuild contract. Role observation не доказывает failover без потери подтверждённых данных. SQL ReadIndex, dedup/session migration не установлены.

Source review без build/deployment/авторских тестов; старые unpinned dependencies и privileged commands не запускались. Q4/Q8–Q10/Q13–Q17: компактный пример **role event Raft против lifecycle PG**, не образец safety. Далее: pin dependencies, data admission/fencing, divergent repair, partial transition/restart tests. Q1–Q3/Q19 вне реализации.

## Доступность и лицензия

- `euforia/sql-raft`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
