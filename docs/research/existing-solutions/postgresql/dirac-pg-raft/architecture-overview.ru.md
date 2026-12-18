# dirac/pg-raft: архитектура крупными блоками

[English](architecture-overview.md) | Русский

Обзор развёртывания и компонентов в стиле UML: **граница узла → PostgreSQL → отдельный процесс `pg_raft_node` → его внутренние компоненты → файлы**. Основание — код ревизии [`c7e4fd01`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef). Это первый уровень архитектурной карты; внутренний алгоритм Raft пока свёрнут в `RaftServer`.

У проекта **два способа перехвата WAL**. Настройка ожидания кворума `commit_wait` независима от них: она не создаёт третий способ интеграции с PostgreSQL.

## 1. FUSE — PostgreSQL без патча

![Архитектура FUSE](diagrams/architecture-fuse.ru.svg)

[Открыть SVG](diagrams/architecture-fuse.ru.svg) · [PNG](diagrams/architecture-fuse.ru.png)

PostgreSQL выполняет обычный файловый I/O. FUSE mount над `pg_wal` направляет его в `WalFuseOps` внутри внешнего `pg_raft_node`. Там WAL записывается в файлы backing-каталога `pg/pg_wal`, а `NodeWalTracker` передаёт операции и байты в `RaftServer`. Патч ядра и модуль внутри PG не требуются: **класс интеграции 1**.

## 2. WAL hooks — патч PG и загружаемый модуль

![Архитектура WAL hooks](diagrams/architecture-hook.ru.svg)

[Открыть SVG](diagrams/architecture-hook.ru.svg) · [PNG](diagrams/architecture-hook.ru.png)

Патченое ядро вызывает `pg_raft_wal`, загруженный через `shared_preload_libraries`. Модуль общается по Unix socket с `WalHookServer` внешнего демона. Для `W` передаются координаты записанного диапазона, **а WAL-байты демон читает из файла через mmap**; поле `data` write-hook не пересылается. `F` и `C` обслуживают ожидания flush/commit; `T` передаёт timeline history, включая её содержимое. FUSE в этом режиме не используется: **класс интеграции 3**.

## Что общее и как читать схемы

- **Клиентский путь:** `pg_raft_proxy` пересылает PG-протокол на узел с признаком `serving`. На схемах показан основной порт прокси; прямые PG-подключения и дополнительные порты прокси опущены.
- **Путь репликации:** между узлами идут Raft RPC с ledger records и WAL payload. Согласованные записи материализуются в `raft/wal`; локальный replication server выдаёт этот WAL обычному PG walreceiver. Обычная выдача ограничена `state.flushed_lsn`, а перед promotion sender отдельно продвигается до `state.wal_end`; учитываются также границы timeline. Наличие байтов в `raft/wal` не означает, что весь файл уже разрешено выдать. Redo выполняет процесс recovery. **Raft apply и PG redo — разные этапы.**
- **Полнота компонентов:** на primary раскрыт capture, на standby — локальный sender. На самом деле оба компонента существуют на каждом узле. Полученный standby WAL не публикуется обратно в Raft; tracker публикует его только в режиме лидера. В hooks-режиме модуль установлен и на standby, но на картинке её внутренности свёрнуты.
- **Управление:** `Node/PgInstance` внутри демона запускает, останавливает и продвигает PG; Raft-лидер и готовый PG primary — разные стадии. Эти связи отделены от SQL и WAL.
- **Bootstrap и backup:** `pg_raft_initdb` — отдельная одноразовая утилита с временным PG. Рабочие узлы создают и восстанавливают физические backup через файловый `DirBackupStore`. На схеме стрелка рабочего backup/restore раскрыта для B; A также умеет восстанавливаться из backup. Сам `BackupStore` здесь — каталог, не отдельный сетевой сервис.
- **Масштаб:** раскрыты primary и одна standby; свёрнутый блок обозначает остальных участников из `config.servers`. Это не утверждение о двухузловом кворуме. От A показаны отдельные прямые Raft-связи с B и остальными участниками; общей шины или посредника в коде нет.

Стрелки показывают логические потоки, а не инициатора `connect` или временной порядок исполнения. PG walreceiver сам подключается к локальному sender; зелёная стрелка показывает обратное направление WAL-данных. Прокси инициирует HA-соединения и получает heartbeat/status; оранжевые стрелки показывают ответы статуса. `ledger ACK` относится к AppendEntries, не к PG redo. На primary SQL может менять страницы до согласования WAL; слово committed на схеме означает Raft commit, не SQL `COMMIT`.

### Независимая настройка ожидания

| `wal_capture` | `commit_wait=fsync` | `commit_wait=sync_rep` |
|---|---|---|
| `fuse` | Ожидание Raft commit в FUSE `fsync` | Flush возвращается после локального append; ожидание через `SyncAcker` и нативный SyncRep |
| `hook` | Ожидание через flush-hook и ответ `WalHookServer` | Ожидание через добавленный `sync_rep_wait_hook` и запрос `C` |

В FUSE + `sync_rep` **`SyncAcker` — другой компонент, чем `WalSenderServer`**: он подключается по TCP loopback к native PG walsender с `application_name=pg_raft` и передаёт ограниченный Raft-прогресс. Канал условный и на картинке указан подписью. В hooks + `sync_rep` вместо него используется запрос `C`; модуль и сервер остаются в тех же процессах.

Схемы не удостоверяют durability: по умолчанию `leader_sync` и `follower_sync` выключены; настройки PG и отмена ожиданий меняют гарантии. Все файловые операции, callback ACK, восстановление страниц, snapshot install и переходы при отказах здесь не развёрнуты. Подробности — в [project-overview](project-overview.ru.md) и [архитектурном разборе](architecture-analysis.ru.md).

## Привязка блоков и связей к исходникам

| Элемент схемы | Основание в закреплённом коде |
|---|---|
| Отдельные программы и состав node | [node/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/Jamfile#L1-L35), [proxy/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/Jamfile#L21-L29) |
| FUSE, backing directory и hooks без FUSE | [Node::attach_wal](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L765-L793), [FUSE write/fsync](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L86-L125) |
| Модуль, патч и отдельный путь WAL-байтов | [_PG_init](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L251-L284), [write/flush hooks](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L215), [IPC protocol](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.h#L5-L26), [PG patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch) |
| Capture → tracker → Raft | [NodeWalTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204), [W request handler](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L57-L82) |
| Отдельные ledger и materialized WAL | [RaftServer construction](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L9-L36), [apply_entries](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1274) |
| Локальный replication server и PG standby | [создание sender](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L317-L357), [primary_conninfo](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L456), [on_applied](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L478) |
| Статус → proxy и управление PG | [LeaderTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L117), [step-down](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [promotion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740) |
| Первый backup и рабочие backup | [init_cluster](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L108), [maybe_backup](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1043), [restore](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429) |
| Оси конфигурации и ограничения ACK | [Config](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81) |

## Обновление изображений

Редактируемый источник — [build_architecture.py](diagrams/build_architecture.py), общий для обоих режимов и языков. `python3 diagrams/build_architecture.py` пересоздаёт четыре SVG без сторонних Python-пакетов. Опция `--png` дополнительно создаёт PNG; для неё нужны Playwright и Chromium (`--chrome /path/to/chromium`). В SVG блоки содержат ссылки на исходники.

Проверены привязки к ревизии, отрисовка и читаемость. Сборка продукта и запуск PG-кластера для создания схем не выполнялись.

[Глубокая перепроверка схем по коду: матрица связей, исправления и допустимые упрощения](diagram-review.ru.md).
