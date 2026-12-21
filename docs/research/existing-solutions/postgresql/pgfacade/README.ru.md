# 3ilib0ba/PgFacade

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`e1d2e7da1e37531943eef26e310211985c7bd03d`](https://github.com/3ilib0ba/PgFacade/tree/e1d2e7da1e37531943eef26e310211985c7bd03d). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/3ilib0ba--PgFacade`. Исходники проекта не изменялись.

## Архитектура
Java/Quarkus proxy и PG orchestrator с собственным Netty Raft (`pgfacade-protocol`). Raft переносит PG instance metadata, settings notifications, switchover, archiver/load-balancer metadata, **не SQL/WAL пользователя**. Orchestrator действительно создаёт `RaftServerImpl` с FSM callback. [Создание](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/PgFacadeRaftServiceImpl.java#L76-L98), [команды](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java#L50-L82).

## Границы протокола/persistence по коду
Operations log — `ConcurrentHashMap`, term/vote/progress находятся в `RaftServerContext`, initial 0/-1. Прочитанный election path меняет term/votedFor в памяти без durable hard-state callback. Persisted **application metadata** `RaftFileBasedStorage` не заменяют durable vote/log. [Log](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftServerOperationsLog.java#L14-L49), [context](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/model/internal/RaftServerContext.java#L35-L65), [vote](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftElectionProcessor.java#L43-L82). Crash/restart safety Figure 2 из этого пути не следует.

Leader commit проверяет `term(n)==currentTerm`, но пропускает старые entries и вызывает FSM только для выбранных current-term indices. Follower прыгает к `min(leaderCommit,lastIndex)` и вызывает единственную запись; `callStateMachine` не проходит промежуточные индексы. [Commit](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftCommitProcessor.java#L43-L93), [single-entry apply](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftCommitProcessor.java#L100-L146). Конкретный сценарий по коду: batch продвигает follower commit, промежуточные metadata-команды пропускаются вопреки ordered apply. Для old-term нужен indirect prefix apply §5.4.2, не только численный commit. Эксперимент не выполнялся. Deep recheck подтвердил отдельный suffix-replacement gap: deletion не снижает effectiveLastIndex, replacement append пропускается, success может рекламировать прежний tail.

Application ловит apply errors, но двигает `lastCommitIdx` и будит waiters. [Error path](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java#L101-L109). Snapshot — chunks application files, не PG pages. Membership заменяет peer set в commit processor; joint-quorum proof в этом прицельном разборе не установлен.

## Native PG/failover
SQL использует native WAL/MVCC/replication; optional sync strategy настраивает PG sync names, не data entries Raft. Switchover делает `pg_promote()`, удаляет прежние standby из-за timeline, а удаление старого primary асинхронно; rewind явно TODO. [Порядок/repair](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/orchestrator/impl/PostgresOrchestratorImpl.java#L594-L630). Между promote нового и завершением удаления старого нужен дополнительный fencing/access proof. SQL visibility barrier, ReadIndex, client serial deduplication этими control commands не установлены.

## Доказательность/PGiraffe
Прочитаны construction, собственные election/log/commit/FSM, promotion. Java build/deployment/авторские тесты не запускались. Q4/Q8–Q10/Q13–Q17: полезно различать **durable control protocol и persisted final metadata**, полный prefix apply и неатомарные orchestration effects. Q1–Q3/Q19 вне scope. До reuse нужно разрешить stable log/term/vote, ordered prefix apply, apply errors, joint membership, crash recovery, stop-before-open. Корректность реализации не сертифицирована.

## Доступность и лицензия

- `3ilib0ba/PgFacade`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
