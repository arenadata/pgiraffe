# ssudarshaniitb/protectdb: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `ab4f19d541955bc98aa0a7e36d20948d4ea32bc7`. Граница: source trace; не сертификация продукта.

Координатор — отдельный C++ executable с vendored NuRaft и libpq. `pg_state_machine::commit` разбирает принятые SQL batches, назначает deterministic sequence, в safe mode регистрирует manifests entry/items и ставит задания в `pg_executor`. Его libpq connections вызывают изменённые BCDB submission functions; PostgreSQL workers исполняют SQL и создают собственный native WAL. Payload консенсуса — команды SQL. Приём в очередь не означает завершение SQL: result wait и устойчивый непрерывный applied prefix отдельны.

**Уточнение прежнего досье:** в закреплённом публичном дереве отсутствуют `safedb/src/include/bcdb/raft_apply_ledger.h` и `safedb/src/backend/bcdb/raft_apply_ledger.c`. Worker и xact включают этот header, Makefile требует `raft_apply_ledger.o`. Поиск tracked tree и определений находит вызовы `bcdb_raft_ledger_claim`/`bcdb_raft_ledger_finalize_ok`, но не реализации; gitmodules и генератор не обнаружены. Engine в данном составе не собирается, фактический SQL/durability контракт ledger недоступен. Это граница доступности исходников/сборки, не воспроизведённый повтор бизнес-эффекта.

Доступный worker показывает намеренный порядок: начало top-level transaction → ledger claim → возврат сохранённого результата при replay либо business SQL в subtransaction → классификация outcome → finalize успеха/детерминированной ошибки → terminal assertion → `finish_xact_command` → optional postcommit witness → публикация результата. В xact.c `RecordTransactionCommit` расположен между failpoints. Порядок вызовов показывает намерение атомарности; без реализации claim/finalize он не доказывает общую SQL-транзакцию, корректность identity/locks или устойчивость terminal state. Неожиданные/nonterminal failures имеют отдельную ветку и не должны автоматически становиться terminal applied item.

Raft и SQL сохраняются независимо. Raft storage по умолчанию durable, apply-ledger mode — off; safe выбирается явно и меняет append/result handling. Hard state/config используют replacement и sync; segmented log имеет durable index и async notification. В vendored NuRaft AppendEntries batch callback предшествует ожиданию `last_durable_index` в parallel-append режиме; async storage повышает его после fdatasync и сообщает success/failure библиотеке. Это граница ACK журнала, не SQL effect. Vote handler сохраняет state до выдачи голоса. Полная проверка concurrency/reconfiguration библиотеки не выполнена.

После restart `last_commit_index` возвращает устойчивый непрерывный SQL applied prefix, разрешая redelivery. Safe startup проверяет и задаёт prefix перед запуском Raft. Регистрация entry manifest — отдельная PG transaction до execution: crash после неё должен оставлять pending work, а не completed SQL. После business COMMIT до result publication повтор должен вернуть сохранённый outcome; вывод условен из-за отсутствующих claim/finalize. Kafka/result ring — дополнительная асинхронная граница, не атомарная с PG COMMIT.

Snapshot callbacks сохраняют только Raft metadata; автоматические snapshots отключены координатором. Установка состояния БД отсутствует в этих callbacks. Membership принадлежит NuRaft и persisted configuration; совпадение CLI identities не устанавливает БД нового участника. Direct PG reads, stale leader SQL, volatile functions, sequences, DDL, external effects и обход обычным SQL требуют отдельного execution/admission контракта. Physical promotion, WAL replay barrier и rewind этот command path не предоставляет.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| NuRaft hard state / configuration | Coordinator durable_state_mgr | Serialized file replacement, fdatasync/rename/directory sync; есть explicit in-memory mode | Reload независимо от PG; metadata snapshot не устанавливает БД |
| Raft SQL entries / durable log index | Coordinator segmented durable_log_store и flush thread | Append segments; async fdatasync до повышения last_durable_idx и NuRaft notification | Conflict/truncation storage отдельно от SQL apply; log truncation не выполняет undo БД |
| Entry manifests / item outcomes / applied prefix | SQL pg_executor, изменённые BCDB workers, prefix atomic в pg_state_machine | Manifest до enqueue; worker намерен claim/finalize до top-level PG COMMIT | Обязательная ledger implementation отсутствует; outcome recovery/atomicity недоступны; safe prefix задаёт restart redelivery |
| SQL rows / result delivery | Изменённые PGDATA/WAL; coordinator result ring и Kafka publication | Native transaction COMMIT отдельно от result publication | PG recovery не доставляет result; metadata-only Raft snapshot не восстанавливает rows |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| Figure2 stable state | NuRaft save_state + durable files; async durable-index wait | частично |
| ordered atomic SQL apply | worker claim/finalize before top-level COMMIT; implementation missing | недоступно |
| restart/redelivery | safe startup + last_commit_index contiguous durable prefix | частично |
| §7 snapshot | metadata-only callbacks; automatic disabled | установка БД отсутствует |
| §6/§8 | NuRaft configuration; result API distinct from SQL reads | частично |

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
| Q16 | Worker намерен связать effect/ledger одной transaction, но обязательная implementation отсутствует. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [protectdb_modules/src/pg_state_machine.cxx:351–395](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351-L395)
- [protectdb_modules/src/pg_state_machine.cxx:531–659](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L531-L659)
- [protectdb_modules/src/pg_state_machine.cxx:1035–1110](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L1035-L1110)
- [protectdb_modules/src/pg_executor.cxx:2641–2695](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_executor.cxx#L2641-L2695)
- [safedb/src/backend/bcdb/worker.c:2756–2815](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/bcdb/worker.c#L2756-L2815)
- [safedb/src/backend/bcdb/worker.c:3409–3488](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/bcdb/worker.c#L3409-L3488)
- [safedb/src/backend/access/transam/xact.c:2236–2268](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/access/transam/xact.c#L2236-L2268)
- [safedb/src/backend/bcdb/Makefile:15–29](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/bcdb/Makefile#L15-L29)
- [NuRaft/src/handle_append_entries.cxx:1026–1052](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/NuRaft/src/handle_append_entries.cxx#L1026-L1052)
- [NuRaft/src/handle_vote.cxx:367–385](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/NuRaft/src/handle_vote.cxx#L367-L385)
- [protectdb_modules/src/durable_log_store.cxx:1400–1437](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/durable_log_store.cxx#L1400-L1437)
- [protectdb_modules/src/protectdb_raft_db_coordinator.cxx:350–375](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L350-L375)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| manifest commit → worker execution | entry identity устойчива, бизнес-эффект не завершён | safe startup/redelivery должны повторить pending; ledger implementation недоступна |
| business COMMIT → result publication | PG может содержать terminal effect; client/result ring неизвестны | claim должен вернуть saved outcome; missing ledger implementation не проверена |
| async log write → fdatasync | local write есть, durable index прежний | library не должна считать durability до callback; error сообщает failure |
