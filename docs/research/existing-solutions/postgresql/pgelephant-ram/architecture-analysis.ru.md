# pgElephant/ram: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `be10315f3dd94f5492a26c596787b36d1410c2f6`. Граница: source trace; не сертификация продукта.

ramd — C HA daemon с libpq к bundled pgraft SQL APIs. Старый Go engine использует MemoryStorage, в отличие от standalone persistent wrapper. Ready SetHardState/Append сохраняют лишь память; HardState.Vote ошибочно публикуется как leader ID. Голос за candidate не означает победу. PG restart теряет term/vote.

Gate ramd_cluster_has_quorum принимает любой положительный leader ID, затем health API или majority healthy daemon nodes. Это не свежий control-quorum round trip. select_new_primary выбирает healthy standby с максимальным reported current_wal_lsn; scalar maximum reachable nodes не доказывает acknowledged history, timeline ancestry или eligibility при sync-set transition.

Promotion продолжается после failed stop_replication_on_node, вызывает ramd_postgresql_promote(config), меняет role, затем проверяет. Deployment должен согласовать selected ID и config-based local target; вызов не несёт atomic consensus decision/data certificate. Остановка replication candidate не fence недоступный old primary. Existing sessions/direct clients/paused hosts gate не охватывает.

Streaming/sync settings, backup/basebackup и role actions независимы. Peer addition не устанавливает PGDATA и не допускает data voter. Bundled engine не сохраняет durable control snapshot; backup не восстанавливает votes. Crash после PG promotion до daemon update требует reconciliation. Проверенный lease/stop-before-promotion recovery и SQL ReadIndex barrier не установлены. Это source-derived границы; daemon/privileged scripts/failover tests не запускались.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Bundled vote / entries / commit | Старый Go pgraft etcd MemoryStorage | Ready SetHardState/Append меняют memory; Vote публикуется как leader ID | PG restart теряет control promises/log; durable bundled control snapshot нет |
| Daemon primary / failover state | Cluster/context memory ramd и SQL observations | Health/leader-ID gate; max reachable standby LSN, затем native promote | Atomic decision/data certificate нет; role может разойтись после crash до daemon update |
| SQL data / recovery / backup | Native PGDATA/WAL и отдельные daemon actions | Streaming/sync settings, stop-replication, promote/basebackup | Backup не восстанавливает votes; candidate stop-replication не fence former primary |
| Membership / bootstrap | Bundled pgraft APIs и daemon peer metadata | Peer operations отдельно от PG catch-up | Полная control-plus-PG installation/admission не установлена |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| stable control state | MemoryStorage reset; Vote mistaken for leader | отсутствует |
| fresh failover authority | positive leader ID / health fallback | частично / свежий proof отсутствует |
| data eligibility | max reachable standby LSN; no certified prefix | частично |
| fencing | stop replication failure tolerated; old primary not fenced by candidate stop | частично |
| recovery/snapshot | PG backup separate from volatile control state | частично |

Статусы относятся к указанным путям, не к сертификации продукта. Непроверенные зависимости не объявляются доказанными.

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

- [pgraft/src/pgraft_go.go:273–302](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L273-L302)
- [pgraft/src/pgraft_go.go:1577–1626](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L1577-L1626)
- [ramd/src/ramd_pgraft.c:155–220](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_pgraft.c#L155-L220)
- [ramd/src/ramd_cluster.c:164–191](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_cluster.c#L164-L191)
- [ramd/src/ramd_failover.c:53–115](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L53-L115)
- [ramd/src/ramd_failover.c:159–201](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L159-L201)
- [ramd/src/ramd_failover.c:212–260](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L212-L260)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| vote → PG restart | MemoryStorage исчезла | identity не хранит прежний vote promise |
| old primary unreachable → promotion | только maximum reachable LSN | certified-history intersection/fence не установлены |
| PG promotion → daemon publication | PG role изменена до control completion | нужна restart reconciliation; общей transaction нет |
