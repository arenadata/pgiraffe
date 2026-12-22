# dirac/pg-raft: статическая проверка открытых вопросов

[English](source-verification.md) | Русский

**Бриф.** Dirac сохраняет предложение в отдельном ledger, согласует его и материализует WAL для PG. Ожидание flush связывает обычные PG write/commit paths с Raft, но не делает все записи PGDATA одной атомарной операцией. По коду можно установить конкретные guards, порядок сохранения и отсутствующие механизмы; универсальный repair страниц и устойчивость любого прерванного восстановления этим разбором не доказаны.

**Основание:** 2026-12-22, Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`; PG18.7 `f5c41f6681c910b3f69951bf6fb97c6d74605d25` и приложенный WAL-hooks patch. Только чтение исходников, патча и сохранённых результатов; новых сборок, PG-процессов и экспериментов нет. Исходные checkout и результаты не изменены. Ограничения прежних запусков сохранены в [barrier evidence](experiments/commit-barrier/README.ru.md), [lifecycle](experiments/lifecycle/README.ru.md) и [UX](experiments/user-experience/README.ru.md). Figure 8 остаётся [планом эксперимента](experiments.ru.md).

**Две нумерации.** Шесть [Analysis Questions](../analysis-questions.ru.md) — рамка исследования сторонних решений. Q1–Q20 из [docs/open-questions.md](../../../../open-questions.md) — вопросы и решения проектирования PGiraffe. Это не двадцать требований, которые Dirac обязан реализовать. Их сопоставление дано в конце; идентификаторы S01–S24 ниже относятся только к этому разбору.

**Статусы:** **К** — установлено по коду; **У** — условно обосновано при указанных предпосылках; **Н** — соответствующий механизм не реализован в просмотренном пути; **О** — недостаточно оснований для окончательного вывода. Статус относится к сформулированному утверждению, а не ко всему проекту.

## Реестр вопросов и результатов

| Вопрос | Прежний пробел | Установленный ответ | Статус | Подробности |
| --- | --- | --- | --- | --- |
| S01. Содержимое журналов | Смешение entry, WAL record и транзакции | Ledger хранит операции и копии byte ranges; Raft apply материализует WAL, PG redo отдельный | К | [Журналы](#storage) |
| S02. ACK и sync-флаги | Что означает durable | Значение durable зависит от режима; strict disk-ACK требует соответствующих sync paths | К/У | [Сохранение](#storage) |
| S03. Vote и частичная потеря state | Можно ли обнулить отдельный файл | Vote replacement синхронизирован; универсального repair произвольно потерянных файлов нет | К/Н | [Сохранение](#storage) |
| S04. Materialized WAL и meta | Достаточен ли checkpoint | Порядок file sync → meta есть; обязательного sync каталога нового WAL-файла в этом пути не найдено | К/О | [Checkpoint](#storage) |
| S05. Compaction и rematerialization | Можно ли удалить производный WAL | GC ограничен checkpoint/backup/redo; полный replay после произвольного удаления не гарантирован | У/О | [Сохранение](#storage) |
| S06. Четыре режима | Где именно заканчивается ожидание | FUSE/hook × flush/commit wait прослежены отдельно | К | [Режимы](#pg-paths) |
| S07. Ожидающий запрос после restart | SQL backend и entry считались одним состоянием | Backend не возобновляется; устойчивый ledger suffix может сохраниться | К/У | [Figure 8](#figure8) |
| S08. Старый term и promotion | Достаточно ли большинства старой entry | Commit требует current term; PG promotion запускается после full leadership | К/У | [Figure 8](#figure8) |
| S09. Обычные страницы | Все ли страницы удерживаются | FlushBuffer удерживает BM_PERMANENT write через pageLSN при действующем flush barrier | У | [PG paths](#pg-paths) |
| S10. pg_xact и checkpoint | Есть ли дополнительная защита | Sync CLOG path полагается на уже выполненный flush; checkpoint учитывает delay flags | К | [PG paths](#pg-paths) |
| S11. DDL и bulk | Доказан ли общий запрет записи PGDATA | Есть прямые bulk writes без обязательного предварительного XLogFlush; нужен анализ lifecycle файлов | К/О | [PG paths](#pg-paths) |
| S12. 2PC | Не прослежены callers | PREPARE/COMMIT PREPARED/ROLLBACK PREPARED вызывают flush и SyncRep; условия ожидания различаются по режимам | К/У | [PG paths](#pg-paths) |
| S13. Возврат primary | Rebuild считался возможным undo | Rebuild исправляет WAL; универсального page undo в этом пути нет | К/Н | [Recovery](#recovery) |
| S14. Interrupted install/restore | Единая ли это установка | Ledger install имеет staged recovery; PGDATA копируется отдельно in-place | К/У/О | [Recovery](#recovery) |
| S15. Совместимость backup | Что проверяется при get/restore | Creation-time verify есть; restore не сравнивает system ID/полную timeline ancestry, coverage числовой | К/Н | [Recovery](#recovery) |
| S16. Потеря связи/daemon | Callback считался полным fencing | Локальная реакция на обнаруженный новый term есть; общий независимый stop PG при смерти/паузе daemon не установлен | К/О | [Клиент и роли](#client) |
| S17. Чтения | Есть ли ReadIndex/lease | В SQL relay нет per-read подтверждения кворумом или lease-проверки | Н | [Клиент и роли](#client) |
| S18. Потерянный COMMIT reply | Можно ли определить исход/повторить | Durable request/result dedup и API определения исхода SQL-команды не найдены | Н | [Клиент и роли](#client) |
| S19. Состав и ID | Возврат узла смешивался с add/remove | Состав статический; восстановление прежнего ID не меняет кворум | К/Н | [Остальные вопросы](#operations) |
| S20. Версии и upgrade | Комментарий обещает upgrade | Есть выбор binaries/версии sender, но процедуры major/rolling upgrade и rollback не найдены | К/Н | [Остальные вопросы](#operations) |
| S21. Наблюдаемость | Можно ли увидеть все границы | HTTP status не выдаёт head/commit/match indexes и не доказывает текущий кворум | К/Н | [Остальные вопросы](#operations) |
| S22. Admission и стоимость | Можно ли получить численную оценку | Нет выделенного лимита uncommitted ledger gap; стоимость и RTO по коду не измеряются | К/О | [Остальные вопросы](#operations) |
| S23. Полнота capture и настройки | Все ли GUC/path поддержаны | Условия callers установлены; полнота всех AM/расширений, archive и recovery paths не доказана | У/О | [PG paths](#pg-paths) |
| S24. Полнота клиентских проверок | Можно ли распространить старые прогоны | Подтверждена только сохранённая матрица конфигураций; остальные драйверы и runtime-исходы остаются вне неё | О | [Границы](#limits) |
| S25. Геометрия WAL | Допустим ли произвольный PG WAL layout | Основной путь фиксирует 16 MiB segment и 8 KiB WAL block; штатный bootstrap согласуется с ними | К/У | [Совместимость](#compatibility) |
| S26. Внешние tablespaces | Полон ли backup одного PGDATA | Нет mapping внешних tablespaces; backup/store/restore не составляют общий перенос внешних данных | К/Н/О | [Совместимость](#compatibility) |

<a id="storage"></a>

## 1. История, сохранение и границы восстановления

**Предложение не становится окончательным от появления байтов на диске.** `exec()` проверяет leadership под usage/server locks, добавляет entry своего `leadership_term` и handler. Ledger копирует payload; другой узел получает эти records. Follower проверяет predecessor/цепочку, может заменить неподтверждённый suffix и лишь затем отвечает. Leader учитывает локальный `durable_idx` и проверяет term при продвижении commit. Apply пишет WAL до callback; обычный sender продвигается по `state.flushed_lsn`. [Предложение][exec], [append follower][append], [ACK][ack], [commit/apply][commit], [sender advance][node-apply]

**Disk ACK зависит от конфигурации.** При `leader_sync=true` локальный append будит sync thread; `fdatasync` предшествует продвижению durable и callback. При `follower_sync=true` принимаемые records пишутся синхронно; первый batch нового файла дополнительно синхронизирует header, при необходимости ACK делает полный ledger sync. Если `leader_sync=false`, `durable` может сразу означать записанное в ОС, а не диск. `no_sync=true` — отдельный тестовый режим. Фоновая синхронизация не заменяет ACK-after-stable-storage. Предпосылки условного вывода: успешные sync calls, корректные guarantees filesystem/storage, неизменная идентичность узлов и сохранённый term/vote. [Запись records][records], [sync thread][sync], [создание/rotation][rotate], [настройки][config]

**Term/vote и payload восстанавливаются по-разному.** Checked state replacement проверяет запись, file fsync, rename и sync родительского каталога; `vote` сохраняет значение до изменения памяти. `Ledger::open` сканирует records и открывает весь доступный хвост, а commit/apply начинают с сохранённого meta checkpoint. Reopen не равен принятию всего хвоста. Отсутствующий checked-object file может дать default object; отдельной процедуры восстановления произвольно потерянного `term`, `meta` или части ledger с оставленным PGDATA нет. После compaction отсутствие нужных ledger files может стать ошибкой startup. Удалять один файл как штатный способ repair нельзя. [Term/state files][checked], [ledger open][ledger-open], [scan tail][load-tail], [server start][start]

**Checkpoint и compaction имеют явный порядок.** Checkpoint под locks отделяет dirty set и state, синхронизирует WAL-файлы вне server lock, затем под lock проверяет `install_gen` и сохраняет checkpoint state. Meta snapshot не поднимает entry-derived позиции выше checkpoint. Compaction ограничена checkpoint и latest backup; GC сначала сохраняет meta, затем удаляет ledger files, а WAL ограничивает local redo floor. Номер meta save и `drop_epoch` не дают устаревшей задаче перезаписать более новое состояние/удалить файлы нового install. Это условное обоснование порядка, не проверка всех аварий файловой системы. [Checkpoint][checkpoint], [meta snapshot][meta], [compaction][compact], [GC][gc]

**Уточнение directory persistence.** `wal_file()` создаёт segment через `open(O_CREAT)`/`ftruncate`, а checkpoint делает `fdatasync` файла и сохраняет `raft/meta`. В этой цепочке не найден обязательный `fsync(raft/wal)` после создания нового имени. Sync каталога `raft`, где живёт meta, не равен sync дочернего каталога `raft/wal`. Поэтому portable доказательство сохранности новых directory entries до durable meta не завершено. Для history files есть отдельный temp-write/rename path, но результат sync каталога там не проверяется. Это установленная граница порядка операций, не наблюдавшаяся потеря. [Создание WAL][wal-file], [checkpoint][checkpoint], [history][history]

**Производность не означает произвольную удаляемость.** Saved meta позволяет начать apply после checkpoint, а compaction уже могла убрать соответствующие payload records. Поэтому для восстановления нужны согласованные ledger/meta/WAL и, при необходимости, backup; одного оставшегося ledger suffix недостаточно. Прежний rematerialization test удалял **WAL и meta**, сохранял ledger и использовал `no_sync=true`. Он не устанавливает recovery после удаления только WAL при сохранённом meta. [Test][rematerialize], [start][start], [compaction][compact]

<a id="pg-paths"></a>

## 2. Где ожидание связано с PostgreSQL

**Базовая последовательность обычного logged COMMIT:** COMMIT record → `XLogFlush` → `TransactionIdCommitTree` → `SyncRepWaitForLSN` → выход из ProcArray → ответ. Создание COMMIT record не равно PG commit status, окончанию SQL-команды или Raft commit. Физические изменения shared pages выполнялись раньше. [Native commit][pg-commit], [ProcArray][pg-procarray]

| Режим | Что удерживает primary | Ошибка/отмена и предел |
| --- | --- | --- |
| FUSE + `fsync` | `op_fsync → tracker.async_fsync`; callback ждёт Raft apply | Ошибка flush; полнота доставки разных sync methods/FUSE interrupts не доказана |
| Hooks + `fsync` | Запрос `F`; hook возвращается после callback Raft | Ошибка/потеря ответа приводит к PANIC; никакой локальный retry F вслепую |
| FUSE + `sync_rep` | Flush завершается после local append; native SyncRep ждёт feedback `SyncAcker` | Native cancel/terminate может закончить ожидание без quorum; feedback capped по Raft и полученному LSN |
| Hooks + `sync_rep` | Flush завершается локально; `sync_rep_wait_hook` ждёт `C` | Blocking socket read; ошибка вызывает PANIC. Вызов зависит от `SyncRepRequested`, bool `commit` модулем не используется |

[Tracker][tracker], [модуль][module], [patch caller][patch-sync], [SyncAcker][acker], [native cancel][pg-cancel]. Смена tracker epoch сбрасывает custom waits; старые callbacks не продвигают новое leadership. Ошибка ожидающего handler не означает удаления ledger entry. [Wait state][waits], [role loss][role]

**Настройки — условия вывода.** `SyncRepRequested()` требует `max_wal_senders>0` и `synchronous_commit>local`. Patch вызывает C до native проверки `synchronous_standby_names`, поэтому пустое имя standby само по себе не отключает C; для FUSE/SyncAcker оно существенно. `local/off` либо нулевой `max_wal_senders` исключают C. Ordinary `synchronous_commit=off` может ответить до flush и в fsync-режиме. FUSE зависит от native fsync syscall; hook F в патче вызывается в самой flush-ветке XLogWrite, до решения о native fsync. Нельзя считать все последствия `fsync=off` одинаковыми для FUSE и hooks. Строгий рассматриваемый режим сохраняет `fsync=on`, `fdatasync`, действующий preload, оба ledger sync-флага и managed recovery. [Условие][pg-requested], [patch][patch-flush], [PG defaults][pg-defaults]

### Native paths: что установлено вместо общего предположения

| Путь | Порядок в коде | Вывод для Dirac |
| --- | --- | --- |
| Обычный permanent heap/index buffer | `FlushBuffer → XLogFlush(pageLSN) → smgrwrite` | При полном capture и действующем flush barrier WAL, покрывающий этот pageLSN, согласуется до записи этой версии страницы; не аудит всех AM |
| Commit status / SLRU | Sync commit передаёт в CLOG `InvalidXLogRecPtr`; async — commit LSN. SLRU flush проверяет только имеющиеся group LSN | В fsync-режиме sync path полагается на уже согласованный flush. В sync_rep дополнительного Raft-гейта для уже отмеченного sync commit в CLOG нет |
| Commit timestamp, если tracking активен | `TransactionTreeSetCommitTsData` до commit XLogFlush; dirty SLRU инициализируется без group LSN | Метаданные commit_ts могут измениться до flush даже в fsync-режиме; CLOG-вывод не охватывает все SLRU |
| Checkpoint при обычном COMMIT | Backend держит `DELAY_CHKPT_START` до возврата XLogFlush и CLOG update; checkpoint ждёт такие VXID | При зависшем flush checkpoint может остановиться до CheckPointGuts. В sync_rep flag уже снят до отдельного wait; эту защиту переносить на него нельзя |
| Физическое усечение relation | `RelationTruncate`: WAL truncate → XLogFlush → smgrtruncate | Имеет явный flush barrier; это конкретный storage path, не все варианты SQL TRUNCATE |
| Создание/удаление storage | Создание файла и pending-delete lifecycle; commit-time deletes после RecordTransactionCommit | Файл может существовать до окончательного commit; смысл определяют каталог/транзакция/последующий cleanup. DDL не сводится к одной записи страницы |
| Bulk/new relation/index build | `log_newpages → XLogInsert`, затем прямые `smgrextend/smgrwrite`; завершение регистрирует sync либо sync-ит relation | В этом пути нет обязательного предварительного XLogFlush между FPI и записью каждой страницы. Для B-tree build/copy storage есть реальные callers. Общий запрет любых физических writes до quorum не установлен |
| PREPARE TRANSACTION | PREPARE WAL → обязательный XLogFlush → MarkAsPrepared → SyncRep(false) | При fsync wait flush охватывает PREPARE; в sync_rep локальное prepared-state появляется до отдельного wait |
| COMMIT PREPARED | COMMIT WAL → обязательный XLogFlush → commit tree → SyncRep(true) | Flush остаётся обязательным даже при local/off, но в sync_rep он локальный, а отдельный wait зависит от условий выше |
| ROLLBACK PREPARED | ABORT WAL → обязательный XLogFlush → abort tree → SyncRep(false) | Тот же разрыв между локальным flush и quorum в sync_rep; module C не различает true/false |
| Temporary / unlogged | Часть data changes не WAL-логируется; permanent init fork unlogged relation обрабатывается отдельно | Не являются обещанием репликации временных/unlogged содержимых через этот WAL transport |

Основания: [buffer write][pg-buffer], [CLOG contract][pg-clog], [status caller][pg-status], [SLRU][pg-slru], [checkpoint delay][pg-checkpoint], [delay flag][pg-commit-flag], [truncate][pg-truncate], [create storage][pg-create], [commit cleanup][pg-delete], [bulk][pg-bulk], [bulk finish][pg-bulk-finish], [FPI insertion][pg-fpi], [B-tree caller][pg-btree], [copy storage][pg-copy], [prepare][pg-prepare], [commit prepared][pg-commit-prepared], [abort prepared][pg-abort-prepared], [unlogged scope][pg-unlogged]. Это статически установленные callers, а не новые прогоны 2PC/DDL.

**Отдельная SLRU-предпосылка.** При активном `track_commit_timestamp` обычный COMMIT обновляет commit_ts до `XLogFlush`. Setter помечает страницу dirty; `SimpleLruInit` задаёт 0 LSN groups, поэтому общий SLRU writer не выполняет для неё CLOG-подобный `XLogFlush(max_lsn)`. Это допускает запись соответствующих metadata до окончания quorum wait при вытеснении страницы; не утверждает её фактическую запись в прежних опытах и не доказывает видимое расхождение таблиц. [Caller][pg-ts-caller], [active guard][pg-ts-active], [dirty page][pg-ts-dirty], [SLRU init][pg-ts-init], [writer][pg-slru].

**Граница доказательства.** В bulk path речь о наполнении нового storage; ранняя запись его байтов сама по себе не доказывает видимое расхождение. Нужно учитывать relfilenumber, каталог и transactional cleanup. Аналогично, данные незавершённой SQL-транзакции могут законно сохраниться, если WAL её изменений уже принят, а COMMIT нет: MVCC отличает наличие tuple от committed-видимости. Доказательство для одной BM_PERMANENT страницы не является доказательством byte-identical PGDATA или всех restart outcomes.

<a id="figure8"></a>

## 3. Figure 8: что следует из кода без прогона

**Условная модель.** Пусть entry `i` term `T` содержит WAL COMMIT транзакции X; это дополнительная привязка для рассуждения, а не свойство всех Raft entries. Цифры Figure 8 — terms, не SQL IDs. Перечисленные состояния рассматриваются при фиксированном составе, корректных vote/log matching rules, сохранённом stable state, полном capture и managed PG restart. Их динамическая достижимость в этой ревизии не объявляется проверенной.

| Этап | Ledger / consensus | PostgreSQL и ожидающий запрос |
| --- | --- | --- |
| (a) | У S1/S2 есть entry i; большинства нет | В fsync ждёт F/перехваченный flush; в sync_rep локальный PG commit stage уже пройден и ждёт отдельный wait. Рабочий WAL может содержать COMMIT record |
| Падение S1 | При сохранённом локальном ledger entry i может пережить процесс; quorum wait не удаляет её | Погибший backend и его socket wait не возобновляются. Startup с running marker перестраивает рабочий WAL и запускает standby; это не автоматическое стирание ledger |
| (b) | S5 получает голоса и автоматически добавляет no-op нового term; конфликтующая клетка может быть именно no-op | Если эта no-op ещё не закреплена, S5 не достигает full leadership и не продвигает PG. Если она уже committed, требуемое далее избрание S1 без неё противоречило бы election restriction |
| (c) | Старая i оказывается на большинстве, но `entry.term != leadership_term` удерживает commit. Новая no-op локально есть, большинства у неё нет | В штатном возврате S1 остаётся PG standby: callback promotion ещё не вызван. Нельзя предполагать, что он уже выполняет новые SQL как primary этого term |
| (d) | Будущий лидер с допустимо более свежим log может заменить **непринятую** i; AppendEntries исправляет ledger suffix | Рабочий WAL прежнего primary rebuild-ится, но автоматический undo всех старых страниц из этого не следует |
| (e) | Commit current-term no-op фиксирует весь предыдущий префикс, включая i. Старое несовместимое предложение больше не должно выиграть выборы | WAL COMMIT X теперь принадлежит принятой истории и может быть replayed. X может стать видимой после потери исходного клиентского соединения; это допустимый неизвестный клиенту исход |

**Почему это не просто «сохранится/пропадёт транзакция».** После restart могут одновременно существовать: потерянная SQL-сессия, сохранённая непринятая entry в ledger и рабочий PG WAL без её COMMIT. Запись станет окончательной только по дальнейшему consensus. Локальное наличие `pg_xact`/страниц в sync_rep — отдельная обязанность восстановления. Потерянный ответ follower не равен отсутствию копии; потерянный ответ клиенту не равен отсутствию commit.

**Опора на guards.** `make_leader()` добавляет current-term no-op; `update_match_index()` отбрасывает majority-only продвижение старого term. Только `commit_idx == last_entry.index` в ответном пути переводит candidate в leader и вызывает observer; Node начинает promotion из этого события. `exec()` не принимает SQL-generated WAL до `is_leader()`. RequestVote сравнивает `(lastTerm,lastIndex)`; AppendEntries проверяет predecessor и защищает известный committed prefix. Это локальное обоснование переходов при предпосылках Raft, не полный формальный proof всей конкурентной реализации. [No-op][noop], [full leadership][full], [commit][commit], [observer][node-events], [promotion][promote], [exec][exec], [vote][vote], [append][append], [ACK guard][ack]

**Потеря связи — другой случай.** Пока S1 не обработал потерю роли, backend может продолжать ждать; callback не выполняется от одного отсутствующего ответа. Обработанный новый term завершает pending handlers ошибкой и переводит PG через остановку/rejoin. Завершение только daemon не тождественно завершению PG; это рассмотрено ниже. [Role loss][role], [PG reaction][node-events], [unclean restart][unclean]

<a id="recovery"></a>

## 4. Что восстанавливается и что не проверяется

**Rejoin не является page undo.** `restart_as_standby` останавливает/reap PG, отключает capture/mappings, выбирает rebuild либо backup по redo coverage, пишет standby config и стартует PG. `rebuild_pg_wal` работает с WAL/history/temp files; он не открывает heap/index/pg_xact как объекты исправления. Fallback restore выбирается при предусмотренной нехватке WAL или неудаче restart; расхождение данных при успешном старте этим условием не выявляется. `wait_ready` проверяет свой postmaster и готовность принимать подключения, а не эквивалентность PGDATA принятой истории. [Rejoin][rejoin], [WAL rebuild][rebuild], [fallback][demote], [readiness][ready]

**Противоречие предпосылок для sync_rep установлено статически.** Обоснование «непринятые permanent effects не записаны, поэтому rewind не нужен» применимо лишь к покрытым flush-gated paths. В sync_rep обычный flush, CLOG update и часть file writes предшествуют отдельному quorum wait. Поэтому generic repair нельзя считать выполненным одним WAL rebuild. Это отсутствие общего доказанного механизма, а не подтверждённая порча полного кластера. Для fsync также остаётся жизненный цикл bulk/DDL storage. [PG paths](#pg-paths), [native commit][pg-commit], [rebuild][rebuild]

**Ledger install имеет восстанавливаемые промежуточные стадии.** Подготовка проверяет records/конец файла и синхронизирует install file и каталог. Server сначала сохраняет meta с именем install, затем заменяет ledger и сохраняет meta без install. Startup завершает названный install, если временный файл ещё существует; после rename читает обычные файлы по meta. Term/vote не входят в удаляемые ledger имена. Это условное обоснование предусмотренных file-operation boundaries, если sync/rename соблюдают контракт; оно не доказывает атомарную установку PGDATA. [Prepare/finish][install-files], [pending install startup][ledger-open], [install ordering][install], [checked meta][checked]

**Physical restore — другая транзакция состояния.** PG останавливается; store копируется в scratch; `PgInstance::restore` очищает содержимое прежнего data directory и делает `rsync -a`, затем Node перемещает WAL и снимает `needs_backup` по числовому segment coverage. Отдельных atomic directory switch и финального durable PGDATA-tree barrier в этом пути нет. `write_marker` и часть helpers вызывают fsync без проверки результата. Retry/rebuild помогают повторить путь, но не заменяют доказательство сохранности всех файлов при прерывании. [Restore][restore], [copy][pg-restore], [marker][marker], [prefix helper][rebuild-prefix]

**Creation-time verification не равно restore-time validation.** Producer вызывает `verify_backup`, сравнивает system identifier с PG-источником и запускает проверяющую утилиту. `DirBackupStore::get` просто копирует выбранный каталог; Node restore не повторяет этот verify и не сравнивает backup system ID с прежним PGDATA/ledger. `restored_backup()` сравнивает **числовой segment LSN**, а не ancestry timeline или group identity. Поэтому «несовместимая история будет явно отклонена до serving» не установлено. Имена latest backup также не являются результатом проверки его текущего содержимого; автоматического fallback к заведомо пригодной старой копии здесь нет. Это требует доверенного отдельного store на кластер и согласованного backup/WAL. [Producer verify][verify-backup], [get/latest][store-get], [restore][restore], [coverage][restored]

**Частичная потеря state.** Полный wiped-member возврат в прежнем составе подтверждён старым тестом; произвольные комбинации «meta осталось, WAL/ledger/term исчезли» им не покрыты. Условие recovery — доступная согласованная история и совместимый backup. Отсутствующая часть не становится безопасной для удаления от того, что её можно заново создать как пустой объект. [Сохранение](#storage), [lifecycle evidence](experiments/lifecycle/README.ru.md)

<a id="client"></a>

## 5. Клиент, чтения и смена роли

**Завершение ожидания не переносит SQL-сессию.** При обработанном higher term pending handlers получают not-leader; tracker epoch сбрасывает custom waits, Node останавливает PG. Hooks при ошибке F/C дают PANIC, а native SyncRep имеет собственные cancel/terminate paths. При физическом завершении PG не остаётся живого SQL-запроса, который можно «продолжить» после restart. Entry ledger и исход команды — другие объекты. [Handlers][role], [tracker][waits], [module][module], [native wait][pg-cancel]

**Независимый fencing всего daemon не установлен.** Callback умеет остановить PG, пока daemon выполняет код; spawn создаёт отдельную группу PG и не устанавливает parent-death termination. Server error может вызвать abort daemon. Поэтому из наличия callback нельзя вывести остановку PG при любой смерти/паузе daemon. Новый term и отсутствие кворума — разные события: periodic лидер продолжает свою роль, а per-read quorum round там не выполняется. [PG kill][node-events], [spawn][spawn], [error][abort], [periodic][periodic]

**Свежесть SQL-чтения не подтверждается этим relay.** Proxy выбирает единственный наблюдаемый leader+serving по периодическому HA status и пересылает protocol bytes. Путь SQL SELECT не проходит Raft ReadIndex/lease-validation перед ответом; существующая сессия сохраняет прежний backend до закрытия. При локальной недоступности других HA-каналов наблюдение одного serving не является доказательством актуального кворума. Поэтому обещание линеаризуемых чтений при произвольной смене лидерства из этого пути не следует. Это установленное отсутствие соответствующего протокола, а не только отсутствие нового теста. [Selection][proxy-select], [relay][proxy-relay], [status bits][status-bits], [periodic][periodic]

**Standby получает только принятый WAL, но может отставать по redo.** Это не линейный read barrier. Отдельного ReadIndex→MVCC/lock-wait алгоритма из Q17–Q19 в Dirac не найдено; native hot standby conflict resolution остаётся задачей PG. Не следует приписывать проекту ни такой алгоритм, ни специфический deadlock отсутствующего механизма. [Delivery][node-apply], [native conflicts][pg-conflict]

**Ровно один раз после потери ответа — не предоставляемая гарантия.** Proxy не ведёт SQL request-ID/result state и не предоставляет API исхода операции. Commit мог завершиться до разрыва; повтор может выполнить работу ещё раз. Это окончательный ответ об отсутствии механизма дедупликации, а не приглашение трактовать connection error как rollback. Наблюдение других драйверов/исключений остаётся вне сохранённых проверок. [Relay/close][proxy-relay], [UX limits](user-experience.ru.md#покрытие-и-открытые-вопросы)

<a id="operations"></a>

## 6. Состав, версии, наблюдаемость и стоимость

- **Состав:** ID — индекс в `servers`, quorum и peer arrays создаются фиксированными. В типах RPC/commands нет old/joint/new configuration protocol. `needs_backup` запрещает самовыдвижение, но сохраняет voting/replication; это не learner admission. Остановка, возврат, новый диск прежнего ID и добавление voter — разные операции. Безопасное сосуществование двух экземпляров одного ID не обеспечивает отдельный протокол; нужен внешний контроль идентичности. [Config/types][membership], [quorum][quorum], [election guard][election-guard], [полный разбор](architecture-analysis.ru.md#membership)
- **Upgrade:** `pg_major_version` выбирает `install_dir/<major>/bin` и reported sender version. Несмотря на комментарий, запуска `pg_upgrade`/миграции PGDATA в Node/process paths нет. Versioned ledger/старый RaftState reader test не равны mixed-version/rolling/rollback контракту. Переход LMDB → ledger прямо требует fresh clusters; hook patch привязан к PG18.7. [Paths][init], [version setting][config-version], [format transition][ledger-transition], [state compatibility test][state-test], [build script][hook-build]
- **Наблюдаемость:** `/health` — ответ proxy; `/primary` — выбранный маршрут. `/status` содержит applied index и отдельные PG LSN, но не head/commit/per-voter match и не сертификат кворума. Это установленная граница интерфейса. [HTTP][http], [status][proxy-status], [подробности](admin-experience.ru.md#4-что-видно-оператору)
- **Admission / цена:** `write_op_bytes` ограничивает batch threshold, не общий непринятый хвост. Ожидание flush, PG locks/buffers и transport создают backpressure, но выделенного budget по uncommitted ledger gap в config/tracker/exec нет. Формат и число копий определяются по коду; admission bound, RTO, цена rebuild против rewind и throughput требуют данных о workload/storage. Это не неизвестная скрытая реализация, а отсутствие измерений и отдельной policy. [Config][config], [publish][publish], [exec][exec] Rebuild рабочего WAL не равен полной пересборке физической БД из Q13.
- **Deployment/compatibility:** dependencies, HBA, TLS propagation, shared backup store и upgrade gaps разобраны в [admin-experience](admin-experience.ru.md); наличие поддерживаемых пакетов/образов вне checkout исходники не устанавливают. Выводы относятся к закреплённой ревизии, а не ко всем версиям продукта.

<a id="compatibility"></a>

### Дополнение проверки: геометрия WAL и внешние tablespaces

**Геометрия WAL — ограничение интеграции.** `kWalSegmentSize=16 MiB`, `kWalBlockSize=8192`; вычисление имён/LSN, mmap и hook-приём используют эти константы. Node создаёт sender с default 16 MiB. Наличие параметра segment size у отдельного WalSender не означает поддержку произвольной геометрии всем стеком. Штатный `pg_raft_initdb` вызывает `pg.init()` без custom WAL-size arguments, поэтому согласуется со стандартной геометрией PG18.7. Иные segment/block sizes не следует объявлять поддержанными без отдельной адаптации/проверки. [Константы][geometry], [mmap][geometry-mmap], [hook][geometry-hook], [sender default][geometry-sender], [Node][geometry-node], [bootstrap][bootstrap-default].

**Копирование PGDATA не покрывает произвольные внешние tablespaces.** `PgInstance::backup` запускает `pg_basebackup -D … -X stream` без `-T` или tar-format; default plain PG сохраняет абсолютные пути tablespace при отсутствии mapping и требует пустых целевых каталогов. Здесь источник и backup client находятся на одном host: существующий внешний tablespace нельзя считать автоматически перенесённым в scratch. Store копирует дерево с `copy_symlinks` и пропускает symlinks при fsync traversal; restore использует `rsync -a`, сохраняя links. Отдельной процедуры упаковки, переназначения путей и восстановления внешних деревьев в этих путях нет. Следовательно, поддержка обычного layout не доказывает поддержку external tablespaces; конкретный отказ backup или поведение rejoin в таком layout не испытывались. [Backup command][tablespace-backup], [plain default][pg-basebackup-format], [target paths][pg-tablespace-target], [mapping][pg-tablespace-map], [empty-directory check][pg-tablespace-empty], [store copy][tablespace-copy], [restore][pg-restore].

<a id="mapping"></a>

## 7. Сопоставление с Q1–Q20 PGiraffe

| Вопрос PGiraffe | Ответ по Dirac и граница |
| --- | --- |
| Q1. WAL headers | Штатные PG headers; Raft metadata снаружи |
| Q2. Log position | Последовательный ledger index, не record-end LSN |
| Q3. Term / timeline | Раздельные координаты; timeline history передаётся TimelineOp |
| Q4. Storage | Ledger + term/meta + materialized WAL + PGDATA; не одна атомарная запись |
| Q5. Entry boundary | Произвольный byte range/операция, не обязательный complete WAL record |
| Q6. Term start | Отдельная current-term no-op до full leadership/promotion |
| Q7. RM_RAFT_ID | Такой rmgr не нужен этой схеме: протокол вне WAL PG |
| Q8. Term map | Ledger term/index; native term→WAL map не реализуется |
| Q9. Checkpoint state | Ledger/meta и physical backup; online joint config отсутствует |
| Q10. Prefix matching | Predecessor term/index и ledger record chain; условие stable state сохраняется |
| Q11. Former-primary repair | Rebuild WAL + conditional restore; универсальный PGDATA undo отсутствует |
| Q12. Admission bound | Отдельный gap budget не найден; численный предел не установлен |
| Q13. Rewind vs rebuild cost | `pg_rewind` в rejoin нет; стоимость не измерена |
| Q14. Prevent persistent effects | Условная защита FlushBuffer/truncate; bulk/new storage не покрыт общим запретом |
| Q15. Bootstrap | Shared-store physical backup + ledger/WAL catch-up; validation/crash boundaries выше |
| Q16. MVCC / quorum | Native visibility и wait reuse; это не универсальное представление Raft commit через MVCC |
| Q17. ReadIndex + MVCC | Специального алгоритма нет; обычная standby может отставать |
| Q18. Publication gaps | Нет отдельного сертификата опубликованного SQL-префикса; остаётся native PG visibility |
| Q19. Read waits for its own lock | Специального distributed ReadIndex wait нет; native PG conflict resolution не переопределён |
| Q20. Certify inherited suffix | Внешний ledger no-op фиксирует префикс до promotion; это другой ответ, чем native-WAL-only marker |

<a id="limits"></a>

## 8. Что закрыто и что остаётся открытым

**Усилено по коду:** fate backend/ledger/WAL разделены; full leadership и обе ветки Figure 8 объяснены условно; перечислены реальные 2PC callers; CLOG и checkpoint guards прослежены; найден конкретный bulk path вне общего FlushBuffer-доказательства; разграничены install ledger и PGDATA; установлены пределы restore validation, чтений, membership и upgrade.

**Не превращены в гарантии:** общий logical repair PGDATA, полнота всех PG/extension write paths и capture, физическая durability каждого directory/install boundary, согласованность внешнего archive/store, вся матрица клиентских протоколов и реальные цены эксплуатации. Указанная недостающая sync/validation операция не равна уже наблюдавшейся потере/порче. Одного статического обзора недостаточно для полного формального proof конкурентного протокола и файловой системы.

**Прежние проверки сохраняют прежнюю область:** 56 component cases, четыре трёхузловых smoke-режима, targeted tracker/FUSE/PG-hook checks, lifecycle и UX. `no_sync=true`, default sync flags, управляемый endpoint вместо Raft и настоящий PG+Raft — разные условия. Новых Figure 8, 2PC, bulk, power-loss или recovery-прогонов здесь нет. Численные эксплуатационные вопросы нельзя закрыть названием функции или успешным unrelated test.

[exec]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L228-L279
[append]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L964-L1041
[ack]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L897-L952
[commit]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274
[node-apply]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485
[records]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L834-L915
[sync]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1143-L1197
[rotate]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L769-L831
[config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L93
[checked]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963
[ledger-open]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L514-L559
[load-tail]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L668-L704
[start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L84
[checkpoint]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L410-L443
[meta]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.h#L420-L436
[compact]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1423
[gc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1436-L1506
[wal-file]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L358-L383
[history]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/wal_segment.cc#L153-L179
[rematerialize]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_rematerialize_test.cc#L24-L50
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[module]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L148-L215
[patch-sync]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163
[acker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L218-L243
[waits]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L5-L68
[role]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L508-L538
[patch-flush]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L95-L140
[pg-defaults]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L126
[noop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L638
[full]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L987-L1022
[node-events]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L487-L514
[promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740
[vote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L708-L754
[unclean]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L289-L298
[rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[rebuild]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L98-L192
[demote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[ready]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L304-L338
[install-files]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1766-L1837
[install]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L828-L869
[restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[pg-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[marker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L43-L55
[rebuild-prefix]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L75-L93
[verify-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L401-L431
[store-get]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L204-L249
[restored]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L293-L309
[spawn]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/process.cc#L29-L94
[abort]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1565-L1568
[periodic]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L108-L173
[proxy-select]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[proxy-relay]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L382
[status-bits]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_client_connection.cc#L5-L11
[membership]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_types.h#L174-L202
[quorum]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L41
[election-guard]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L562-L591
[init]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L12-L14
[config-version]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L14-L19
[ledger-transition]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/ledger.md#L29-L44
[state-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger_test.cc#L457-L487
[hook-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L1-L73
[http]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/admin.cc#L162-L217
[proxy-status]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L389-L446
[publish]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L144
[pg-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1502-L1567
[pg-procarray]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2398-L2405
[pg-cancel]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L280-L325
[pg-requested]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/replication/syncrep.h#L14-L22
[pg-buffer]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4341-L4397
[pg-clog]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L139-L150
[pg-status]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/transam.c#L239-L256
[pg-slru]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/slru.c#L888-L927
[pg-checkpoint]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7180-L7213
[pg-commit-flag]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1422-L1452
[pg-truncate]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L391-L427
[pg-create]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L108-L178
[pg-delete]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2440-L2478
[pg-bulk]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L242-L307
[pg-bulk-finish]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L130-L218
[pg-fpi]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xloginsert.c#L1180-L1229
[pg-btree]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtsort.c#L1141-L1153
[pg-copy]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L478-L504
[pg-prepare]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1195-L1256
[pg-commit-prepared]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2388-L2411
[pg-abort-prepared]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2465-L2499
[pg-unlogged]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L139-L179
[pg-conflict]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/standby.c#L602-L671
[geometry]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/base.h#L42-L70
[geometry-mmap]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/wal_segment.cc#L49-L74
[geometry-hook]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L57-L76
[geometry-sender]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender_server.h#L18-L27
[bootstrap-default]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L68-L84
[tablespace-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L342-L368
[tablespace-copy]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L33-L58
[pg-basebackup-format]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L2607-L2613
[pg-tablespace-target]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L1142-L1168
[pg-tablespace-map]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L1674-L1695
[pg-tablespace-empty]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L2062-L2088
[pg-ts-caller]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1462-L1478
[pg-ts-active]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L141-L158
[pg-ts-dirty]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L222-L240
[pg-ts-init]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L555-L561
[geometry-node]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L326-L352
