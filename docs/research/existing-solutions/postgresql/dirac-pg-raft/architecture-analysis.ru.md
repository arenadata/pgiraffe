# dirac/pg-raft: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Первоначальный source review; перепроверка всех пяти вопросов и lifecycle-тесты добавлены 2026-12-21. Полный fault-аудит не завершён.

<a id="покрытие-пяти-analysis-questions"></a>

## Ответы на шесть вопросов анализа

При перепроверке жизненного цикла 2026-12-21 использовались первые пять вопросов. Сводка охватывает все [шесть вопросов](../analysis-questions.ru.md) по той же ревизии. Ниже у [ответов Q1–Q20](#ответы-q1q20) своя нумерация.

| Вопрос | Ответ и подтверждение | Остаток проверки |
| --- | --- | --- |
| 1. Raft log / PG WAL | Механизм раскрыт в [разборе барьера](commit-barrier-analysis.ru.md#question-1), включая настройки и ранее выполненные probes | Power loss, все PGDATA write paths и полный repair остаются открытыми |
| 2. Клиент при failover | [Маршрутизация, ожидание и разрыв соединений](#client-failover) прослежены во всех трёх реализациях прокси; libpq проверен на реальном кластере | Иные драйверы и сетевые отказы; потерянный ответ COMMIT требует отдельного сценария, механизма дедупликации нет |
| 3. Начальное состояние и синхронизация | Прослежен [путь от хранилища копий к PGDATA и WAL](#initial-state); прошли штатное резервное копирование, восстановление и возврат узла после стирания данных с помощью InstallSnapshot | Сбой посреди установки, копия из другой истории и сохранность после потери питания не проверены |
| 4. Смена состава | [Состав фиксирован](#membership); в проверенных путях конфигурации и протокола нет безопасного перехода без остановки | Это ограничение реализации, а не неотвеченный вопрос о существующем механизме |
| 5. Реализация репликации | [Гибридная схема](commit-barrier-analysis.ru.md#question-5) разобрана по четырём участкам и всем capture/wait режимам | Гарантии сохранности зависят от ограничений вопроса 1 |
| 6. Содержимое журнала | [Записи журнала](#6-формат-и-применение-записей-журнала) содержат индекс и срок Raft, команду WAL и, при необходимости, байты сегмента. Raft материализует WAL, а PostgreSQL затем отдельно выполняет redo | Отдельная запись или граница записанных байтов не определяет целую запись WAL, SQL-транзакцию или позицию воспроизведения |

Новые результаты: [шесть upstream cases и libpq-сценарий](experiments/lifecycle/README.ru.md). Ни таблица, ни успешные штатные сценарии не являются полным доказательством отказоустойчивости.

## Область и настройки

Собственный C++ Raft реплицирует операции и произвольные диапазоны WAL bytes. FUSE перехватывает файловые операции штатного PG; hooks требуют приложенного патча PostgreSQL и preload-библиотеки. `leader_sync` и `follower_sync` по умолчанию false: выводы об устойчивости требуют обоих true. `commit_wait=fsync` и `sync_rep` дают разные условия записи страниц. Это первоначальная трассировка исходников; последующие запуски кластера и их ограничения описаны в разборе commit barrier.

Исходники: [src/base/config.h:49–81](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81), [src/pg_raft_wal/pg_raft_wal.c:250–284](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L250-L284).

## Запись, commit и replay

Backend меняет shared pages и генерирует WAL. `async_publish` объединяет диапазоны под pending_mtx_ и копирует bytes в WriteOp; `async_fsync` забирает остаток под той же блокировкой, поэтому ранняя запись не попадёт после flush-барьера. В fsync-режиме callback Raft освобождает PG только при успехе; ошибка становится no-consensus и PANIC в hook. В sync_rep exec синхронно добавляет запись, но PG flush возвращается до consensus completion; committed progress позднее освобождает synthetic standby/custom wait. При пустом socket hooks не устанавливаются. Commit hook опционален, его патченный caller зависит от synchronous settings. Обычный синхронный commit сохраняет XID в ProcArray во время ожидания; это не защищает async settings, cancellation и restart.

Исходники: [src/node/node_wal_tracker.cc:107–204](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204), [src/pg_raft_wal/pg_raft_wal.c:176–215](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L215), [external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch:145–163](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163).

## Протокол и committed materialization

Freshness голоса сравнивает term/index лексикографически; TermFile сохраняет голос через checked temp-write/fsync/rename/directory-sync. Выборы добавляют пустую запись текущего term. Проверка predecessor и опциональный sync follower предшествуют success; commit leader требует текущего term и учитывает durable_idx. Упорядоченное применение пишет производный raft/wal до on_applied и продвижения локальных WAL sender. Получение payload consensus follower поэтому не равно replay в PG. Состав задан конфигурацией; работающий онлайн-переход §6 не установлен.

Исходники: [src/raft/ledger.cc:1842–1963](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963), [src/raft/raft_server.cc:593–754](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754), [src/raft/raft_server.cc:900–952](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L952), [src/raft/raft_server.cc:1208–1274](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274), [src/node/node.cc:470–485](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485).

### 6. Формат и применение записей журнала

**Проверено по коду.** PostgreSQL исполняет SQL и формирует физический WAL. На лидере `NodeWalTracker` объединяет ожидающие записи в пределах одного сегмента. Когда диапазон достигает порога из конфигурации, модуль отправляет `WriteOp`. В противном случае байты может передать следующий `FlushOp`. Даже если новых байтов нет, сброс создаёт запись барьера. В записи журнала хранятся индекс и срок, сериализованные метаданные `WalCommand` и байты диапазона `[offset, offset + size)` в `cmd.segment`, если `wal_bytes()` возвращает непустой диапазон. Запись начала срока содержит пустую команду без байтов WAL. `TimelineOp` хранит текст истории временной шкалы в метаданных команды. Raft согласует WAL базы и её историю. Отдельного потока SQL-команд или логических изменений строк нет. См. [запись через `NodeWalTracker`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L143), [формирование записи сброса и ожидание](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204), [заголовок и данные записи](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.h#L47-L66), [`WalCommand` и диапазоны байтов](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L74-L105), [поля временной шкалы](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L8-L18) и [запись начала срока](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L613-L627).

Диапазон может охватывать часть записи WAL PostgreSQL или несколько записей. [Цикл применения Raft](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1253) обрабатывает согласованный префикс по порядку. Он записывает байты в `raft/wal`, обновляет состояние Raft и сохраняет историю временной шкалы, после чего уведомляет узел о применении записи. [Обработчик уведомления](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485) в штатном режиме продвигает границу локальной выдачи WAL до применённой позиции `flushed_lsn`. Затем резервный PostgreSQL выполняет физический redo. [Сопоставление индекса с LSN и три представления журнала](commit-barrier-analysis.ru.md#2-позиции-что-именно-движется) показывают, почему индекс применения, конец материализованного WAL и позиция воспроизведения в PostgreSQL не заменяют друг друга.

[Цикл применения записывает WAL до публикации состояния](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1243-L1245):

```cpp
    write_wal(e, *batch.at(next - 1).wal);
    state_.apply(idx, e);
    publish_state();
```

<a id="membership"></a>

## Состав: статическая конфигурация, не онлайн-реконфигурация

**Участник определяется индексом в `config.servers`; число голосов и размер кворума задаются при создании RaftServer.** `Config` читает список из TOML при запуске, а основной процесс ждёт SIGTERM/SIGINT; обработчика перечитывания состава нет. `MatchIndexes` фиксирует `floor(N/2)+1`, peer manager создаёт массив соединений того же размера. [Конфигурация][life-config], [запуск][life-main], [размеры][life-members], [кворум][life-quorum], [peers][life-peers].

Проверены типы запросов Raft, client API и варианты `WalCommand`: нет операции изменения состава, записи конфигурации в журнале или перехода old/joint/new. Поэтому для этой ревизии не описываем редактирование TOML и последовательный restart как безопасный membership protocol. Остановка сервера не меняет знаменатель кворума; из трёх настроенных участников по-прежнему нужны два. [RPC types][life-rpc], [client API][life-client-api], [commands][life-commands].

- **Возврат существующего участника:** прежний ID и тот же состав, новая копия PGDATA/ledger при необходимости. Это покрывает сценарий стёртого узла, но не введение нового голосующего ID.
- **Допуск по данным:** `needs_backup` запрещает собственное выдвижение/принятие RequestElection, но не голосование и репликацию. Это не learner и не исключение из кворума; запрет снят после проверки стыковки backup с сохранённым WAL. У Raft также есть отдельные startup/vote guards. [Election guard][life-election], [RequestElection][life-request-election], [coverage check][life-restored], [тест][life-needs-test].
- **Уход лидера:** `stepdown()` пытается передать роль догнавшему участнику через RequestElection. Если передача не состоялась, обычный stepdown может быть отменён по таймауту. Это передача роли внутри прежнего состава, не удаление лидера из конфигурации. [Handover][life-handover], [таймаут][life-step-timeout].

## Restart, repair и установка snapshot

InstallSnapshot принимает chunks во временный install file, проверяет целый header, ставит needs_backup, сохраняет metadata с pending install, заменяет ledger и очищает ссылку. Crash между шагами явно передан Ledger::open. Callback installed останавливает PG и ставит physical restore в очередь. restore_latest_backup загружает scratch, восстанавливает PGDATA, переносит WAL backup, ставит GC floor по redo и затем вызывает restored_backup; EAGAIN сохраняет needs_backup для повтора. Это staged-протокол ledger+backup, не атомарный rename PGDATA. При needs_backup запрещено собственное выдвижение. Прерванное restore и устойчивость его файловых операций требуют runtime-проверки.

Исходники: [src/raft/raft_server.cc:780–869](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869), [src/node/node.cc:254–298](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L298), [src/node/node.cc:385–429](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429), [src/node/node.cc:516–566](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L516-L566).

<a id="initial-state"></a>

### Физическая копия и стык с журналом

1. **Источник:** первый backup создаёт временный PG в `pg_raft_initdb`; последующие берутся с рабочей standby через `pg_basebackup -X stream` и проверяются. `DirBackupStore::put` копирует backup во временный каталог, fsync-ит дерево, переименовывает и sync-ит корень store. Публикация backup и последующая установка PGDATA — разные операции. [Bootstrap][life-init], [producer][life-producer], [backup/verify][life-backup], [store publication][life-store-put].
2. **Доставка данных:** `Node::restore_latest_backup` читает доступный узлу `config.backup_store`, копирует backup в локальный scratch, очищает содержимое прежнего PGDATA и делает `rsync -a`. Межмашинную доступность этого файлового store нужно обеспечить извне. Это действующий путь Node, а не автоматическое скачивание PGDATA через AppendEntries. Комментарий `SnapshotRequest` описывает отдельный API; Node не подключает его `backup_provider`, поэтому наличие такого типа не доказывает использование сетевого backup в bootstrap. [Restore][life-restore], [copy][life-pg-copy], [store get][life-store-get], [provider][life-provider].
3. **Координаты:** recovery начинает с redo/checkpoint backup, используя поставляемый с ним WAL; затем PG запрашивает продолжение у локального sender. Retention удерживает журнал от сегмента, содержащего backup End-LSN, и дополнительно учитывает redo локального PG. `restored_backup` сравнивает начало первого сохранённого сегмента с сегментом End-LSN backup; если копия отстаёт, остаётся `needs_backup`, возвращается EAGAIN и позже пробуется более новый backup. Это проверка покрытия сегментов, не сертификат соответствия PGDATA конкретному Raft index или полной timeline history. [Retention][life-retention], [segment floor][life-keep], [coverage][life-restored], [retry][life-retry].
4. **Raft snapshot:** когда нужный predecessor уже удалён, лидер передаёт первый сохранённый ledger-файл с header state, затем продолжает AppendEntries. InstallSnapshot устанавливает `needs_backup` и вызывает остановку PG/отдельный restore; PGDATA в этом RPC не переносится. После сверки покрытия флаг снимается, но это не изменение голосующего состава. [Snapshot send][life-snapshot-send], [install][life-install], [restart][life-restart].

Штатные сценарии подтверждены выполнением: backup со standby восстановлен с 100000 строками; после удаления всего каталога настроенного участника наблюдались InstallSnapshot и restore, затем совпали replay progress и 1200 history rows. Это тест возврата прежнего ID с общим store. Прерывание копирования, power loss и backup из несовместимой истории не проверены. [Результаты](experiments/lifecycle/README.ru.md).

<a id="pg-role-transitions"></a>

## Смена ролей PostgreSQL: запуск переходов и конфигурация

**Роль Raft и роль PostgreSQL переключаются разными механизмами.** Внешний `pg_raft_node` получает событие Raft и управляет локальным PG: рабочую standby продвигает штатным promotion, а прежний primary останавливает и заново запускает как standby. Перезаписи одного GUC или SIGHUP для обратного перехода здесь нет. Уточнено 2026-12-21 по той же ревизии.

```text
Raft leadership → Node::promote → PG promotion → готовый PG primary
Потеря роли     → fencing + остановка PG → WAL/config → запуск PG standby
```

### Кто запускает процесс при failover

- **Новый лидер:** пропуск heartbeat до election timeout запускает PreVote/выборы. После большинства голосов реализация добавляет no-op текущего term; callback `became_leader` вызывается после принятия конца ledger, а не только после подсчёта голосов. `Node::Observer → on_became_leader` записывает term, ставит `role_changed_` и будит отдельный поток `Node::transitions`; тот вызывает `promote(term)`. [Таймер][role-timeout], [no-op][role-noop], [full leadership][role-full], [observer][role-observer], [поток][role-loop].
- **Прежний лидер:** обработанная потеря leadership, например при получении большего term, вызывает `stepped_down → Node::on_stepped_down`. Fencing и остановка PG выполняются сразу в callback; подготовку и перезапуск выполняет transition thread через `demote()`. Это локальная реакция на обнаруженное событие, не удалённая команда нового лидера старому PG. [Raft transition][role-follower], [term][role-term], [callback][role-events], [demote][role-demote].
- **Отказ самого PG:** poller обнаруживает завершившийся процесс. На лидере он ставит fencing и вызывает Raft `stepdown()`; на follower планирует перезапуск standby. `restart_after_crash=off` отключает самостоятельный crash restart PG, оставляя подготовку WAL демону. Полностью недоступная машина проходит возврат после своего запуска; новый лидер не переписывает её конфигурацию по сети. [Poller][role-poll], [настройка][role-config], [нечистый старт][role-unclean].

### Standby → primary: штатный promotion

1. **Подготовить данные:** `Node::promote` проверяет актуальность своего Raft term, продвигает локальные senders до `wal_end` применённого Raft-состояния и ждёт **reported standby flush** до этого LSN. Это не отдельная проверка полного PG redo. Затем устанавливает согласованные timeline history files. Если ранее потерянная роль оставила `needs_restart_`, сначала выполняется restart в standby. [Подготовка][role-promote].
2. **Запросить PG promotion:** tracker переключается в leader mode до генерации нового WAL. `PgInstance::promote` создаёт файл `promote` и посылает postmaster `SIGUSR1`; Node ждёт `pg_is_in_recovery() = false`. Для работающей standby это promotion без полного перезапуска PG. [Вызов][role-promote], [файл и сигнал][role-pg-promote].
3. **Завершить recovery средствами PG:** `FinishWalRecovery` останавливает walreceiver и выключает standby mode; PG выбирает новую timeline и удаляет `standby.signal`. Демон не обязан отдельно выключать walreceiver или удалять `primary_conninfo`: сохранённая строка подключения сама по себе не запускает receiver вне recovery. [Native recovery exit][role-native-finish], [timeline и signal file][role-native-signal].
4. **Разрешить обслуживание:** демон ждёт принятия новой timeline через Raft, пытается выполнить `CHECKPOINT`, создаёт `SyncAcker` только для FUSE + `sync_rep`, затем выставляет `serving=true`. Ошибка checkpoint только логируется; срыв ожидания flush, выхода из recovery или новой timeline вызывает запрос `stepdown()`, если узел ещё лидер этого term. Запрос не гарантирует завершённую передачу роли — см. [ограничения handover](#membership). Прокси выбирает готовый `serving`-узел. [Завершение promotion][role-promote-end], [маршрутизация](#client-failover).

### Primary → standby: остановка, подготовка и новый запуск

1. **Закрыть прежний write path:** `on_stepped_down` переводит tracker в fenced, отключает `SyncAcker`, принудительно останавливает PG, ставит `needs_restart_=true` и будит transition thread. Старый SQL-процесс не переводится в recovery «на месте». [Callback][role-events], [kill][role-pg-kill].
2. **Подготовить восстановление:** `demote → restart_as_standby` завершает остановку/reap, отключает FUSE либо сбрасывает hook mappings, затем перестраивает рабочий `pg_wal` из `raft/wal`. При отсутствии нужного redo WAL восстанавливает backup; при неуспешном обычном restart `demote()` также пробует restore. В этом rejoin-пути вызова `pg_rewind` нет. [Restart][role-rejoin], [fallback][role-demote], [backup](#initial-state).
3. **Вновь включить standby:** `write_standby_config` создаёт `standby.signal` и перезаписывает `pg_raft.conf`. `primary_conninfo` указывает на Unix socket **собственного локального `WalSenderServer`**, не на новый удалённый PG primary. После attach capture и включения follower tracker демон запускает PG и ждёт готовности; recovery использует локальный WAL, а штатный walreceiver получает продолжение от демона. Флаг `needs_restart_` снимается после успешного старта. [Config][role-config], [start][role-rejoin].

### Что именно меняется в конфигурации и процессах

| Элемент | После promotion в primary | При возврате в standby |
| --- | --- | --- |
| `standby.signal` | Удаляется самим PG при завершении recovery | Создаётся демоном перед запуском PG |
| `pg_raft.conf` / `primary_conninfo` | Promotion не требует удалять конфиг; адрес не делает работающий primary получателем WAL | Конфиг перезаписывается; источник — локальный C++ sender |
| `recovery_target_timeline` / `restart_after_crash` | Записанные `latest` / `off` не заменяют механизм promotion | Вновь записываются `latest` / `off` |
| Штатный PG walreceiver | Останавливается самим PG при выходе из recovery | Запускается штатным standby/recovery для streaming |
| `SyncAcker` и PG walsender для ожидания кворума | Подключение создаётся только в FUSE + `sync_rep`; `synchronous_standby_names='pg_raft'` задан заранее | Acker старого primary отключается; walreceiver — другой процесс/канал |

Общая смена ролей одинакова для всех [четырёх capture/wait режимов](commit-barrier-analysis.ru.md#four-modes). При старте Node также сначала настраивает PG как standby; победа Raft не заменяет последующий PG promotion. Источники таблицы: [начальный запуск][role-start], [конфигурация][role-config], [promotion][role-promote-end], [native exit][role-native-finish], [signal removal][role-native-signal].

**Граница вывода:** прослежена механика смены роли и конфигурации, не доказана полнота repair PGDATA. Замена WAL не отменяет уже изменённые heap/index/transaction-status pages. Управляемый handover и возврат стёртого участника проверены в [lifecycle-сценариях](experiments/lifecycle/README.ru.md); power loss и все расходящиеся состояния остаются отдельными проверками. Fencing старого PG начинается при обработке локального события; сама сетевая недоступность не доказывает мгновенной остановки старого primary.

## Сценарии отказа и обслуживание

Потеря leadership блокирует tracker и убивает PG; promotion ждёт flush локальной standby до выбранного WAL и фиксацию новой timeline; затем пытается выполнить checkpoint до трафика, но ошибка checkpoint только логируется. Rejoin перестраивает pg_wal; если redo старше сохранённого WAL, берёт backup. В этом пути вызов pg_rewind не установлен. Выведенный сценарий: sync_rep возвращает local flush; задержать quorum; вызвать checkpoint; потерять leadership; перестроить только WAL и перезапустить. Сохранение расходящихся heap/index/pg_xact надо проверить: замена WAL не отменяет страницы. Для fsync-барьера нужен отдельный buffer-pressure тест. Потеря SQL COMMIT reply оставляет неизвестный исход; proxy разрывает bridges основного порта при смене primary, без durable request/result dedup и SQL ReadIndex.

Исходники: [src/node/node.cc:496–514](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [src/node/node.cc:620–740](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740), [src/node/node.cc:805–849](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849), [src/proxy/proxy.cc:440–457](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L440-L457).

<a id="client-failover"></a>

## Клиент: endpoint, ожидания и границы сессии

**Proxy — TCP relay, не пулер и не переносчик SQL-сессии.** На основном порту он выбирает единственный HA-канал со статусом leader+serving (`0x3`); при нуле или нескольких таких узлах маршрута нет. `serving` выставляется после PG promotion, поэтому победы Raft на выборах недостаточно для выдачи клиентского трафика. [Tracker][life-tracker], [status][life-status], [promotion](project-overview.ru.md#от-raft-лидера-к-pg-primary-и-обратно).

| Сценарий | Действие реализации | Наблюдение / ответственность клиента |
| --- | --- | --- |
| Новое подключение без готового primary | TCP уже принят, startup/байты удерживаются до маршрута; `failover_window` по умолчанию 30 с, затем socket закрывается | Это окно ожидания нового подключения, не перенос старого и не SLA failover; таймаут драйвера может сработать раньше |
| Смена primary у существующего соединения основного порта | Закрывается пара client/upstream; к новому PG эту сессию не присоединяют | Переподключение и решение о повторе выполняет клиент |
| Ошибка DNS/connect к выбранному PG | Соединение закрывается; `connect_timeout` по умолчанию 5 с | Proxy не пересылает этот же запрос автоматически другому backend |
| Порт `proxy_pg_port+1+i` | Прямой маршрут к `servers[i]`, независимо от роли; primary-change callback такие пары не закрывает | Это не HA endpoint. Сам PG может закрыть соединение при остановке/promotion-переходах |
| Ошибка самого proxy | Собственного протокола миграции клиентских sockets/сессий нет | HA самого proxy и выбор альтернативного endpoint — отдельная задача развёртывания |

Asio использует `Bridge`; на Linux по умолчанию работает epoll, также есть io_uring. У всех трёх прослежены удержание нового клиента, deadline и закрытие старых primary-port пар; штатный `proxy_test` проверил эти ветви на настоящем Raft и echo backends. [Options/ports][life-options], [Asio routing][life-route], [Asio close][life-close], [epoll][life-epoll], [uring][life-uring], [test][life-proxy-test].

Proxy пересылает protocol bytes и не создаёт SQL ErrorResponse при своём закрытии socket. Следовательно, нельзя обещать один серверный SQLSTATE: ошибка зависит от места отказа, ответа PG и драйвера. В выполненном libpq18.7-сценарии старое соединение дало `PGRES_FATAL_ERROR`, `CONNECTION_BAD`, SQLSTATE отсутствовал; повторное подключение через тот же endpoint успешно. Подтверждённая строка сохранилась, незакоммиченная не появилась; session GUC, temp table и prepared statement в новой сессии отсутствовали. Это конкретный управляемый handover, не все драйверы/сети. [Probe и результаты](experiments/lifecycle/README.ru.md#наблюдение-libpq).

**Неизвестный COMMIT outcome — отдельный случай:** если запись принята, но ответ потерян, разрыв не доказывает rollback. В relay нет SQL/request-ID анализа, журнала результатов или автоматического безопасного повтора. Сессионный TCP-прокси не реализует дедупликацию из §8 Raft; описанный эксперимент с незакоммиченной транзакцией не подменяет этот сценарий.

## Restart install и детали physical copy

Ledger::prepare_install проверяет все полученные records, требует scan end ровно transfer size, sync-ит файл и каталог. Ledger::open завершает install, названный metadata: удаляет старые ledgers, rename install и sync directory; безымянный leftover install удаляет. Локальный TermFile не входит в удаляемые ledger names. PgInstance::restore сохраняет inode каталога PGDATA, очищает содержимое и вызывает rsync -a из downloaded backup. В проверенном copy path нет explicit fsync и atomic directory switch. needs_backup — serving/election fence при recovery, но не proof durable physical installation; различающий тест — power failure после снятия флага restored_backup до durable persistence скопированных данных.

Исходники: [src/raft/ledger.cc:514–548](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L514-L548), [src/raft/ledger.cc:1766–1840](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1766-L1840), [src/process/pg_instance.cc:434–460](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L460).

## Владение состоянием и восстановление

| Состояние и владелец | Устойчивость |допустимая регрессия | Recovery / snapshot |
| --- | --- | --- | --- |
| TermFile; локален узлу | Устойчивый checked replacement | Выборы/голос; regression запрещён | Reopen отдельно от ledger install |
| Ledger; consensus thread | Sync зависит от flags | Append/truncate uncommitted suffix | Scan/install; snapshot header |
| raft/wal; apply path | Производный committed payload | Ordered materialization и GC | Ledger replay и backup WAL |
| PGDATA; процессы PG | Native pages/checkpoints | Execution раньше quorum | WAL rebuild или backup; rejected pages не закрыты |

## Состояние и crash windows

Владелец и устойчивость разделены: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state и PGDATA не являются одной атомарной записью. Потеря volatile cursors допустима только при восстановлении из авторитетной истории. Таблица ниже фиксирует границы установленных выводов.

| Требование → путь | Persistence/error/restart → статус |
| --- | --- |
| Stable vote → TermFile |установлено в пути |
| Durable log → ledger sync flags |зависит от обоих flags; частично |
| Apply → raft/wal → PG redo |materialization установлена; repair страниц частичен |
| Snapshot → metadata/install → backup |retry и election fence установлены; штатное PGDATA restore проверено; прерванная установка не испытана |

## Ответы Q1–Q20

| Q | Механизм или граница |
| --- | --- |
| Q1 | Штатные заголовки WAL |
| Q2 | Отдельный последовательный ledger index |
| Q3 | Term отделён от TLI |
| Q4 | Ledger, vote/meta, WAL materialization, PGDATA |
| Q5 | Операции и bytes, не complete records |
| Q6 | Пустая запись текущего term |
| Q7 | Внешний ledger без отдельного rmgr |
| Q8 | Отдельный ledger term/index; native-WAL term-map не реализован. |
| Q9 | Header ledger и отдельный backup |
| Q10 | Проверяется predecessor term/index |
| Q11 | WAL rebuild; repair страниц не доказан |
| Q12 | Admission bound не измерен |
| Q13 | Стоимость rewind/rebuild не измерена |
| Q14 | fsync и sync_rep требуют тестов страниц |
| Q15 | needs_backup и redo/retention backup |
| Q16 | Обычный commit wait; гарантия зависит от режима |
| Q17 | SQL ReadIndex не установлен |
| Q18 | Полный proof publication отсутствует |
| Q19 | Read/lock proof отсутствует |
| Q20 | Независимый no-op и promotion с барьером |

## Проверки и незавершённое

При первоначальном разборе сборка не выполнялась. Последующий [разбор commit barrier](commit-barrier-analysis.ru.md) включает изолированную сборку PG18.7/C++ и выполненные проверки: 56 component cases, штатный трёхузловой тест в четырёх режимах и прицельные probes ожиданий/настроек. Power loss, полный repair страниц и прерванный restore остаются отдельными fault-test обязательствами.

Дополнение 2026-12-21: прошли ещё шесть upstream cases (три proxy engines, `needs_backup`, backup, recovery) и собственный libpq-сценарий. [Артефакты и пределы проверки](experiments/lifecycle/README.ru.md) различают echo backends и реальные PG, default sync flags и оба флага true.

### Оставшиеся вопросы к этой реализации

| Приоритет / вопрос | Что требуется установить | Различающая проверка |
| --- | --- | --- |
| P0 / 1 | Все ли permanent write paths защищены до quorum; как исправляется уже изменённый PGDATA | Задержка quorum, buffer pressure/checkpoint, потеря лидерства и проверка heap/index/transaction status после rejoin отдельно для fsync и sync_rep |
| P0 / 1, 3 | Сохраняются ли история и установленная копия при потере питания / аварии внутри restore | Остановка в точках ledger metadata/install, PGDATA copy и `restored_backup`; перезапуск с проверкой страниц, term/vote и принятых транзакций |
| P1 / 2 | Что видит приложение при сетевых разрывах и потерянном ответе COMMIT | Отдельный сценарий «commit принят, ответ не доставлен» и проверки выбранных драйверов; отсутствие request/result dedup уже установлено |
| P1 / 3 | Как обрабатывается backup той же БД из несовместимой timeline history | Контролируемая подстановка такой копии; проверка отказа восстановления и отсутствия преждевременного serving |

По вопросу 4 пробел в исследовании механизма закрыт отрицательным ответом: динамическая реконфигурация отсутствует. По вопросу 5 источник/транспорт/локальный replay разобраны; остающиеся проверки сохранности перечислены под вопросом 1. Общие пять вопросов менять не требуется.

[Краткое досье и ранее проверенные источники](README.ru.md).

Сопоставление со штатным PG: [эксперимент native SyncRep PG17.6](../experiments/native-syncrep-boundaries.ru.md) различает ProcArray wait, standby replay, cancellation и restart. Это отдельный эксперимент координатора на stock PG, не тест данной интеграции и не её версии PG.

[life-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.cc#L66-L134
[life-main]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/pg_raft_node.cc#L13-L49
[life-members]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L9-L46
[life-quorum]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L43
[life-peers]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/peer_connection_mgr.cc#L6-L25
[life-rpc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_types.h#L175-L203
[life-client-api]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/client_types.h#L13-L65
[life-commands]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L67-L94
[life-election]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L555-L590
[life-restored]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L282-L309
[life-needs-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_needs_backup_test.cc#L1-L62
[life-handover]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1026-L1032
[life-step-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1509-L1529
[life-tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[life-status]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server_connection.h#L33-L37
[life-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.h#L7-L39
[life-route]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L382
[life-close]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L148-L184
[life-epoll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/epoll_relay.cc#L312-L371
[life-uring]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/uring_relay.cc#L449-L480
[life-proxy-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L111-L278
[life-init]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L108
[life-producer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1040
[life-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L343-L431
[life-store-put]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L129-L155
[life-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[life-pg-copy]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[life-store-get]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L223-L237
[life-provider]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L217-L225
[life-retention]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L223-L245
[life-keep]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.cc#L95-L99
[life-retry]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L963-L973
[life-snapshot-send]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_peer_connection.cc#L121-L166
[life-install]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869
[life-restart]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L517-L566
[life-request-election]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1172-L1195
[role-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L130-L157
[role-noop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L641
[role-full]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L984-L1022
[role-observer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L145-L166
[role-loop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L592-L614
[role-follower]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L508-L540
[role-term]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L656-L680
[role-events]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L487-L514
[role-demote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[role-poll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L867-L888
[role-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L465
[role-unclean]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L294-L304
[role-promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L690
[role-pg-promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L271-L281
[role-promote-end]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L690-L740
[role-pg-kill]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L254-L265
[role-rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[role-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L321-L360
[role-native-finish]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1491-L1533
[role-native-signal]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5980-L6006
