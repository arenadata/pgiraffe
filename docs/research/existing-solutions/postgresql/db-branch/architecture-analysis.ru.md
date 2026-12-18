# db-branch/db-branch: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `227b2b86c4fc4cd9f28e847ee77679545afd8fe5`. Граница: source trace; не сертификация продукта.

Это management-catalog FSM, не PG write replica. Open создаёт HashiCorp Raft1.8.0 с Bolt log/stable2.4.2 и file snapshots либо explicit in-memory. Bolt по умолчанию NoSync=false; StoreLogs/Set/DeleteRange используют writable transactions и возвращают Commit errors. HashiCorp persistVote сохраняет term/candidate bytes до grant, при error отказывает; setCurrentTerm panic при stable-store failure. Это реальные durability callbacks, отдельные от PG SQL effects.

ApplyAt проверяет protocol version, применяет на leader или forward API. applyLeader ждёт Raft Apply Error, проверяет FSM Response и возвращает index. Forwarded index означает leader commitment, не local follower apply. waitApplied ждёт максимум пять секунд, но возвращает nil при deadline expiry; GetBase/ListBases читают local FSM. Нельзя считать forwarding/wait доказательством fresh local read. Это catalog reads, не PG ReadIndex/MVCC.

FSM.Apply decode → lock catalog → apply → unlock → index store → OnApply при успехе вне lock. Failed command тоже повышает interpreted index и возвращает deterministic error: это command outcome, не автоматически потеря SQL effect. App OnApply использует bounded nonblocking channel и может drop bursts; subscribers resync. Snapshot сериализует copied catalog в sink, Cancel при Write error, Close при успехе. Restore decode и replace под lock с cache invalidation. FSM.index в catalog serialization не включён, local wait cursor не snapshot certificate; boundary хранит Raft отдельно.

Data reconciliation реальна и независима. replicationLoop повторяет base snapshots через30 секунд, через5 при error или notification. Replicate пропускает own/unready/unwanted/incompatible bases. replicateBase перечисляет actual held snapshots, выбирает common base, получает full/incremental stream, снова перечисляет actual snapshots, применяет engine properties и затем AddReplica catalog. Без common snapshot разрушает old copy и получает full. Crash после receive до AddReplica исправим enumerating actual state на следующем проходе; failed receive возвращается до publication. Это сильнее отождествления catalog commit и copy completion, но не proof power-loss atomic data/index/config install. Native PG recovery/consistent base creation требуют отдельного контракта.

Membership reconciliation меняет максимум одного control member за проход, учитывает healthy/stable nonvoters, не сокращает voters из-за краткой недоступности и делегирует AddVoter/Demote/Remove library. Это catalog servers, не synchronous PG replicas. Health stability не устанавливает data image; library отвечает за catalog log catch-up. PG sessions/arbitrary SQL dedup/WAL publication/rewind/prepared outcomes вне назначения API. Operation records/idempotent reconciliation — management mechanisms, не transparent exactly-once SQL.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Vote / log / membership | HashiCorp1.8.0/Bolt2.4.2 raft.db; optional in-memory stores | Bolt writable transaction Commit; default NoSync false; library пишет vote до grant | Library восстанавливает log/config; файлы отдельно от managed PG images |
| Catalog / applied index / notification | FSM State под RWMutex, atomic index, bounded OnApply channel | Catalog apply, затем index даже при deterministic error; success notify вне lock | Snapshot сериализует State; Restore заменяет; atomic index не включён; dropped notification требует resync |
| Snapshot data / boundary | FSM JSON в HashiCorp file snapshot sink | Persist Cancel при write failure, Close при успехе | Index/term/config принадлежат library; catalog restore не PGDATA install |
| Base image / replica placement | Local physical snapshot storage и replicated AddReplica catalog | Full/incremental receive, actual held enumeration, properties, затем AddReplica | Следующий pass согласует received-but-unpublished copy; failed receive не публикуется; atomic Raft+data install нет |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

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
| Q9 | File snapshot связывает catalog с library metadata; PG image/WAL отдельно. |
| Q10 | Prefix identity — protocol entry, не (term,endLSN). |
| Q11 | Branch/base copying — management workflow, не HA former-primary rewind. |
| Q12 | Native speculative WAL admission bound не предоставлен. |
| Q13 | Rewind/rebuild не измерены. |
| Q14 | Command apply не решает native speculative-page persistence. |
| Q15 | Full/incremental base receive сверяется с actual held state до AddReplica; Raft catalog snapshot отдельно. |
| Q16 | Catalog apply/result находятся в FSM; native SQL/MVCC — managed engine state вне его transaction. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [go.mod:13–17](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/go.mod#L13-L17)
- [internal/infrastructure/raftstore/store.go:95–145](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L95-L145)
- [internal/infrastructure/raftstore/store.go:299–385](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L299-L385)
- [internal/infrastructure/raftstore/fsm.go:620–700](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L620-L700)
- [internal/infrastructure/raftstore/fsm.go:1376–1387](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1376-L1387)
- [internal/infrastructure/raftstore/fsm.go:1419–1435](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1419-L1435)
- [internal/app/cluster.go:207–216](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/app/cluster.go#L207-L216)
- [internal/app/cluster_loops.go:182–197](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/app/cluster_loops.go#L182-L197)
- [internal/usecase/dbbranch/replicate.go:53–167](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/usecase/dbbranch/replicate.go#L53-L167)
- [internal/usecase/membership/membership.go:69–185](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/usecase/membership/membership.go#L69-L185)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Покрытие механизмов

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| stable vote/log | HashiCorp1.8 + Bolt2.4.2 default sync transactions | established local callback path |
| catalog apply | error outcome/index, OnApply outside lock | established |
| snapshot | catalog JSON + library index/config; not PGDATA | established catalog scope |
| base replication | enumerate/receive/re-enumerate then AddReplica | established normal/retry source path |
| SQL visibility/retries | managed PG independent of catalog commitment | outside catalog scope |


## Контракт точных dependencies

HashiCorp Raft1.8.0 `0f543c056e7e577a54b819a62116335c9661a13a`: [persistVote/setCurrentTerm](https://github.com/hashicorp/raft/blob/0f543c056e7e577a54b819a62116335c9661a13a/raft.go#L2153-L2169). Bolt2.4.2 `7915f80fb457a747c5dd50821d7de3dffa0fd9c3`: [default NoSync](https://github.com/hashicorp/raft-boltdb/blob/7915f80fb457a747c5dd50821d7de3dffa0fd9c3/bolt_store.go#L53-L90), [StoreLogs transaction](https://github.com/hashicorp/raft-boltdb/blob/7915f80fb457a747c5dd50821d7de3dffa0fd9c3/bolt_store.go#L191-L230), [Set/Commit](https://github.com/hashicorp/raft-boltdb/blob/7915f80fb457a747c5dd50821d7de3dffa0fd9c3/bolt_store.go#L260-L272).


## Выполненные проверки

На exact pinned source с загруженным Go1.27.3 выполнены два author tests catalog persistence/reopen и failed command response; три author tests full receive, mismatched local copy rebuild и failure continuation. Оба package commands прошли. [Команды](experiments/commands.txt), [Raft результат](experiments/db-branch-test.txt), [replication результат](experiments/db-branch-replicate-test.txt). Raft test использует temporary Bolt state и in-memory transport, replication tests — doubles. Это не PG/ZFS integration, process-kill или power-loss test. Source checkout остался чистым.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| catalog Apply → dropped notification | catalog durable; bounded queue может drop | subscribers resync; notification не durable action completion |
| stream receive → AddReplica crash | local snapshot есть, catalog может отставать | следующая enumeration публикует held snapshot |
| failed stream → retry | AddReplica после failed receive нет | retry использует actual/common base или rebuild |
