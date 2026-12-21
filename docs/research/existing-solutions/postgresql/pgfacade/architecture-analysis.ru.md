# 3ilib0ba/PgFacade: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `e1d2e7da1e37531943eef26e310211985c7bd03d`. Граница: source trace; не сертификация продукта.

Java/Quarkus orchestrator создаёт custom Netty RaftServerImpl и регистрирует PgFacadeRaftStateMachineImpl. SQL проходит proxy в native PG; consensus payload — instance/settings/switchover/archive/load-balancer metadata. Control commit не является user transaction commit. Stores: in-memory concurrent log и atomic term/vote/commit/apply, metadata files и независимо durable PGDATA.

Election processor проверяет lexicographic freshness/one-vote в памяти. Term/votedFor меняются до VoteResponse, но stable write callback в context/log/election path отсутствует. Restart создаёт default context/log, тогда как metadata files могут сохраниться. Persisted final metadata не восстанавливает vote и authoritative prefix. Это граница Figure2 crash safety, не недостаток atomic variables для concurrency.

Append handler отклоняет lower term, проверяет predecessor, обрабатывает лишь первый operation, затем commit/shrink/success с полным effectiveLastIndex. **Conflict replacement нарушен:** removeAllStartingFrom удаляет map entries, но не снижает realLastIndex/effectiveLastIndex, повышает firstIndex. Следующий newIndex>effectiveLastIndex ложен, replacement не добавляется, success может рекламировать прежний tail. ACK не обязательно удостоверяет matching request prefix. Для compacted predecessor нужен сохранённый boundary term; missing map entry с term0 недостаточен.

Leader commit пропускает old-term entries и вызывает FSM лишь для выбранных current-term entries. Follower прыгает к min(leaderCommit,lastIndex), применяет только одну запись. callStateMachine не проходит unapplied prefix. Если commit перескочил несколько entries или current-term quorum косвенно commit старые, cursor проходит metadata commands без apply. §5.4.2 ограничивает прямой commit, не применение косвенно committed prefix. Root независимо проверил путь; Java fault runtime не заявлен.

Application operationCommitted ловит serialization/side-effect errors, но повышает lastCommitIdx и освобождает awaitCommit latches. Await success не доказывает metadata/external action success. In-memory cursor не решает restart repair. Jackson/FileUtils переписывают файлы напрямую; per-file locks не дают atomic set install/fsync protocol state. Snapshot собирает три metadata chunks под locks, loadChunks перезаписывает по одному, затем processInstallSnapshot восстанавливает runtime views. Crash mid-install оставляет смешанные файлы; PG pages/WAL туда не входят.

Membership command очищает/заменяет peer wrappers при apply. Dual-majority joint configuration §6 или иной доказанный transition здесь не установлен; wrappers могут сбросить replication progress. Control membership не допускает PG candidate по данным.

Switchover отдельно выбирает standby, делает SELECT pg_promote(), удаляет прочие standby из-за timeline и асинхронно удаляет old primary. pg_rewind — TODO. После promotion до удаления есть интервал; exclusive SQL authority требует дополнительных access/stop/fence доказательств. Existing/direct sessions, delayed cancellation, paused old host не fence одним metadata role. Native sync settings могут ограничивать ACK, но не исправляют durable control/apply и не доказывают acknowledged WAL каждого candidate. SQL ReadIndex-to-MVCC/request dedup этот log не обеспечивает.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Term / vote / role / log indices | Atomics RaftServerContext и ConcurrentHashMap RaftServerOperationsLog | Memory updates; stable callback в проверенном пути нет | Constructor defaults теряют прежние promises; final metadata files не восстанавливают accepted history |
| Accepted operations / conflict suffix | ConcurrentHashMap и effectiveLastIndex/realLastIndex/firstIndex | removeAllStartingFrom удаляет entries, не снижая tail; replacement может пропускаться | ACK может рекламировать отсутствующий suffix; durable truncation/reopen не установлен |
| Commit / apply / client waiters | Cursors RaftCommitProcessor; FSM lastCommitIdx и CountDownLatch map | Follower прыгает к одной entry; leader пропускает old-term apply; errors ловятся до latch release | Cursor проходит unapplied/failed metadata; volatile waiters не durable result |
| Application metadata / snapshot chunks | Файлы node/archive/load-balancer RaftFileBasedStorage | Per-file locks, direct writes; snapshot устанавливает файлы последовательно | Atomic generation нет; crash смешивает chunks; PGDATA в snapshot нет |
| PG role / data | Native PG instances и async platform deletion | pg_promote до async delete old primary; rewind TODO | Metadata restore не доказывает stop old PG и не исправляет divergence |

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
| Q9 | Metadata files — snapshot chunks; atomic installation/persistent protocol boundary отсутствуют. |
| Q10 | Prefix identity — protocol entry, не (term,endLSN). |
| Q11 | Удаление после promotion; pg_rewind TODO, old-primary delete асинхронно. |
| Q12 | Native speculative WAL admission bound не предоставлен. |
| Q13 | Rewind/rebuild не измерены. |
| Q14 | Command apply не решает native speculative-page persistence. |
| Q15 | Полный data install отсутствует/недоступен, как указано выше. |
| Q16 | Effect/progress связаны только в явно разобранном пути; MVCC отдельно. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [orchestration/src/main/java/com/lantromipis/orchestration/service/impl/PgFacadeRaftServiceImpl.java:76–98](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/PgFacadeRaftServiceImpl.java#L76-L98)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftServerOperationsLog.java:14–93](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftServerOperationsLog.java#L14-L93)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/model/internal/RaftServerContext.java:35–65](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/model/internal/RaftServerContext.java#L35-L65)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftElectionProcessor.java:43–112](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftElectionProcessor.java#L43-L112)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/impl/RaftServerImpl.java:469–626](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/impl/RaftServerImpl.java#L469-L626)
- [pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftCommitProcessor.java:43–146](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftCommitProcessor.java#L43-L146)
- [orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java:50–142](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java#L50-L142)
- [orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/RaftFileBasedStorage.java:63–140](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/RaftFileBasedStorage.java#L63-L140)
- [orchestration/src/main/java/com/lantromipis/orchestration/orchestrator/impl/PostgresOrchestratorImpl.java:594–630](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/orchestrator/impl/PostgresOrchestratorImpl.java#L594-L630)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Покрытие механизмов

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| stable term/vote/log | memory context/map; metadata files are separate | absent crash-stable protocol path |
| matching suffix | delete leaves effective tail; replacement skipped | source-established gap; independently rechecked |
| ordered prefix apply | follower one-entry jump; leader skips inherited entries | source-established gap; independently rechecked |
| apply failure | catch then progress/latch release | error outcome not certified successful effect |
| membership/snapshot | peer replacement; sequential metadata-file install | partial; joint proof/atomic install absent |

## Окна crash/error

Source-derived, не runtime fault test.

| Boundary | State | Recovery / invariant |
| --- | --- | --- |
| conflict delete → ACK | old tail still advertised; replacement absent | matching-prefix promise unavailable |
| apply error → waiter release | effect may fail; progress success visible | restart reconciliation/error policy needed |
| snapshot chunk1 → crash | mixed metadata files possible | no atomic set install |
| pg_promote → async old-primary delete | new primary exists before old-instance stop proven | additional fencing needed |
