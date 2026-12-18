# dirac/pg-raft: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Прицельный source review; полный lifecycle-аудит не завершён.

## Область и настройки

Собственный C++ Raft реплицирует операции и произвольные диапазоны WAL bytes. FUSE перехватывает файловые операции штатного PG; hooks требуют приложенного патча PostgreSQL и preload-библиотеки. `leader_sync` и `follower_sync` по умолчанию false: выводы об устойчивости требуют обоих true. `commit_wait=fsync` и `sync_rep` дают разные условия записи страниц. Это первоначальная трассировка исходников; последующие запуски кластера и их ограничения описаны в разборе commit barrier.

Исходники: [src/base/config.h:49–81](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81), [src/pg_raft_wal/pg_raft_wal.c:250–284](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L250-L284).

## Запись, commit и replay

Backend меняет shared pages и генерирует WAL. `async_publish` объединяет диапазоны под pending_mtx_ и копирует bytes в WriteOp; `async_fsync` забирает остаток под той же блокировкой, поэтому ранняя запись не попадёт после flush-барьера. В fsync-режиме callback Raft освобождает PG только при успехе; ошибка становится no-consensus и PANIC в hook. В sync_rep exec синхронно добавляет запись, но PG flush возвращается до consensus completion; committed progress позднее освобождает synthetic standby/custom wait. При пустом socket hooks не устанавливаются. Commit hook опционален, его патченный caller зависит от synchronous settings. Обычный синхронный commit сохраняет XID в ProcArray во время ожидания; это не защищает async settings, cancellation и restart.

Исходники: [src/node/node_wal_tracker.cc:107–204](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204), [src/pg_raft_wal/pg_raft_wal.c:176–215](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L215), [external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch:145–163](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163).

## Протокол и committed materialization

Freshness голоса сравнивает term/index лексикографически; TermFile сохраняет голос через checked temp-write/fsync/rename/directory-sync. Выборы добавляют пустую запись текущего term. Проверка predecessor и опциональный sync follower предшествуют success; commit leader требует текущего term и учитывает durable_idx. Упорядоченное применение пишет производный raft/wal до on_applied и продвижения локальных WAL sender. Получение payload consensus follower поэтому не равно replay в PG. Состав задан конфигурацией; работающий онлайн-переход §6 не установлен.

Исходники: [src/raft/ledger.cc:1842–1963](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963), [src/raft/raft_server.cc:593–754](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754), [src/raft/raft_server.cc:900–952](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L952), [src/raft/raft_server.cc:1208–1274](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274), [src/node/node.cc:470–485](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485).

## Restart, repair и установка snapshot

InstallSnapshot принимает chunks во временный install file, проверяет целый header, ставит needs_backup, сохраняет metadata с pending install, заменяет ledger и очищает ссылку. Crash между шагами явно передан Ledger::open. Callback installed останавливает PG и ставит physical restore в очередь. restore_latest_backup загружает scratch, восстанавливает PGDATA, переносит WAL backup, ставит GC floor по redo и затем вызывает restored_backup; EAGAIN сохраняет needs_backup для повтора. Это staged-протокол ledger+backup, не атомарный rename PGDATA. При needs_backup запрещено собственное выдвижение. Прерванное restore и устойчивость его файловых операций требуют runtime-проверки.

Исходники: [src/raft/raft_server.cc:780–869](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869), [src/node/node.cc:254–298](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L298), [src/node/node.cc:385–429](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429), [src/node/node.cc:516–566](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L516-L566).

## Сценарии отказа и обслуживание

Потеря leadership блокирует tracker и убивает PG; promotion ждёт flush локальной standby до выбранного WAL и фиксацию новой timeline; затем пытается выполнить checkpoint до трафика, но ошибка checkpoint только логируется. Rejoin перестраивает pg_wal; если redo старше сохранённого WAL, берёт backup. В этом пути вызов pg_rewind не установлен. Выведенный сценарий: sync_rep возвращает local flush; задержать quorum; вызвать checkpoint; потерять leadership; перестроить только WAL и перезапустить. Сохранение расходящихся heap/index/pg_xact надо проверить: замена WAL не отменяет страницы. Для fsync-барьера нужен отдельный buffer-pressure тест. Потеря SQL COMMIT reply оставляет неизвестный исход; proxy разрывает bridges при смене primary, без durable request/result dedup и SQL ReadIndex.

Исходники: [src/node/node.cc:496–514](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [src/node/node.cc:620–740](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740), [src/node/node.cc:805–849](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849), [src/proxy/proxy.cc:440–457](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L440-L457).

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
| Snapshot → metadata/install → backup |retry и election fence установлены; PGDATA installation не испытана |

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

[Краткое досье и ранее проверенные источники](README.ru.md).

Сопоставление со штатным PG: [эксперимент native SyncRep PG17.6](../experiments/native-syncrep-boundaries.ru.md) различает ProcArray wait, standby replay, cancellation и restart. Это отдельный эксперимент координатора на stock PG, не тест данной интеграции и не её версии PG.
