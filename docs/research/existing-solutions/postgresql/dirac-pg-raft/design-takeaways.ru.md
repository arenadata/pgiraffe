# Архитектурные выводы для PGiraffe

[English](design-takeaways.md) | Русский

Полезные идеи, ограничения и открытые вопросы для проектирования PGiraffe по итогам изучения [dirac/pg-raft](README.ru.md). Основание — исследованная ревизия `c7e4fd01ad32cf56181e77d43352d74adfb33aef`.

## Формат записей

| Категория | Что фиксируем |
| --- | --- |
| 💡 Полезная идея | Механизм, который стоит рассмотреть |
| ⚠️ Цена или риск | Сложности сопровождения, производительности или восстановления |
| 🚫 Нам не подходит | Решение, противоречащее конкретному требованию PGiraffe; обязательно указать причину |
| ❓ Требует проверки | Гипотеза, применимость или гарантия, для которой пока недостаточно подтверждений |

Каждая запись: **что сделано → чем полезно или проблемно для нас → применимость → основание**. Ссылки ведут на подробный разбор, код или результат эксперимента. Формат сохраняем одинаковым для всех изучаемых проектов.

## 💡 Гибридная репликация: доставка через Raft, приём и replay через PostgreSQL

**Механизм.** **Raft-демоны доставляют и согласуют WAL между узлами; PostgreSQL штатными механизмами принимает и воспроизводит его локально.** PG на Raft-follower настроен как физическая standby. Его walreceiver получает WAL от C++ replication server собственного локального `pg_raft_node`, который выдаёт разрешённый согласованный префикс. Walreceiver сохраняет WAL в `pg_wal`; отдельный процесс startup/recovery применяет его через redo.

```text
Между узлами:  pg_raft_node ── Raft / WAL payload ──► pg_raft_node
Внутри узла:   локальный C++ sender → PG walreceiver → pg_wal → startup/recovery (redo)
```

**Польза.** Гибрид переиспользует готовые механизмы приёма и физического воспроизведения PostgreSQL. Raft commit barrier ставится перед входным WAL-потоком standby: демон ограничивает выдачу, а PG redo работает штатно, без проверки кворума внутри него.

**Цена и применимость.** Схема сохраняет роли PG primary/standby и штатный механизм получения физического WAL. Наши [продуктовые принципы, §4](../../../../project-principles.ru.md) исключают построение кластера на штатной PG-репликации; допустимость переиспользования отдельных локальных механизмов ещё предстоит определить. Применимость этого приёма к PGiraffe требует отдельного архитектурного решения.

**Терминология.** Физическая standby сама по себе не означает синхронную репликацию. В Dirac Raft ACK не ждёт её PG redo; штатный SyncRep на primary — отдельный механизм, используемый в FUSE + `sync_rep`.

**Основание:** [схема узлов и локального подключения](project-overview.ru.md#local-standby-source), [четыре участка репликации](commit-barrier-analysis.ru.md#replication-mechanism).

## 💡 Управлять существующими точками продвижения PostgreSQL

**Механизм.** **Внешний Raft-слой управляет уже существующими точками продвижения PostgreSQL.** На primary в режиме `commit_wait=fsync` Dirac перехватывает WAL flush через FUSE или WAL hooks и разрешает его успешное завершение только после Raft commit соответствующего префикса. SQL исполняется и изменяет страницы в памяти ещё до согласования.

**Польза.** Штатное правило WAL-before-data связывает запись обычной изменённой постоянной страницы с предварительным `XLogFlush(pageLSN)`. Обычный синхронный SQL `COMMIT` также ждёт flush своей commit-записи. Удерживая WAL flush до согласования, Raft-слой удерживает зависящие от него действия PG. Для PGiraffe полезен сам приём: **встроить границу консенсуса в существующие зависимости ядра**, выбрав точку, где дальнейшее продвижение разрешает Raft.

**Цена и применимость.** Ожидание кворума в WAL flush задерживает зависящие от него операции; стоимость нужно измерять. Сохранность подтверждённого префикса на устойчивом носителе требует `leader_sync=true` и `follower_sync=true`. В режиме `sync_rep` локальный flush может завершиться до Raft commit, поэтому описанная связь с записью страниц там не обеспечивает ожидание кворума. Вывод о защите записи страниц подтверждён для штатного `FlushBuffer`; полный аудит остальных путей изменения PGDATA не выполнен.

**Основание:** [концептуальная модель и условия барьера](commit-barrier-analysis.ru.md#question-1), [ожидание в `async_fsync`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204), [WAL-before-data в `FlushBuffer`](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4341-L4397).

## ❓ Согласование WAL и восстановление PGDATA — самостоятельные задачи

**Механизм.** При потере лидерства Dirac запрещает дальнейшие подтверждения через tracker и принудительно останавливает PG. Обычный возврат бывшего primary сохраняет прежний PGDATA: `restart_as_standby()` перестраивает `pg_wal` из согласованного `raft/wal`, записывает standby-конфигурацию и запускает PostgreSQL. **`rebuild_pg_wal()` исправляет только журнал: он не отменяет физические последствия отброшенного хвоста в таблицах, индексах и статусах транзакций.** [Потеря лидерства][repair-fence], [возврат][repair-rejoin], [rebuild][repair-wal].

**Различие режимов.** При действующем перехвате WAL flush:

| Режим | Связь между согласованием и записью данных |
| --- | --- |
| `fsync` | WAL flush ждёт Raft commit. Штатный `FlushBuffer → XLogFlush(pageLSN)` удерживает запись обычной постоянной страницы, пока покрывающий её WAL не согласован. Это предотвращение расхождения, а не исправление страниц; остальные пути изменения PGDATA полностью не проаудированы. |
| `sync_rep` | WAL flush может завершиться после локального append в ledger, до Raft commit. Ожидание переносится в путь SQL `COMMIT`; обычные страницы уже могут записываться в PGDATA до кворума. |

В штатном пути синхронного commit PostgreSQL выполняет `XLogFlush → TransactionIdCommitTree → SyncRepWaitForLSN`: к моменту ожидания статус XID уже отмечен committed в памяти `pg_xact`, хотя транзакция остаётся в ProcArray и удерживает блокировки. Ограничение видимости не запрещает запись изменённых страниц в файлы. Авторское обоснование отказа от `pg_rewind` опирается на ожидание кворума в flush; **для `sync_rep` эта предпосылка не выполняется**. [Tracker][repair-tracker], [порядок commit][repair-commit], [обоснование авторов][repair-rationale].

**Где действительно заменяется PGDATA.** `PgInstance::restore()` удаляет содержимое каталога данных и копирует backup. Восстановление вызывается отдельно: например, при InstallSnapshot/`needs_backup`, отсутствии исходной базы или необходимого redo WAL, а также при неудачном старте после demotion. Обычное исправление конфликтующего хвоста через AppendEntries само по себе не запускает этот restore. [Замена данных][repair-restore], [условия запуска][repair-start], [условия возврата][repair-rejoin], [fallback][repair-fallback], [AppendEntries и InstallSnapshot][repair-peer].

**Почему одного redo недостаточно для доказательства.** Штатный redo не является универсальным undo отброшенной истории. Обычное применение записи может пропустить страницу с `pageLSN >= record.EndRecPtr`; full-page image способен восстановить конкретную страницу, но не гарантирует исправление всего расходящегося PGDATA. Успешный `wait_ready()` проверяет готовность собственного PG принимать подключения, а не соответствие данных согласованной истории. [Redo][repair-redo], [проверка готовности][repair-ready].

**Вывод для PGiraffe.** Для каждого существенного пути изменения физического состояния необходимо доказать либо предотвращение записи эффектов несогласованного хвоста, либо их устранение при возврате к выбранной истории. Если такие эффекты уже записаны, перестройка WAL сама по себе недостаточна. Опасен именно хвост, который Raft вправе отбросить: изменения незавершённой SQL-транзакции, чей WAL уже согласован Raft, сами по себе не требуют такого исправления.

**Статус проверки.** Ранее выполненный [probe с задержанным commit hook](experiments/commit-barrier/native-results.json) подтвердил запись heap-файла через checkpoint во время ожидания. Управляемый endpoint заменял Raft; это проверка механизма PG, не воспроизведение повреждения полного кластера. Универсальный repair уже записанных эффектов отброшенного хвоста в исследованном пути не обнаружен; корректность такого возврата в `sync_rep` остаётся неподтверждённой. Полный сценарий Figure 8 и аудит всех путей записи PGDATA не выполнены. [Подробный разбор](commit-barrier-analysis.ru.md), [план экспериментов](experiments.ru.md).

[repair-fence]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[repair-rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[repair-wal]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L98-L193
[repair-tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[repair-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1502-L1567
[repair-rationale]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/node.md#L247-L256
[repair-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[repair-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L295
[repair-fallback]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[repair-peer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L984
[repair-redo]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogutils.c#L395-L450
[repair-ready]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L304-L338
