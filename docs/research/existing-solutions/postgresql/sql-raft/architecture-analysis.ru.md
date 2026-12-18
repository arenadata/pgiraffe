# euforia/sql-raft: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `bb4ab091b98eaccbfa1677107f1822a6062183ae`. Граница: source trace; не сертификация продукта.

Процесс содержит исторический HashiCorp Raft с Bolt stable/log, file snapshots и JSONPeers. FSM лишь печатает commands; snapshot пишет `{}`, restore ничего не делает. SQL/WAL не входят в FSM. Makefile вызывает unversioned go get raft/raft-boltdb; lockfile точной historical revision нет. Нельзя молча подставить modern1.7/1.8 к старому AddPeer/JSONPeers API. Это граница версии dependency, не оправдание отсутствием toolchain.

Raft observations передаются stateMgr: event сохраняет latest state и сбрасывает timer; handleStateChange читает current leader и вызывает PG Start/Reassign/Demote/Promote. Initial leader запускает writable PG, follower настраивает recovery. Demote останавливает PG и запускает following, Promote выполняет pg_ctl через su и ждёт completion. Успех обновляет dbLeader/current state. Ошибка логируется; timer после попытки автоматически не перезапускается, повтор зависит от следующих observations. Role может измениться во время backup/start/promote; durable action epoch и post-wait authority recheck в dispatch отсутствуют.

configureFollower вызывает placeholder waitForMaster: TODO не проверяет реальный master. Basebackup выполняется лишь при отсутствии PG_VERSION, затем recovery.conf. Existing PGDATA используется без установленной rewind/divergence policy. Failed syncFromLeader start может перейти к recovery configuration; successful start ожидает child. Direct PG clients/existing sessions не ограничены stateMgr; paused old host/failed demotion требуют fencing сверх election timeout.

AddPeer/control membership отделены от backup/replay. Нет data-holder election predicate или sync-set transition machine, связывающей control majority с acknowledged WAL. WAL/streaming/replay/checkpoint/MVCC/COMMIT остаются native PG. Raft role не удостоверяет SQL history; SQL может завершиться до data eligibility другого узла. ReadIndex и durable SQL request outcomes этот management path не предоставляет.

Bolt хранит term/log под неизвестной historical library version, JSONPeers — состав, PGDATA — независимо durable WAL/pages, role/action state — memory. Crash после promotion до state sync не атомарен между control/data; требуется reconciliation, которой role dispatch не доказывает. `{}` snapshot достаточен для пустого FSM, не для PG bootstrap; это scope boundary, не дефект обещанного PG backup.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Raft term / log / peers | Исторический HashiCorp Bolt store, JSONPeers | Runtime передаёт Bolt stable/log; Makefile загружает unversioned dependencies | Exact historical persistence/reconfiguration не установлены; modern API не подставлен |
| Application FSM / snapshot | Print-only FSM; file SnapshotStore | Snapshot пишет {}; Restore no-op | Пустой control FSM snapshot не содержит PG image/WAL/physical repair |
| Observed role / dbLeader / timer | Memory stateMgr | Observation reset timer; resource success sync state; error logged | Durable action epoch нет; failed attempt не reset timer; restart должен заново проверить PG |
| SQL data / follower configuration | PGDATA/WAL/recovery.conf и subprocesses resource | Stop/Start/Promote; basebackup лишь без PG_VERSION | Rewrite config не исправляет divergent PGDATA; atomic control/PG install нет |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Ответы для PGiraffe

| Q | Результат |
| --- | --- |
| Q1 | Native WAL headers не меняются; представление command/control. |
| Q2 | API indexes, не record-end LSN. |
| Q3 | Protocol-epoch→PG-timeline mapping не установлен; реальные native promotion actions разобраны выше. |
| Q4 | Конкретные stores/durability описаны выше. |
| Q5 | Границы command/decision, не native WAL records. |
| Q6 | Native term-start WAL record нет; library/no-op отдельно. |
| Q7 | Native consensus resource manager не установлен. |
| Q8 | Term-to-native-WAL map не предоставлен. |
| Q9 | Границы snapshot/config выше; native checkpoint certificate нет. |
| Q10 | Prefix identity — protocol entry, не (term,endLSN). |
| Q11 | Existing PGDATA используется повторно; demote/reassign запускают recovery без установленного rewind/rebuild. |
| Q12 | Native speculative WAL admission bound не предоставлен. |
| Q13 | Rewind/rebuild не измерены. |
| Q14 | Command apply не решает native speculative-page persistence. |
| Q15 | Initial backup при отсутствующем PG_VERSION есть; полный crash-safe admission/repair protocol не установлен. |
| Q16 | Effect/progress связаны только в явно разобранном пути; MVCC отдельно. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [Makefile:1–21](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/Makefile#L1-L21)
- [raft/raft.go:95–113](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L95-L113)
- [raft/raft.go:180–198](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L180-L198)
- [raft/fsm.go:13–82](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/fsm.go#L13-L82)
- [state.go:166–210](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/state.go#L166-L210)
- [state.go:218–267](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/state.go#L218-L267)
- [resource/pgsql/postgres.go:135–201](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L135-L201)
- [resource/pgsql/postgres.go:283–310](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L283-L310)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Покрытие механизмов

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| library persistence | Bolt callbacks/version not pinned by project | partial / exact historical dependency unavailable |
| PG role action | observer -> timer -> resource command | established normal path; crash/lease coupling absent |
| data eligibility | no WAL certificate before control election | absent |
| rejoin | PG_VERSION shortcut; no rewind | partial |
| snapshot | empty FSM snapshot; PG backup separate | scope boundary |


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| role event → long resource command | leader/term меняются во время PG action | durable action epoch/recheck после wait не установлен |
| resource error → timer loop | error logged, timer не reset | retry может ждать новую observation |
| old PGDATA → follower recovery | PG_VERSION есть, backup пропущен | recovery.conf не исправляет divergence |
