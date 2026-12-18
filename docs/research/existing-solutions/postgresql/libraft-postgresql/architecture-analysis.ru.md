# aravindgopall/libraft: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `ac6776a17aa87c7f7f2701af99972ff08cc28dea`. Граница: source trace; не сертификация продукта.

RaftPostgresT реализует чтение/insert/delete log. Term/vote persistence и application FSM поднимаются из enclosing monad, не обеспечиваются этим PG adapter. Entry содержит sequential index/term/command/issuer/hashes. Physical WAL/timeline/native SQL не являются replicated history.

Event transition вычисляет actions, сохраняет изменённый term/vote и при returned failure бросает ошибку до actions, затем применяет committed entries. Порядок значим при действительно stable enclosing persistence. Range SELECT не имеет ORDER BY, хотя suffix transport ожидает порядок; delete/insert отдельны без explicit общей transaction в модуле. Crash между ними требует peer reconciliation.

Predecessor check и lexicographic freshness есть. Empty AppendEntries не обновляет commit в проверенной ветке, idle follower может отставать. Leader incrCommitIndex повышает N=commitIndex+1 по term tip, а не term[N]. Source-derived schedule §5.4.2: old-term N на majority, current-term tip только на leader → tip-term test разрешает commit N без current-term quorum. Это воспроизводит мотив Figure8, не выполненный distributed test.

applyLogEntries повышает volatile lastApplied перед read/apply; missing log/failed apply вызывают panic. FSM generic, его persistence вне SQL log module. Сам increment не доказывает durable skip: panic останавливает execution, restart зависит от monad. Client serial/result caches и heartbeat-confirmed reads библиотеки не являются native PG ReadIndex/MVCC. Полный database snapshot, durable cache restore и dynamic membership не реализованы adapter; static configuration нельзя представлять как native PG failover.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Term / vote | PersistentState enclosing monad, поднятый RaftPostgresT | Event loop сохраняет изменённый state до actions, бросает error при failure | PG adapter не реализует этот storage; durability/restart contract внешний |
| Entries index/term/command/issuer/hashes | PostgreSQL entries table | INSERT/DELETE отдельными calls; range SELECT без ORDER BY | Atomic delete-plus-replace явно нет; restart видит PG committed state; row order не гарантирован |
| commitIndex / lastApplied / FSM / client cache | Generic event state и enclosing application monad | Volatile lastApplied повышается до read/apply; failures panic | Atomic PG effect/progress/cache recovery не установлена; volatile increment не доказывает durable skip |
| Configuration / snapshots | Static node configuration; generic library interfaces | PGDATA snapshot/install в adapter нет | Persistence term/log не является data/member/client-cache bootstrap |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| stable vote | event loop writes before actions; storage monad external | частично |
| §5.4.2 current-term rule | tip term used for candidate N | корректный тест candidate отсутствует |
| ordered prefix | range query no ORDER BY; empty AE commit unchanged | частично |
| effect/progress | generic monad; volatile cursor before apply; panic on failure | частично |
| §6/§7/§8 | static config; generic reads/cache; no PG state snapshot | частично |

Статусы относятся к указанным путям, не к сертификации продукта. Непроверенные зависимости не объявляются доказанными.

## Ответы для PGiraffe

| Q | Результат |
| --- | --- |
| Q1 | Native WAL headers не меняются; представление command/control. |
| Q2 | API indexes, не record-end LSN. |
| Q3 | Protocol term отдельно от timeline; mapping promotion отсутствует. |
| Q4 | Конкретные stores/durability описаны выше. |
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

- [src/Raft/Log/PostgreSQL.hs:139–195](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs#L139-L195)
- [src/Raft.hs:304–324](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L304-L324)
- [src/Raft.hs:548–605](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L548-L605)
- [src/Raft/Follower.hs:43–95](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L43-L95)
- [src/Raft/Follower.hs:105–135](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L105-L135)
- [src/Raft/Leader.hs:188–219](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Leader.hs#L188-L219)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| delete suffix → replacement append | SQL calls отдельны; suffix может исчезнуть | нужна peer reconciliation; atomic replacement нет |
| old-term majority → commit test | tip current-term, N old-term | проверен неверный term; source Figure8 schedule |
| volatile lastApplied → failed effect | cursor выше до error/panic | не proof durable skip; enclosing recovery неизвестна |
