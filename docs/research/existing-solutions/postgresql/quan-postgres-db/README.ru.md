# jianshangquan/quan-postgres-db

**Глубокая перепроверка, 2026-12-18:** Rust остаётся archive-fed volatile Raft прототипом с пробелами apply-progress и matching-prefix. Отдельный Go Wal.Append durability/reopen path прослежен, его реальный module reopen test прошёл; это не устанавливает Go consensus protocol или synchronous SQL durability.

[Подробный архитектурный разбор](architecture-analysis.ru.md): цепочки, состояние, crash windows и ответы Q1–Q20.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-18; [`f407e6d251485ec7462f9e3d471e1ff4a4301ac4`](https://github.com/jianshangquan/quan-postgres-db/tree/f407e6d251485ec7462f9e3d471e1ff4a4301ac4). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/jianshangquan--quan-postgres-db`. Исходники проекта не изменялись.

## Вывод и уточнение исходного индекса

Rust-линия — прототип storage с подачей через архиватор. Поставляемый Dockerfile использует обычный `postgres:16-bookworm`, не демонстрирует патч buffer manager. `archive_command` отправляет завершённые WAL segments по HTTP. Проверенная compute-конфигурация не связывает SQL success с Raft через synchronous commit или WAL-flush hook. Формулировка индекса «патченный PG16 compute» для выбранной линии была слишком широкой. [database-rust/compute/Dockerfile](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/Dockerfile#L1-L14) [database-rust/compute/postgresql.conf](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/postgresql.conf#L1-L11) [database-rust/compute/scripts/archive_wal.sh](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/scripts/archive_wal.sh#L1-L26)

```text
native PG local COMMIT -> WAL archiver -> HTTP/gRPC AppendWal
 -> Raft в памяти -> WAL в object store -> асинхронный fan-out pageserver
```

Archive script выводит demo-позиции только из последнего слова имени сегмента, делая start равным end. Это не проверенное отображение нативного byte LSN через границы segments/log. [database-rust/compute/scripts/archive_wal.sh](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/scripts/archive_wal.sh#L1-L26)

## Журнал и протокол

`Command` содержит создание timeline или AppendWal bytes. Term, vote, entries и commit/applied cursors лежат в `RwLock<State>` и обнуляются при создании. В object store находится applied output, не восстанавливаемый Raft log/vote. Stable state из Figure 2 отсутствует: restart может забыть голос и записи. Это установлено кодом, не только README. [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L67-L111)

Vote freshness сравнивает last term, затем index. Replication обрабатывает higher term, peer progress и current-term commit rule. Но после ожидания RPC завершение выборов вызывает `become_leader` без финальной проверки role/term исходной кампании. Проверить приход валидного AppendEntries, пока задержаны vote replies. Это кандидат на race по коду, не воспроизведённый split-brain. [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L266-L329) [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L343-L414) [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L485-L569)

**Уточнение matching-prefix:** handler follower возвращает весь local tail как `match_index` и ограничивает commit по local tail, а не последней matched entry. Но обычный `replicate_to` посылает весь suffix: heartbeat с prev=2/commit=5 без entries не является установленным endogenous сценарием. Конкретный source-derived путь: новый более короткий leader с tip=2 получает от follower с uncommitted tail=5 завышенный match=5, ставит next_index=6, затем следующий sender slice `[6..]` может panic при log len=3/4. Это не runtime reproduction. [Полная трасса и пределы](architecture-analysis.ru.md).

В полном Raft-модуле на 619 строк не найдены snapshot install, compaction, durable membership transition, election no-op и request-bound linearizable reads. Peer config статический. Это границы выбранной линии, не свойства другой ветки.

## Apply, PostgreSQL и клиент

`apply_loop` увеличивает `last_applied` перед ожиданием object-store apply. Ошибка логируется без отката cursor. `propose` считает `last_applied >= target` успехом и может увидеть progress до завершения эффекта. Различающий тест: задержать/сломать `put_wal` после увеличения cursor и проверить RPC reply. Из такого reply нельзя заключить S3 persistence. [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L177-L259) [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L416-L480)

Fan-out pageserver запускается отдельной task; ошибка — warning, а не durable retry. Decoder понимает собственный формат `FPI1`, не нативный PostgreSQL WAL. Неизвестные bytes собираются отдельно, при этом reported application может продвинуться до `end_lsn`. Архивирование сырых PG segments не доказывает полноценного redo. [database-rust/src/rpc/safekeeper.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/rpc/safekeeper.rs#L27-L69) [database-rust/src/wal.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/wal.rs#L1-L52) [database-rust/src/apply.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/apply.rs#L26-L78)

HTTP-клиент следует leader hints и перебирает seeds. Это routing storage-запроса, не перенос PG-сессии. Durable client-serial/result deduplication не установлен. Проверенные пути не реализуют restart/bootstrap из выбранной consensus history и repair старого compute.

## Основания и применимость

Проверены Rust consensus/archive/apply и отдельный Go file persistence. Rust build и Rust runtime fault tests не запускались. Go `TestAppendReopenServesFrame` прошёл с Go 1.25.3 и внешними caches; это module test, не PostgreSQL integration, power loss или consensus validation.

Для Q1–Q10 это пример payload replication вне PG, но не готового persistent Raft. Для Q15 нет trusted install/recovery; для Q16/Q17 отсутствует SQL commit/visibility barrier. Полезные границы: archive ACK не равен SQL ACK; applied cursor должен следовать успешному эффекту; follower match относится к доказанному префиксу; синтетические FPI/LSN не заменяют native WAL recovery.

## Доступность и лицензия

- `jianshangquan/quan-postgres-db`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.

Дополнение глубокого прохода: Go Wal.Append использует temp/file sync/rename/directory sync до ACK; `TestAppendReopenServesFrame` выполнен и прошёл. Это отдельный storage path, не доказательство Raft или SQL quorum. [Трасса и пределы](architecture-analysis.ru.md).
