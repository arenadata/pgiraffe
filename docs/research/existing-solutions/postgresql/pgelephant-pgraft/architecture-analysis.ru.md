# pgElephant/pgraft: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `bc816afee21018a6836356fcc8d2cbf44753be54`. Граница: source trace; не сертификация продукта.

C worker владеет Go library и разбирает shared command queue. Единственный Ready consumer сохраняет snapshot/entries/HardState, посылает peer messages, ставит committed entries в C apply queue и вызывает Advance. Worker затем применяет очередь к shared-memory KV. Database connection у него нет; non-JSON SQL явно отклоняется до SPI. Это связанный KV path, не произвольная SQL-репликация.

Storage — JSON wrapper над etcd MemoryStorage; replacement синхронизирует файл и каталог. Restart восстанавливает snapshot, entries, HardState; commit за пределами доступной истории ограничивается. Load/decode failure лишь логируется, construction продолжает с пустым state: прежние vote/log promises могут исчезнуть при той же identity без отдельного fencing. Corruption/restart admission существенны наряду с обычным fsync.

При persistence error processReady возвращается до send/apply/Advance, но не сохраняет Ready для явного retry. В etcd v3.6.0 node loop после выдачи Ready устанавливает readyc=nil до Advance; возврат вызывающего кода не вызывает redelivery. Комментарий о повторной выдаче не соответствует контракту: путь может остановить progress. Отказ ACK при failed persistence сам по себе направлен на сохранение safety.

applyEntry ставит работу асинхронно, при enqueue error логирует ошибку, но повышает Go appliedIndex. C apply может вернуть failure/бросить ошибку; worker ловит и пропускает entry. SQL failure не является транзакцией бизнес-результата. Go progress означает доставку, не durable FSM completion. C KV applied record/dump независим; атомарности Go/C effect-progress нет.

Automatic snapshot вызывает CreateSnapshot(applied,&confState,nil), затем compact с небольшим хвостом. Получатель повышает appliedIndex без восстановления C KV. Отдельный KV dump использует direct fwrite/fclose. Schedule: операция ещё в очереди → Go cursor уже повышен → empty-payload snapshot/compaction → fresh recipient устанавливает metadata → index N есть, ключа нет. Это source-derived разрыв State Machine Safety/bootstrap, не выполненный PG cluster test.

ConfChange/V2 передаётся library API; это не настраивает physical PG replication и не устанавливает данные. Proposal return означает submission, не commitment/C apply. Для local KV reads quorum/applied wait не установлен; native PG reads с журналом не связаны. Direct SQL sessions и неизвестные arbitrary COMMIT outcomes не покрываются.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| HardState / entries / purged snapshot boundary | Go PersistentStorage над etcd MemoryStorage; node_N_state.json | JSON replacement с file/directory sync; Ready error останавливает send/Advance | Load snapshot→entries→HardState; load/decode error продолжает с пустым state, vote может исчезнуть |
| Go committedIndex / appliedIndex | Go atomics в Ready/applyEntry | appliedIndex повышается после enqueue даже при error; это не C effect completion | Snapshot install повышает index без C restore; failed Ready автоматически не повторяется |
| KV contents / C applied marker | C shared-memory KV и отдельные dump/applied helpers | Worker меняет KV после dequeue; failed apply может пропускаться; dump через fwrite/fclose | Независимы от Go durable image; nil-data snapshot не восстанавливает KV |
| Snapshot / ConfState | Go CreateSnapshot и membership библиотеки | Snapshot содержит Go applied index/configuration и nil FSM data; compact оставляет tail | Control boundary может сохраниться без KV prefix; установки PGDATA нет |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| Figure2 persist before send | Ready checks persistence errors before send/Advance | установлено в обычном пути |
| persistence retry | Ready consumed; no explicit retry before Advance | retry отсутствует; library harness |
| apply completion | Go appliedIndex advances before C effect and on enqueue failure | частично / разрыв cursor |
| §7 FSM snapshot | nil data snapshot + metadata-only install | полное состояние отсутствует |
| §6 membership | ConfChange API invoked; no PG data install | частично |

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
| Q16 | Go progress предшествует C KV effect; SQL явно отклоняется worker. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [src/pgraft.c:199–209](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L199-L209)
- [src/pgraft.c:620–657](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L620-L657)
- [src/pgraft_apply.c:70–107](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_apply.c#L70-L107)
- [src/pgraft_go.go:272–369](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L272-L369)
- [src/pgraft_go.go:395–425](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L395-L425)
- [src/pgraft_go.go:1975–2055](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055)
- [src/pgraft_go.go:2131–2182](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2131-L2182)
- [src/pgraft_go.go:2791–2839](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2791-L2839)
- [src/pgraft_kv.c:460–508](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_kv.c#L460-L508)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Выполненный library contract experiment

В изоляции выполнен [harness](experiments/ready-contract.go) с настоящим etcd Raft3.6.0 и Go1.26.2. После получения Ready намеренно пропущен Advance: ticks и ожидание не дали redelivery. Control после Advance получил следующий Ready. [Вывод](experiments/ready-contract-result.txt). Это проверка library lifecycle, не PG extension или injected disk-failure cluster test.

[etcd node Ready/Advance loop](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/node.go#L354-L446).


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| Ready persist failure → return | Ready потреблён, Advance/send нет | automatic redelivery нет; explicit retry отсутствует |
| Go cursor advance → C apply | queue pending/failed; progress уже выше | worker error/drop не исправляется одним cursor |
| snapshot/compact → fresh install | metadata/index есть, C KV payload нет | recipient не восстанавливает удалённый FSM prefix |
