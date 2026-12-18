# MasahikoSawada/pg_raft: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `320d2cb89a5a971ed2b3f9430b16a5ed20344da1`. Граница: source trace; не сертификация продукта.

PGXS связывает pg_raft.o/worker.o/comm.o/dslist.o; отдельный raft.c не включён. Preload регистрирует database-connected worker на RecoveryFinished. RPC идут libpq SQL calls в shared comm queue, затем worker dispatch. В отличие от Orochi backend/worker bridge существует. Для physical standby election это не готово: writable catalog worker не работает во время recovery.

PG tables содержат term/vote columns и text log; term обновляется, но voted_for replacement пропущен, как установлено ниже. Volatile group state восстанавливается из tables. Startup читает last-entry pair из uncommitted rows отдельно от committed progress; committed-only history может дать неверный tail. Term tuple updates используют local WAL; vote replacement пропущен. Transaction settings/response queue ordering остаются отдельной непроверенной ACK-границей.

Leader proposal находится под UNUSED; follower AppendEntries оставляет actual append как XXX, но может ответить success при matching predecessor. Payload не становится durable replicated log. Freshness term>= AND index>= вместо term-first: term8/index100 отвергается при local term7/index150. Это ограничение liveness, само по себе не safety counterexample.

Catalog persistence и queue wiring полезны независимо, но полный append/commit/FSM и snapshot install в built prototype отсутствуют. Peer catalog edits не доказывают §6 membership. SQL effects/reads/2PC recovery, promotion/repair/client dedup не обеспечиваются message tables. Unbuilt raft.c не следует считать завершённым alternate engine.

**Независимое исправление 2026-12-18: vote column не заменяется.** `Nattrs_node_state=2`: current_term attribute1, voted_for attribute2. `bool replaces[2]={true}` инициализирует `{true,false}`; `heap_modify_tuple` заменяет term, но сохраняет старый vote, несмотря на вычисление `values[voted_for]`. Actual vote handler меняет память и вызывает `save_node_state`; updater начинает/фиксирует собственную PG transaction только вне уже активной. Затем dispatch публикует `req->called`/latch; startup перечитывает persisted voted_for. Поэтому даже successful COMMIT не сохраняет новый granted vote. Enclosing-transaction/ACK timing — отдельный вопрос, не исправляющий пропущенную замену column. Это source-level defect pinned prototype, независимо подтверждённый native tuple API; PG double-vote/power-loss experiment не выполнялся. Official PG16 ссылка подтверждает API contract, не target runtime extension. [column layout](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.h#L32-L34), [updater](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351), [startup reader](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L275-L305), [vote caller](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L901-L915), [save helper](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L378-L391), [dispatch completion](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L1030-L1061), [native heap_modify_tuple API](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/access/common/heaptuple.c#L1189-L1236)

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Term / vote / node configuration | PG tables и worker memory | Updater меняет term, voted_for replacement=false | Startup читает прежний vote; tuple COMMIT не сохраняет пропущенную замену column |
| Text log / committed rows / advertised tail | PG log tables и startup queries worker | Uncommitted tail читается отдельно от committed progress | Committed-only rows могут дать неверный tail; полного log snapshot нет |
| Incoming RPC queue | Shared-memory comm queue от SQL/libpq | Enqueue, затем worker dispatch; queue не durable log | Queue loss отдельно от PG table recovery; writable worker не работает на physical standby в recovery |
| Replicated effect / applied progress | Built worker path | Leader proposal под UNUSED; follower append XXX | Полные replicated SQL apply/progress/member/data snapshot отсутствуют |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| process bridge | libpq SQL -> shared queue -> worker | установлено |
| vote persistence | actual handler→updater, но voted_for replacement=false | correct vote-column persistence отсутствует; source-level |
| replicated append | UNUSED proposal; follower append XXX | завершённый путь отсутствует |
| freshness | term AND index; rejects valid fresher shorter candidate | частично / ограничение liveness |
| §6/§7/§8 | no completed data/member/client lifecycle | отсутствует |

Статусы относятся к указанным путям, не к сертификации продукта. Непроверенные зависимости не объявляются доказанными.

## Ответы для PGiraffe

| Q | Результат |
| --- | --- |
| Q1 | Native WAL headers не меняются; представление command/control. |
| Q2 | API indexes, не record-end LSN. |
| Q3 | Protocol term отдельно от timeline; mapping promotion отсутствует. |
| Q4 | PG table term update реален; vote replacement пропущен несмотря на transaction/ACK success. |
| Q5 | Границы command/decision, не native WAL records. |
| Q6 | Native term-start WAL record нет; library/no-op отдельно. |
| Q7 | Native consensus resource manager не установлен. |
| Q8 | Term-to-native-WAL map не предоставлен. |
| Q9 | Границы snapshot/config выше; native checkpoint certificate нет. |
| Q10 | Prefix identity — protocol entry, не (term,endLSN). |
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

- [Makefile:1–12](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/Makefile#L1-L12)
- [pg_raft.c:49–78](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L49-L78)
- [comm.c:1–20](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L1-L20)
- [comm.c:250–282](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L250-L282)
- [pg_raft.c:310–351](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351)
- [worker.c:290–342](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L290-L342)
- [worker.c:690–715](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L690-L715)
- [worker.c:850–920](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L850-L920)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| matching predecessor → success | append нового entry остаётся XXX | response не удостоверяет persistence команды |
| committed-only table → restart | committed rows устойчивы; tail query пуста | advertised last-entry pair может быть неверной |
| queue receipt → worker loss | shared queue не durable command log | SQL RPC acceptance отдельно от durable action |
