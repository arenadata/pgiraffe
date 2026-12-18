# howlerops/orochi-db: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `38f0228648b344829ce62b0a27286fe1067d66f2`. Граница: source trace; не сертификация продукта.

Существенно различаются две сборки: default PGXS использует success-returning Raft stubs; `RAFT_INTEGRATION` включает собственный protocol/worker. Нельзя переносить гарантии между ними. SQL исполняется на PG participants через libpq. Координатор делает PREPARE, предлагает решения PREPARE/COMMIT/ABORT, затем COMMIT PREPARED/ROLLBACK PREPARED. Payload — GID и текст решения, не WAL и не полное состояние participants.

**Реальная граница процессов:** `local_raft_node` — static process-local pointer, назначаемый только `orochi_raft_worker_main`. Shared memory публикует leader/term/commit counters, не очередь запросов. Executor backends вызывают prepare_transaction/commit_transaction/abort_transaction; все три передают управление submit_transaction, который после shared leadership проверяет NULL pointer и отказывает. Worker только вызывает raft_tick и обновляет shared state. Проверены C/header references, назначения pointer, shared-state structure и tracker; альтернативная queue/latch/shared-command submission не найдена. Optional full code не устанавливает рабочий backend-to-worker proposal. SQL snapshot/RPC helpers требуют тот же локальный pointer.

Backend продолжает работу: PREPARE logging — best effort; ошибка COMMIT logging, timeout и nonleader допускают COMMIT PREPARED. Если один participant committed, а второй недоступен, ERROR оставляет смешанный committed/prepared outcome. Native PG сохраняет prepared state в собственном 2PC/WAL, но rollback координатора не отменяет завершённый COMMIT PREPARED. Process-local GID/status hash не является устойчивым решением для recovery.

Даже in-worker submit различает стадии: tracker хранит index/term/hash; wait может проверить запись при local node, но backend fallback считает advancement index успехом. Apply меняет volatile tracker и вызывает optional callback; сам он не перечисляет и не разрешает pg_prepared_xacts. Устойчивая startup reconciliation исходного participant set, решения и outcomes в проверенном пути не установлена. Динамически все вспомогательные transaction-manager API не испытывались.

Независимые свойства protocol важны и при несвязанном backend: matching/current-term commit находятся в raft.c. Hard-state/log persistence после I/O failure могут выдать WARNING и вернуться через void, поэтому следующий RPC response не удостоверяет stable term/vote/log. Hard state перезаписывается in-place. Изменение peers через API не доказывает committed joint transition. Snapshot API переносит supplied bytes и границы log без контракта полного PG prepared/data install.

Backend read-index fallback возвращает shared last_committed_index без quorum round trip и без привязки PG snapshot к applied decision. Direct SQL visibility, fencing, promotion, retries/dedup остаются отдельными. Source-derived schedule: обычный leader backend → успешный PREPARE participants → proposal false из-за NULL pointer → первый COMMIT PREPARED успешен → crash до второго. Первый outcome и второй prepared state устойчивы, quorum decision/reconciler не установлен. Это не выполненный cluster fault test.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| term / votedFor | Custom RaftNode worker и hard-state file | In-place write/fsync; persistence void с WARNING при failure | Durable-before-response при error не обеспечен; file state отдельно от participant WAL |
| Decision entries / commit / applied | Raft log file worker и in-memory cursors RaftLog | Log write/fsync может вернуть void с warning; apply callback обновляет tracker | Backend/peer SQL RPC не достигают worker-local node; полный рабочий recovery path отсутствует |
| GID → index/term/hash/status | transaction_tracker через hash_create в process TopMemoryContext | Process-local изменения под named LWLock; hash не shared/durable | Теряется при restart процесса; полный prepared-outcome snapshot/durable resolver не установлен |
| Participant effects / prepared transactions | PGDATA/WAL каждого remote PG; current_dtxn в памяти backend | Native PREPARE/COMMIT PREPARED по participants; decision gate fail-open | Prepared state переживает PG recovery; coordinator rollback не отменяет committed participant; reconciliation исходных participants/outcomes не установлена |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

Native PREPARE/COMMIT PREPARED state принадлежит WAL/2PC recovery каждого participant PG, не process-local tracker worker.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| backend decision submission | all prepare/commit/abort wrappers use worker-local NULL node | связанный путь отсутствует |
| decision before participant effect | executor continues on proposal/wait/nonleader failure | обязательный барьер отсутствует |
| Figure2 stable state | void persistence warning; callers can continue | частично / разрыв при ошибке |
| 2PC restart | PG participant prepared state; no established durable decision resolver | частично |
| §8 reads | backend shared-index fallback has no quorum round trip | SQL барьер отсутствует |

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
| Q16 | Native PREPARE/COMMIT PREPARED реальны, но disconnected/fail-open decision gate не обеспечивает quorum before effect. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [extensions/postgres/Makefile:59–66](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59-L66)
- [extensions/postgres/src/consensus/raft_integration.c:81–101](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L81-L101)
- [extensions/postgres/src/consensus/raft_integration.c:201–276](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L201-L276)
- [extensions/postgres/src/consensus/raft_integration.c:324–377](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L324-L377)
- [extensions/postgres/src/consensus/raft_integration.c:465–596](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L465-L596)
- [extensions/postgres/src/consensus/raft_integration.c:600–654](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L600-L654)
- [extensions/postgres/src/consensus/raft_integration.c:1369–1380](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L1369-L1380)
- [extensions/postgres/src/executor/distributed_executor.c:1560–1685](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/executor/distributed_executor.c#L1560-L1685)
- [extensions/postgres/src/consensus/raft.c:669–722](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L669-L722)
- [extensions/postgres/src/consensus/raft.c:1818–1857](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1818-L1857)
- [extensions/postgres/src/consensus/raft_log.c:481–513](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_log.c#L481-L513)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Замкнутая трасса peer RPC и tracker

Worker отправляет RequestVote через libpq SELECT orochi.raft_request_vote. SQL definition связывает имя с orochi_raft_request_vote_sql; обычный remote backend достигает NULL guard того же worker-local pointer и ERROR. AppendEntries использует такой же SQL transport/guard. Следовательно отсутствие bridge мешает не только backend proposals, но и приёму RPC между workers в данной optional сборке. При SQL error sender помечает peer inactive и возвращает default response. Transaction tracker создан hash_create в TopMemoryContext; named LWLock не превращает его в shared hash. Shared commit counters не заменяют доставку решения и durable prepared recovery.

- [sender vote](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1655-L1696)
- [sender append](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1740-L1788)
- [SQL bindings](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/sql/orochi--1.0.sql#L940-L958)
- [receiver vote](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L1607-L1634)
- [receiver append](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L1665-L1684)
- [tracker](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L800-L823)


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| PREPARE → failed proposal | participants durable prepared; quorum decision нет | executor продолжает, decision-before-effect не обеспечен |
| первый COMMIT PREPARED → crash coordinator | один committed, другой prepared | rollback не отменяет первый; durable resolver не установлен |
| term/vote write error → response | persistence warning/void; memory может продвинуться | stable-state premise Figure2 при error не обеспечена |
