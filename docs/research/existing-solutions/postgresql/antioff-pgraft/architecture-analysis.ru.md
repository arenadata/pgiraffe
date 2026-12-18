# antioff/pgraft: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `5f0f24a59399d815e137793f6a1b27564d1d22d2`. Граница: source trace; не сертификация продукта.

Исторический packaging fork содержит отдельные C/Go sources/dependencies и отличается от standalone pgElephant/pgraft. OBJS не включает pgraft_go_apply.c с прямым callback в SPI. Built enqueue bridge не вызывается Go applyEntry, dequeue_apply_entry не используется worker, который разбирает иную command queue. Проверены C/Go/header references, dlsym names и Makefile objects. Committed normal path логирует доступность и повышает Go appliedIndex без доставки SQL. Наличие SPI helper не даёт работающий replicated SQL pipeline.

Ready сохраняет entries/HardState до send, но игнорирует errors этих вызовов. PersistentStorage — wrapper над MemoryStorage, не полный etcd WAL server stack. Failed save не означает durable append. SQL effect transaction/applied ledger не закрывают разрыв: этот путь не связан.

Manual snapshot содержит literal pgraft_snapshot_data, не таблицы SQL/KV/client results. Configuration changes идут библиотеке без data installation и native PG membership. Native WAL, MVCC, обычный SQL, recovery/promotion вне pipeline. Restart consensus metadata не восстанавливает несвязанный FSM. Анализ не достраивает реализацию и не переносит поведение нового fork. Operational reads/dedup/sessions/repair здесь не установлены.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| HardState / entries | Исторический Go PersistentStorage над MemoryStorage | Ready вызывает persistence до send, но игнорирует returned errors | Durability после restart не следует из return; fork отличается от нового standalone |
| Go applied cursor | Go applyEntry | Повышается после logging availability без вызова built C enqueue | Cursor не удостоверяет SQL; worker не разбирает apply queue |
| SQL helper / local PG rows | C SPI helper в отдельном unbuilt bridge translation unit | Helper есть; цепочка committed-entry producer/consumer/build отсутствует | Operational replicated SQL effect/progress/prepared recovery не установлены |
| Snapshot / peer configuration | Go snapshot API / etcd membership | Manual data — literal pgraft_snapshot_data | Это не SQL/KV state; полного database restore из snapshot нет |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| commit-to-SQL | unbuilt direct callback; no Go enqueue/worker dequeue | связанный путь отсутствует |
| durable ACK | Ready persistence returns discarded | частично / разрыв при ошибке |
| §7 snapshot | literal placeholder data | полное состояние отсутствует |
| §6/§8 | library membership separate from PG data/read/session | частично |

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

- [pgraft/Makefile:1–6](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/Makefile#L1-L6)
- [pgraft/src/pgraft_go.go:1781–1828](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1781-L1828)
- [pgraft/src/pgraft_go.go:1954–1975](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1954-L1975)
- [pgraft/src/pgraft_go_apply.c:12–32](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_apply.c#L12-L32)
- [pgraft/src/pgraft_go_callbacks.c:13–28](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_callbacks.c#L13-L28)
- [pgraft/src/pgraft.c:316–345](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft.c#L316-L345)
- [pgraft/src/pgraft_util.c:426–460](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_util.c#L426-L460)
- [pgraft/src/pgraft_go.go:2641–2668](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L2641-L2668)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| Ready persistence error → send | storage error игнорируется | positive message не обязательно durable |
| Go apply → cursor advance | built SQL handoff не связан | restart не выводит SQL effect из progress |
| placeholder snapshot → compaction | literal payload без БД | SQL bootstrap из snapshot невозможен |
