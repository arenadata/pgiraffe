# justusepostgres/pg_broker: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `ea01126292720fd5376f5f1e67f2547c74613f37`. Граница: source trace; не сертификация продукта.

Optional Rust crate broker-cluster реализует OpenRaft0.9.25 storage callbacks через extension SQL. Gateway manifest не подключает crate; полный Raft::new transport/FSM runtime не установлен. Application/snapshot modules явно отмечают незавершённые traits/runtime. Это локальный storage/application adapter.

VoteStorage::claim сохраняет writer epoch без сброса vote. Каждая operation начинает PG transaction, задаёт synchronous_commit=on, проверяет writable/fsync/full_page_writes, задаёт statement/lock timeout, отключает statement timeout перед COMMIT и ждёт подтверждения. Cancellation/unknown COMMIT удаляет pool connection через Unconfirmed; в pool возвращается только подтверждённая. Epoch fencing относится к локальным handles, не к remote leader/другой PG database. save_vote проверяет OpenRaft partial order и SQL revision CAS; journal использует того же owner. Append сохраняет batch одной транзакцией и вызывает LogFlushed после confirmation; ошибки передаются вызывающему.

broker_raft_partition_apply блокирует owner, требует consecutive index, local committed boundary и точный LogId, читает фактический journal payload. Blank, membership и ограниченный broker append различаются. Append проверяет expected offset/topic identity и использует replicated appended_at_ms вместо follower clock. Effect/membership/result/applied marker сохраняются одной PG transaction. Повтор latest ID возвращает result после owner validation: это ограниченный replay, не arbitrary request-ID dedup. Local committed boundary поставляет отсутствующий runtime; trusted SQL commit marker не доказывает quorum.

Migration0.1.15 оборачивает прежний apply private transaction authorization и guards против обходных изменений bound partition. Нужно читать всю migration chain, не считать0.1.12 текущим полным интерфейсом. Control default — SQL0.2.0. Superuser доверенный. Purge guard запрещает удалять unapplied entries. Snapshot capture готовит local data и synced files, но RaftSnapshotBuilder/install для remote replacement/learner admission нет.

Crash до COMMIT откатывает record и cursor. Crash после COMMIT до reply оставляет unknown outcome; новый owner и retry точного latest LogId могут вернуть saved result. Новый arbitrary SQL request не эквивалентен автоматически. Native replication/promotion/rewind, ReadIndex-to-MVCC и session migration не следуют из таблиц. Author tests rollback/replay/reopen, stale owner и failure cursor прочитаны, но не запущены здесь.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Vote / writer epoch / revision | broker.raft_votes; cache handle VoteStorage | PG row lock/CAS; confirmed synchronous_commit transaction; old epoch fenced | Owner claim сохраняет vote; ambiguous COMMIT удаляет connection, не durable state |
| Entries / committed / purged boundary | Raft journal tables broker; JournalStorage | Одна confirmed PG transaction на operation; LogFlushed после неё | SQL guards запрещают regression committed boundary/purge за applied; network quorum producer отсутствует |
| Broker records / applied LogId / membership / result | Bound partition tables и broker.raft_partition_state | Exact next stored committed entry: effect/result/marker одной transaction | Abort откатывает всё; latest exact-ID retry возвращает result; не полный historical dedup |
| Local snapshot capture / file | Snapshot SQL staging и snapshot_file | Local capture и synced file publication | Нет RaftSnapshotBuilder/install/remote admission runtime; файлы не устанавливают нового member |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| stable vote/log callback | confirmed PG transaction; errors propagate; LogFlushed afterward | установлено в adapter |
| effect/progress | SQL owner lock + stored committed LogId + atomic row/result/marker | установлено для ограниченного apply |
| runtime quorum | no linked complete transport/FSM runtime | отсутствует |
| snapshot install | local capture/file only; missing Raft trait/install | remote install отсутствует |
| client retry | latest applied LogId result; no arbitrary SQL identity | частично |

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
| Q16 | Ограниченный broker effect/membership/applied LogId/result сохраняются одной PG transaction; network/FSM runtime нет. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [crates/cluster/src/votes.rs:15–45](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L15-L45)
- [crates/cluster/src/votes.rs:160–190](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L160-L190)
- [crates/cluster/src/storage.rs:63–140](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/storage.rs#L63-L140)
- [crates/cluster/src/application.rs:193–205](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs#L193-L205)
- [crates/extension/sql/pg_broker--0.1.11--0.1.12.sql:40–100](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.11--0.1.12.sql#L40-L100)
- [crates/extension/sql/pg_broker--0.1.14--0.1.15.sql:82–95](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.14--0.1.15.sql#L82-L95)
- [crates/cluster/src/snapshot.rs:1–50](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot.rs#L1-L50)
- [crates/cluster/src/snapshot_file.rs:83–101](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot_file.rs#L83-L101)
- [tests/test_raft_apply.py:35–95](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/tests/test_raft_apply.py#L35-L95)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| apply SQL → transaction abort | record/result/applied ещё uncommitted | PG откатывает всё одной transaction |
| durable COMMIT → lost reply | record/result/applied сохранены; caller неизвестен | connection удаляется; latest exact LogId retry возвращает result |
| new owner claim → old handle write | epoch изменён, vote сохранён | owner check fence старую handle transaction |

## Обе стороны local transaction contract

Transaction boundary реализует `votes::operation`: `transaction()`→durability/settings checks→query→statement_timeout=0→timed `tx.commit()`; только confirmed completion извлекает object из `Unconfirmed`. SQL0.1.15 копирует старый body в private `raft_partition_apply_inner`, ставит current-xid authorization row, вызывает inner и удаляет context. Inner0.1.12 читает stored payload и меняет effect/result/applied в той же caller transaction. Это подтверждает constrained local atomicity, не quorum certificate отсутствующего runtime. [transaction/guard](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L15-L45), [authorization/triggers](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.14--0.1.15.sql#L1-L53), [wrapper/private body](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.14--0.1.15.sql#L74-L115), [effect/result/applied body](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.11--0.1.12.sql#L40-L101).
