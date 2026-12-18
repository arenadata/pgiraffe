# extio1/pg_leader: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `14a3e656552ec48bc07114a9d5280ba22d8e4756`. Граница: source trace; не сертификация продукта.

Preload устанавливает shmem hooks и worker на RecoveryFinished. Запрошена database connection, но назначение leader меняет shared leader_id, не recovery/promote PG. Socket routines обмениваются election/heartbeat structures; term/leader сбрасываются при новой shared memory. BGW_NEVER_RESTART отличает worker failure от устойчивого election service.

Follower голосует при строго большем term, меняя volatile term до socket write. Candidate увеличивает electorate_size для каждого ElectionResponse без проверки term/distinct sender в этой точке. Для duplicate/stale response/restart нужны controls; sender ID/socket не обеспечивают durable one-vote-per-term. Stable vote/log freshness нет; crash может забыть голос и выдать другой в том же внешнем term.

Это election experiment: log matching/current-term commit/data apply/membership log/FSM snapshot/client result state отсутствуют. Native SQL работает по PG roles/settings; shared leader_id не fence другие узлы. WAL/MVCC/direct sessions/physical rejoin не изменены. Полезны worker/socket plumbing и границы, не демонстрация safe primary election. Host scripts/runtime cluster не запускались.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Term / leader ID | shared_info_node в PG shared memory | Follower повышает term до socket response; leader assignment пишет shared ID | Новая shmem задаёт term0/leader−1; durable one-vote promise нет |
| Role / electorate count / sockets | Election worker process и socket routines | Candidate считает scalar без term/distinct-sender check в этой точке | BGW_NEVER_RESTART; persisted electorate/election recovery нет |
| Data log / apply / snapshots | В election experiment отсутствуют | User-data mutation/FSM apply нет | Snapshot/replay/member restore path нет |
| PG SQL authority | Native PG вне shared leader-ID assignment | Assignment не делает native promote/SQL fence | PG roles/data не восстанавливаются из leader ID |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| Figure2 stable vote | volatile term update before socket response | отсутствует |
| election response identity | scalar increment lacks term/distinct sender check | частично |
| data consensus | no log/apply/commit/snapshot | вне назначения эксперимента |
| native PG authority | leader_id assignment no promote/fence | отсутствует |

Статусы относятся к указанным путям, не к сертификации продукта. Непроверенные зависимости не объявляются доказанными.

## Ответы для PGiraffe

| Q | Результат |
| --- | --- |
| Q1 | Native WAL headers не меняются; представление command/control. |
| Q2 | Log index в election-only path отсутствует. |
| Q3 | Protocol term отдельно от timeline; mapping promotion отсутствует. |
| Q4 | Конкретные stores/durability описаны выше. |
| Q5 | Election/heartbeat messages, не replicated entries. |
| Q6 | Native term-start WAL record нет; library/no-op отдельно. |
| Q7 | Native consensus resource manager не установлен. |
| Q8 | Term-to-native-WAL map не предоставлен. |
| Q9 | Границы snapshot/config выше; native checkpoint certificate нет. |
| Q10 | Entry-prefix matching отсутствует. |
| Q11 | Native divergent-primary rewind policy в этом пути нет. |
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

- [src/leader_main.c:48–77](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L48-L77)
- [src/leader_main.c:95–112](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L95-L112)
- [src/node.c:35–41](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/node.c#L35-L41)
- [src/routines.c:192–209](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L192-L209)
- [src/routines.c:220–250](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L220-L250)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| vote response → restart | term только shared memory | прежний promise забыт |
| stale/duplicate response → electorate count | scalar без identity/term guard | count может не отражать уникальных current-term voters |
| leader assignment → SQL service | shared ID изменён; PG authority прежняя | SQL promote/fence invariant не предоставлен |
