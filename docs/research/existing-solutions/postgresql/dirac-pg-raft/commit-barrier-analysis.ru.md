# dirac/pg-raft: Raft commit barrier и PostgreSQL WAL

[English](commit-barrier-analysis.md) | Русский

Исследование 2026-12-18. Исходники Dirac закреплены на `c7e4fd01ad32cf56181e77d43352d74adfb33aef`; native callers проверены по PostgreSQL **18.7**, выбранному [build-скриптом][pg-build]. Основа протокола — [Raft paper](../../../../../raft.pdf), Figure 2, §§5.3–5.4 и §7. Это исследование конкретной ревизии, не сертификат корректности Raft или всех SQL/recovery-путей.

Перепроверка вопросов №1 и №5: 2026-12-20, та же ревизия. Ниже сначала приведены короткие ответы, затем пути данных и ожиданий и трассировка по коду. Результаты экспериментов в §9 относятся к прежним запускам; эта перепроверка не добавляет новых runtime-проверок.

Дополнение 2026-12-21: клиентские и restore-проверки вынесены в [lifecycle-эксперименты](experiments/lifecycle/README.ru.md), покрытие всех шести вопросов — в [архитектурный разбор](architecture-analysis.ru.md#покрытие-шести-analysis-questions). Они не меняют область прежних запусков §9.

## 1. Короткие ответы и архитектурный механизм

<a id="question-1"></a>

### Вопрос №1: как согласованы Raft log и PG WAL?

**Dirac копирует WAL-операции в отдельный журнал внешнего Raft-демона и материализует принятый префикс в WAL, выдачу которого локальной standby ограничивает собственный sender. На primary режим `fsync` удерживает завершение WAL flush до Raft commit/apply, а `sync_rep` переносит ожидание в путь COMMIT; SQL и изменения страниц в памяти происходят раньше.** [Exec][exec], [commit/apply][commit], [Node][node-apply], [tracker][tracker].

> **Ключевой приём: внешний Raft-слой управляет уже существующими точками продвижения PostgreSQL.**

Сам PostgreSQL не начинает понимать кворум: интеграция управляет тем, какие WAL-байты получает standby и когда разрешено закончить перехваченную операцию primary. Raft apply материализует WAL, а PG redo применяет его к страницам — это разные этапы. «Внешний барьер» не означает «PostgreSQL ничего не ждёт» и не исключает несогласованный WAL в рабочих файлах primary. [Commit/apply][commit], [tracker][tracker].

<a id="question-5"></a>

### Вопрос №5: используется ли штатная репликация PG?

**Схема гибридная: между машинами WAL переносится собственным Raft-транспортом, а внутри каждого узла C++-сервер Dirac выдаёт его штатному PG walreceiver по протоколу физической репликации. В FUSE + `sync_rep` дополнительно используется штатный PG walsender и очередь SyncRep с синтетическим получателем `SyncAcker`; hooks + `sync_rep` заменяет это ожидание запросом к демону.** [Raft transport][peer-send], [local server][sender-server], [wiring][node-config], [acker][acker], [patch][patch].

Два вопроса описывают разные стороны решения: **№1 — где принимается решение и что оно удерживает; №5 — кто переносит данные и какие механизмы PG остаются в цепочке.** [Четыре участка репликации](#replication-mechanism) разобраны ниже; таблица четырёх сочетаний перехвата и ожидания остаётся в §6.

### Standby: не давать PostgreSQL несогласованный хвост

У обычной физической standby нет проверки «этот WAL принят Raft-кворумом?». Она воспроизводит доступный ей подходящий WAL. Поэтому **непринятый хвост сначала хранится в отдельном журнале Raft-демона, за пределами входного потока standby**. Получить запись на Raft-узел ещё не означает передать её локальному PostgreSQL. [ACK][follower-ack], [native recovery][native-recovery].

Когда Raft принимает префикс, демон подготавливает из него обычные PG WAL-файлы. Собственный локальный сервер физической репликации выдаёт PostgreSQL только разрешённую часть этого WAL. Standby получает привычный поток и выполняет обычный replay, со своей скоростью. **Барьер поставлен перед входом в PostgreSQL:** проверять кворум внутри redo для этого пути не требуется. Выдача может отставать от решения Raft; согласование не означает немедленную доставку или replay. [Материализация][wal-materialize], [Node][node-apply], [sender][sender].

```text
Получено в Raft-журнал → принято Raft → подготовлен согласованный WAL
                                           ↓ разрешённая часть
                              локальный поставщик WAL → PG standby → replay
```

Это описание штатного потокового пути. WAL из локальных файлов, backup и архива требует отдельного контроля происхождения; эти пути разобраны в §4 и §8.

### Primary: связать привычный WAL flush с решением Raft

На primary нельзя просто повторить схему standby: **primary сам исполняет SQL, меняет страницы в памяти и порождает WAL ещё до согласования**. В режиме по умолчанию Dirac перехватывает завершение WAL flush — операции, после которой PostgreSQL считает соответствующий WAL сохранённым. Перехваченный flush остаётся незавершённым, пока его запись не принята Raft и не применена внешним демоном к согласованному WAL. Только после этого ожидание PostgreSQL завершается. [Native commit][native-commit], [tracker][tracker], [apply/callback][commit].

```text
SQL уже исполняется → WAL создан → запрос WAL flush [ожидание]
                                              ↑
                  Raft принял и материализовал нужный префикс → завершить flush
```

**Так используется уже существующая зависимость внутри PG:** обычная запись изменённой постоянной страницы требует сначала завершить flush её WAL; обычный синхронный COMMIT тоже ждёт flush своего commit record. Удерживая этот flush до решения Raft, Dirac удерживает и следующие за ним действия PostgreSQL. Страницы в памяти при этом уже могут быть изменены. Это связь с конкретными штатными путями PG, а не утверждение о защите всех способов изменения PGDATA. [Запись страницы][native-buf], [COMMIT][native-commit].

### Один пример: получено до 130, принято до 120, воспроизведено до 100

Это условные границы WAL, не номера Raft entries. Рассмотрим обычный поток при действующем перехвате flush:

| Участок / действие | Что разрешено |
| --- | --- |
| WAL до 100 | Эта standby уже воспроизвела его |
| WAL от 100 до 120 | Принят Raft; его можно выдавать через описанный механизм по мере подготовки и продвижения разрешённой позиции |
| WAL от 120 до 130 | Непринятый suffix ledger этой реплики; её sender не выдаёт его локальной standby. Рабочие файлы primary уже могут содержать эти байты |
| Primary ждёт flush до 130 | В режиме `fsync` ожидание не должно успешно завершиться, пока нужный префикс не принят и не материализован |

**Третья граница остаётся у демона. Для standby она превращается в предел доступного потока, для primary — в условие завершения ожидания.** В native WAL PostgreSQL новое поле «принято кворумом» для этого не добавляется. [State][state], [sender][sender], [tracker][tracker].

### Почему режим `sync_rep` нужно рассматривать отдельно

В альтернативном режиме `sync_rep` flush разрешено закончить уже после локального добавления в Raft-журнал. Ожидание согласования переносится в путь синхронного подтверждения транзакции: на primary остаётся отдельное ожидание COMMIT. **Обычные страницы здесь уже могут уйти на диск до кворума.** Поэтому этот вариант не даёт того же ограничения записи страниц, что перехваченный flush в режиме `fsync`; его поведение при отмене и восстановлении разобрано отдельно. [Tracker][tracker], [native buffer flush][native-buf], [четыре режима](#6-четыре-сочетания-capture--commit-wait).

### От концептуальной модели к коду

**Барьер находится во внешнем `RaftServer`, а PostgreSQL подчиняется ему через два разных интерфейса.**

- **Standby:** большинство ACK → `commit_idx_` → упорядоченный `apply_entries` → запись WAL-байтов в `raft/wal` → `Node::on_applied` → ограничение локального sender → штатные walreceiver/recovery PostgreSQL. Непринятый ledger suffix по этому каналу не выдаётся. [Commit/apply][commit], [Node][node-apply], [sender][sender].
- **Primary, `commit_wait=fsync`:** `FlushOp` получает Raft index; callback этой записи выполняется после её commit и Raft apply и завершает ожидающий WAL flush PostgreSQL. Это разрешение завершить flush, а не разрешение начать SQL. [Tracker][tracker], [FUSE fsync][fuse-segment], [hooks][hook].
- **Primary, `commit_wait=sync_rep`:** flush возвращается после локального append; согласованный WAL progress позже освобождает native SyncRep через `SyncAcker` в FUSE-режиме либо специальный commit hook. В этом режиме WAL-before-data уже не означает consensus-before-data. [Tracker][tracker], [SyncAcker][acker], [patch][patch].

**Raft apply здесь — материализация WAL и продвижение состояния внешнего демона. Это не PostgreSQL redo.** И сетевой барьер sender не ограничивает автоматически WAL, найденный recovery в локальном `pg_wal`, backup или архиве. Эти пути требуют отдельной проверки. [Apply][commit], [native recovery][native-recovery].

<a id="replication-mechanism"></a>

### Репликация: четыре участка и их подтверждения

[Схема машин, процессов и локального подключения standby](project-overview.ru.md#local-standby-source) показывает, почему источником WAL для PG standby является её собственный демон.

```text
PG primary → FUSE / WAL hooks → ledger лидера
          → собственные Raft RPC → ledger каждого follower
          → commit / Raft apply → raft/wal → локальный C++ sender
          → штатный PG walreceiver → pg_wal → startup / redo

Только FUSE + sync_rep, отдельный локальный канал:
native PG walsender → SyncAcker → feedback в PG → освобождение SyncRep wait
```

| Участок | Компоненты и интерфейс | Что подтверждается / чего не ждут |
| --- | --- | --- |
| **Получение WAL от primary** | FUSE: файловые write/fsync → `WalFuseOps`. Hooks: патч `XLogWrite` → C-модуль → Unix-запросы `W/F`; WAL-байты демон читает из mmap локального файла | Обычный write/ответ `W` не означает Raft commit. Ожидание flush задаёт `commit_wait`. [Capture][fuse], [module][hook], [hook server][hook-server] |
| **Передача между машинами** | `RaftPeerConnection`: собственные RPC AppendEntries по TCP с ledger records, содержащими операции и WAL payload; принимающий `RaftServer` записывает ledger | ACK — принятый matching index; disk sync зависит от `follower_sync`. Большинство с условием текущего term определяет commit. Ни native walsender другого PG, ни replay его standby для этого не нужны. [Send][peer-send], [TCP][tcp-server], [ACK][follower-ack], [commit][commit] |
| **Доставка в локальную standby** | `WalSenderServer/WalSender` внутри демона: Unix socket, PG physical replication protocol, XLogData → штатный walreceiver; startup выполняет redo | Sender выдаёт разрешённый диапазон из `raft/wal`. PG сообщает write/flush/replay; этот feedback не является голосом Raft. Replay догоняет асинхронно относительно Raft commit; promotion отдельно ждёт reported flush. [Server][sender-server], [limit][sender], [config][node-config], [promotion][node-promote], [native receiver][native-receiver] |
| **Ожидание транзакции на primary** | `fsync`: callback записи Raft завершает FUSE future или ответ `F`. FUSE + `sync_rep`: native PG walsender → `SyncAcker` → штатная очередь SyncRep. Hooks + `sync_rep`: `sync_rep_wait_hook` → `C` → `async_commit` | Отдельный механизм освобождения ожидания; не доставка WAL удалённой PG-реплике. Raft callback выполняется после apply. Native feedback снимает backend с очереди через `SyncRepReleaseWaiters`. [Tracker][tracker], [acker][acker], [patch][patch], [native reply][native-reply], [native wake][native-wake] |

**Ответ «штатная PG-репликация не используется» неверен для всего решения.** Штатная физическая приёмная сторона используется локально во всех четырёх режимах; штатная синхронная репликация дополнительно участвует в FUSE + `sync_rep`. При этом межузловой канал — собственный Raft, логическая репликация в описанном пути отсутствует, а имя `WalSender` у C++-компонента не делает его процессом walsender PostgreSQL.

`SyncAcker` действительно получает дополнительный локальный PG WAL stream, но не переносит его в другие узлы. Он сообщает минимум из полученного по этому stream и Raft-applied `wal_end` как write/flush/apply; реального PG redo он не выполняет. Поэтому даже `remote_apply` здесь не означает replay на другой PG-ноде. В hooks + `sync_rep` native очередь заменена запросом `C`, доступным лишь при `SyncRepRequested()`; `local/off` обходят его. [Acker][acker], [Node callback][node-apply], [patch][patch], [native gate][native-syncrep-macro].

## 2. Позиции: что именно движется

Raft indexes — номера записей, границы включительны: `applied_idx ≤ commit_idx ≤ ledger.last_index`. `commit_idx` — локальное знание узла; followers узнают об общем принятом префиксе с задержкой. WAL LSN обозначает адрес байта; диапазоны записи имеют вид `[offset, offset + size)`, позиция конца — следующий байт. Raft term, PG timeline и LSN не взаимозаменяемы. [Raft state][state], [Raft commit][commit], [WAL commands][commands].

| Позиция / состояние | Владелец и условие продвижения | Что из этого не следует |
| --- | --- | --- |
| Конец ledger, `(index, term)` | `Ledger::append/append_records`: добавлены проверяемые records с копией payload | Commit, fsync большинства, PG replay |
| `Ledger::durable_idx`, `synced_idx` | Локальный ledger; смысл зависит от `leader_sync`, `follower_sync`, `no_sync` | Слово `durable` само по себе не доказывает disk sync |
| `commit_idx_` | Лидер: большинство match indexes + запись текущего term; follower: `min(leaderCommit, matchedLast)` | Что каждый follower уже узнал границу или сделал PG redo |
| `state_.log_idx`, `applied_idx_` | `apply_entries`: WAL записан в производный каталог, state обновлён | Что эти файлы уже fsynced либо PostgreSQL применил WAL |
| `state.wal_end` | Максимальный `(timeline, segment LSN + offset + size)` применённых Write/Flush payloads | Конец полного PG record, SQL commit или непрерывность диапазона без дополнительных условий |
| `state.flushed_lsn` | Максимальный PG flush position, перенесённый **применённой Raft entry** | Равенство `wal_end` или собственный Raft index |
| PG primary: insert / write / flush | WAL buffers; `XLogWrite`; `XLogFlush` и его настройки / перехват | В `sync_rep` PG flush ещё не означает Raft commit |
| PG standby: write / flush / replay | Walreceiver записывает / сообщает flush; recovery применяет records | Receipt, flush и replay — разные события |
| SQL COMMIT / MVCC / client reply | Commit record, transaction status, выход из ProcArray, завершение протокольной команды | Наличие commit-record bytes не равно видимости; потерянный ответ не означает rollback |

Основание таблицы: [Ledger write][ledger-write], [sync][ledger-sync], [ACK][follower-ack], [commit/apply][commit], [RaftState::apply][state], [poll][poll], [PG transaction commit][native-commit], [walreceiver][native-receiver].

### Как Raft index связывается с WAL

`WalCommand` несёт segment identity и `WriteOp`/`FlushOp` с диапазоном байтов; `TimelineOp` несёт history; no-op/tick и перенос `flushed_lsn` могут вообще не иметь WAL payload. Tracker объединяет pending ranges и добавляет их при достижении `write_op_bytes` либо при flush. Копия payload попадает в ledger до возврата `exec`. Поэтому **одна Raft entry не равна одной SQL-транзакции или одному PG WAL record**. [Commands][commands], [exec][exec], [tracker][tracker].

FUSE разбирает заголовки страниц и длины records, допускает части records, повторно публикует изменённые уже просмотренные участки; CRC PG record при этом не проверяет. Hook передаёт координаты нового valid range после native write; демон читает байты из `pg/pg_wal` через mmap. [FUSE parser/write][fuse-parser], [hook patch][patch], [hook receiver][hook-server].

`wal_end` может быть впереди опрошенного `flushed_lsn`: primary уже завершил согласованный flush, но SQL poll ещё не перенёс новый PG flush LSN отдельной Raft entry. В `sync_rep` poll, наоборот, видит local flush до согласования; его metadata entry тоже должна пройти Raft commit. `RaftState::apply` берёт максимум, **не проверяет полноту покрытия байтов и не обрезает `flushed_lsn` по `wal_end`**. Корректность соответствия зависит от полного capture и порядка WAL operations; одним значением максимума она не доказана. [Poll][poll], [tracker carry][tracker-carry], [state][state].

### Три представления журнала

- **До записи в ledger:** tracker хранит pending-диапазоны в памяти, а сами байты уже находятся в mmap/backing-файле primary. Это ещё не отдельная запись Raft и не гарантированно устойчивое хранение. `exec` копирует выбранные байты в ledger record до возврата. [Tracker][tracker], [mapping][mapping], [exec][exec].
- **После append, до commit:** непринятый suffix уже записан в ledger-файл, но наличие записи в файловом кеше не равно disk sync. По умолчанию оба sync-флага выключены; ожидание завершённого flush в PG нельзя автоматически читать как fsync большинства дисков. Рабочий `pg_wal` primary также может содержать этот хвост. [Ledger write][ledger-write], [settings][durability].

Следовательно, «буфер согласования снаружи» — не только очередь в оперативной памяти и не единственное место существования WAL-байтов. Различаем:

- `raft/ledger`: authoritative Raft records — index/term, операция и собственная копия WAL payload.
- `raft/wal`: читаемая PG-сегментами проекция применённых records; старый bootstrap/backup prefix также может быть загружен из backup.
- `pg/pg_wal`: рабочие native WAL-файлы PostgreSQL; на primary могут содержать speculative suffix, на standby наполняются walreceiver.

Это не три независимых решения о commit. Raft согласует ledger; материализация и PG replay — следующие этапы. Новое поле term в каждый PG WAL record не добавляется. [Exec][exec], [материализация][wal-materialize], [каталоги][node-dirs], [restore][restore].

## 3. Из ACK — в Raft commit

1. `exec` проверяет лидерство, добавляет entry **с term данной leadership**, копирует WAL и регистрирует handler; затем инициирует AppendEntries. Это ещё не успех для PG flush. [Exec][exec].
2. Follower проверяет term, predecessor и records (CRC, indexes, terms, цепочку). Конфликтующий непринятый suffix заменяется; путь запрещает append поверх известного committed prefix. Затем возвращается `success=true, idx=matchedLast`. При `follower_sync=true` до ACK выполнена синхронная запись, а при недостаточном `synced_idx` — дополнительный `Ledger::sync`. ACK **не ждёт Raft apply или PG redo**. [ACK][follower-ack], [append/truncate][ledger-append].
3. Лидер обновляет match index ответившего участника и свой index по `ledger.durable_idx()`. `MatchIndexes::commit_index` выбирает index, достигнутый минимум `floor(N/2)+1` узлами. Достаточно большинства; ждать все PG standby не требуется. [Quorum][match], [выбор index][match-algo], [update_match_index][commit].
4. Продвинуть commit подсчётом копий можно только до entry с `term == leadership_term`. При выборах добавляется no-op нового term; принятие этой entry закрепляет весь предыдущий префикс. До подтверждения конца ledger проект остаётся candidate с полученными голосами, затем объявляет full leadership. Это конкретная реализация правила §5.4.2. [No-op][election], [commit][commit], [leadership completion][full-leader].
5. `apply_entries` проходит принятый префикс по порядку, выполняет `pwrite` в `raft/wal`, обновляет state/history, вызывает observer, затем handler записи. Follower запускает apply из periodic loop, отдельно от отправки ACK. [Apply][commit], [материализация pwrite][wal-materialize], [periodic][periodic].

### Приём в ОС и устойчивый ACK — разные режимы

| Настройка | Значение для counted copy |
| --- | --- |
| `leader_sync=false` | Leader-side `durable_idx` продвигается при записи records без обязательного sync; имя поля здесь сильнее реальной гарантии |
| `leader_sync=true` | Своя копия учитывается после sync; durable callback повторяет вычисление commit |
| `follower_sync=false` | Успешный ACK не требует sync этих records |
| `follower_sync=true` | До ACK требуется синхронизация ledger до подтверждаемого index |
| `no_sync=true` | Тестовый режим; sync и часть устойчивых metadata операций отключены |

В production config оба sync-флага **по умолчанию false**; background sync примерно раз в секунду не превращает ранний ACK в доказанный stable-storage ACK. Для требований Raft Figure 2 к сохранению log до RPC response нужны оба флага на всех соответствующих участниках и исправное хранилище; это необходимое условие, не достаточное доказательство всей интеграции. Сохранение term/vote отдельно выполняется через checked file, fsync, rename и sync каталога, если `no_sync` выключен. [Defaults][durability], [write accounting][ledger-write], [sync loop][ledger-sync], [term/vote][termfile].

Ошибка записи/sync устанавливает sticky error ledger. Обёртка `RaftServer::value` при такой ошибке вызывает abort; успешный ACK не формируется. Фоновая ошибка sync прекращает дальнейшие успешные записи, но уже отправленные ACK задним числом не исправляет. Abort демона также не равен выполненному `Node::on_stepped_down`: отказ всего процесса требует отдельного fencing-теста. [Ledger errors][ledger-errors], [fatal path][fatal], [process spawn][process].

## 4. Standby: где именно удерживается WAL

| Переход | Состояние / разрешение | Что удерживает продвижение; ошибка |
| --- | --- | --- |
| Raft ingress → ledger | AppendEntries, проверенный predecessor и payload | Нет match — отказ; IO failure — abort, без success ACK |
| Ledger → committed prefix | Follower узнаёт `leaderCommit`, ограниченный matchedLast | Непринятый suffix остаётся в ledger, не материализуется этим apply-путём |
| Commit → `raft/wal` | Periodic `apply_entries`, `idx ≤ commit_idx` | `pwrite` предшествует observer; ошибка IO не позволяет штатно продвинуть sender |
| Applied state → Node | `on_applied(state)` | `committed_ = state.flushed_lsn`; это не сырой конец ledger |
| Node → локальный sender | `advance(committed_)` | `send_wal` ограничивает чтение `min(committed_limit, timelineEnd)`; неизвестная history не даёт продвинуться; отсутствующий файл останавливает выдачу |
| Sender → PG walreceiver | Native physical replication protocol, локальный Unix socket | Читается `raft/wal`, а не первичный speculative `pg/pg_wal` |
| Walreceiver → recovery | Native write/flush, wakeup, затем чтение records | Потоковый recovery ждёт native flushedUpto; PG применяет только полные допустимые records. Это уже PG replay, не Raft apply |

Цепочка установлена по [ACK][follower-ack], [apply][commit], [Node/sender wiring][node-start], [Node callback][node-apply], [sender limit][sender], [native receiver][native-receiver], [stream recovery][native-stream], [CRC полного record][native-reader], [redo и replay position][native-redo]. На обычном streaming-пути replay остаётся позади разрешённого sender range. Перед promotion есть специальное продвижение до **применённого `wal_end`**, чтобы убрать задержку SQL poll; это всё ещё Raft-applied prefix. [Promotion][node-promote].

**Синхронизация PG WAL различается:** специализированный FUSE follower fsync заканчивается без local msync/fsync. В hooks-режиме native walreceiver вызывает `issue_xlog_fsync` непосредственно, минуя primary-only patch в `XLogWrite`; при штатном fdatasync его локальная запись действительно синхронизируется. Нельзя переносить описание primary hook flush на standby. [Tracker][tracker], [walreceiver][native-receiver], [native fsync][native-issue-sync], [patch][patch].

**Три разных роли:** `WalSenderServer` демона выдаёт согласованный WAL локальной standby. Native PG walsender primary обслуживает `SyncAcker`. Сам `SyncAcker` — синтетический получатель native replication stream: сообщает `min(Raft-applied wal_end, received-from-native-walsender)` как write/flush/**apply**. Этот feedback не означает реальный redo другой PG-ноды; `remote_apply` здесь не даёт обычной гарантии «удалённая PG уже воспроизвела транзакцию». [Wiring][node-start], [acker][acker], [acker creation][node-promote-end].

Native завершение FUSE/sync_rep wait прослеживается до backend: `ProcessStandbyReplyMessage` читает write/flush/apply feedback и вызывает `SyncRepReleaseWaiters`; та обновляет разрешённые LSN, а `SyncRepWakeQueue` снимает backend с очереди при `waitLSN ≤ confirmedLSN`, выставляет `SYNC_REP_WAIT_COMPLETE` и будит latch. Именно это связывает синтетический ACK с возвратом `SyncRepWaitForLSN`, а не только с записью статистики. [Walsender caller][native-reply], [release][native-release], [wake][native-wake].

### Пути, которые sender не контролирует

- **Локальный `pg_wal`:** recovery умеет читать его без обращения к sender. В FUSE-режиме это backing `pg/pg_wal`; в hook-режиме `data/pg_wal` — ссылка туда. На primary там могут быть ещё не согласованные байты. [Attach][attach], [native source selection][native-recovery].
- **Restart/rejoin:** node ставит `restart_after_crash=off`, чтобы PG не начал самостоятельный crash restart по speculative WAL. До управляемого restart выполняется rebuild; после unclean завершения его запускает persistent `running` marker. Чистое завершение удаляет marker. Это supervisor-механизм, а не фильтр внутри native redo. [Config][node-config], [start][node-start-repair], [rejoin][node-rejoin], [shutdown][shutdown].
- **Backup:** restore наполняет PGDATA и `pg/pg_wal`; отсутствующие segment/history files также могут попасть в `raft/wal` из backup. Поэтому утверждение «каждый байт `raft/wal` создан только apply_entries» неверно для bootstrap/restore. Общая история backup — дополнительное основание доверия. Первоначальный backup создаёт временный primary, следующие — рабочая standby через native backup и verify. [Bootstrap][bootstrap], [restore][restore], [backup production][backup].
- **Archive/внешние источники:** native recovery поддерживает archive/local/stream. `write_standby_config` задаёт local primary_conninfo/latest timeline, но не удаляет все альтернативные recovery settings из восстановленных конфигов; bootstrap принимает `config.pg_config`. Для внешнего `restore_command`, ручного копирования WAL и обхода node supervisor доказанный барьер отсутствует. Нужен контракт: разрешать только WAL из той же согласованной истории. [Config][node-config], [bootstrap][bootstrap], [native recovery][native-recovery].

## 5. Primary: что ограничено, а что уже произошло

Native chain для обычного WAL-logged commit PostgreSQL 18.7:

```text
SQL меняет shared pages и генерирует WAL
→ commit record → XLogFlush(commitEnd)
→ transaction status committed
→ SyncRepWaitForLSN(commitEnd)
→ ProcArrayEndTransaction → завершение команды / ответ клиенту
```

Heap insert действительно меняет страницу и делает её dirty до записи WAL record; primary не ждёт consensus перед выполнением SQL. При обычном sync commit `RecordTransactionCommit` вызывает flush до `TransactionIdCommitTree`, а SyncRep — после него, но до удаления XID из ProcArray. Поэтому нормальное ожидание SyncRep ещё скрывает строку от **нового обычного snapshot primary**, хотя transaction status уже committed. Это не физический rollback и не защита всех special visibility paths. [Heap insert][native-heap], [commit caller][native-commit], [ProcArray cleanup][native-procarray].

<a id="commit-record-before-quorum"></a>

### COMMIT record может существовать до кворума

**В обоих режимах (`fsync` и `sync_rep`) запись PostgreSQL `COMMIT` может появиться в рабочем WAL primary до принятия этого WAL кворумом Raft.** `RecordTransactionCommit` сначала вызывает `XactLogCommitRecord`, который вставляет запись через `XLogInsert`, и лишь затем вызывает `XLogFlush`. Перехват flush задерживает его завершение, а не создание COMMIT record. [Создание записи][native-commit-insert], [XLogInsert][native-commit-record], [flush и дальнейшие ожидания][native-commit], [перехват][tracker].

Это три разных события: **COMMIT record создан → содержащий его префикс принят Raft → клиент получил успешный ответ COMMIT**. Последний переход предполагает действующие ожидания и подходящие настройки PG; наличие записи само по себе не доказывает ни Raft commit, ни отправку ответа клиенту.

Сначала запись появляется в WAL buffers; при WAL write её байты попадают в рабочий WAL-файл ещё до успешного завершения перехваченного flush. Наличие байтов в файле не означает их устойчивого сохранения. В `fsync`-режиме соответствующее ожидание остаётся незавершённым до Raft commit/apply. В `sync_rep` flush может вернуться и `pg_xact` обновиться до кворума, пока отдельное ожидание COMMIT ещё продолжается. [Native order][native-commit], [tracker][tracker], [ProcArray][native-procarray].

**Следствие для failover:** рабочий `pg_wal` прежнего primary может содержать PG COMMIT record отвергнутой Raft-истории. Поэтому перед возвратом в standby Dirac подготавливает рабочий WAL через rebuild из согласованного `raft/wal`, заменяя/удаляя отвергнутые части; нечистый старт также учитывает marker `running`. Самостоятельный crash restart PG отключён через `restart_after_crash=off`. Это исправление журнала, **не доказательство исправления уже изменённых страниц PGDATA**; последняя обязанность, особенно в `sync_rep`, остаётся открытой. [Config][node-config], [unclean startup][node-start-repair], [rejoin][node-rejoin], [rebuild][rebuild], [границы repair](#8-смена-лидера-restart-и-физическое-состояние).

| Действие PG | `commit_wait=fsync`, когда flush действительно перехвачен | `commit_wait=sync_rep` |
| --- | --- | --- |
| Изменение shared pages | До кворума разрешено | До кворума разрешено |
| Наличие COMMIT record в рабочем WAL | Возможно до кворума; завершение flush ещё удерживается | Возможно до кворума; flush уже может завершиться |
| Запись ordinary permanent buffer | `FlushBuffer → XLogFlush(pageLSN)` удерживает её за Raft flush-барьером | Local flush уже может завершиться; запись страницы до кворума разрешена |
| Завершение WAL flush | После commit + apply соответствующей Raft entry | После локального append, до кворума |
| Обычная MVCC-видимость primary | Нормальный synchronous commit не проходит flush до кворума | Нормальный commit остаётся в ProcArray до освобождения SyncRep/custom hook; есть настройки и native cancel bypass |
| Ответ об успешном SQL commit | Следует после соответствующего ожидания при подходящих настройках | Следует после отдельного commit wait, если оно не обойдено |

Связь с записью страницы установлена для [FlushBuffer][native-buf]: `XLogFlush` предшествует `smgrwrite`. Статическая перепроверка дополнительно проследила CLOG/SLRU, checkpoint, physical truncate, создание/удаление storage и все три 2PC caller. У bulk/new-storage paths есть прямой `smgrextend/smgrwrite` после вставки FPI без обязательного предшествующего `XLogFlush`: общего запрета на запись любых PGDATA bytes до кворума из FlushBuffer не следует. Это само по себе не доказывает видимое расхождение: важны lifecycle нового storage, каталоги и cleanup. Подробные цепочки и исходники — [PG paths](source-verification.ru.md#pg-paths). Unlogged/temp и внешние эффекты SQL не получают общей гарантии этого WAL transport. `DataRow`, например `RETURNING`, не равна подтверждению COMMIT.

**Смысл адаптации:** Raft state machine здесь поддерживает согласованный WAL, а primary PG выступает его производителем со speculative состоянием. Само изменение страницы в памяти до quorum не доказывает нарушение Raft; требуется доказать, что несогласованный результат нельзя подтвердить/сделать доступным вопреки контракту и что после смены истории PGDATA можно восстановить. В fsync-режиме проект использует native WAL-before-data для ограничения обычных page writes; в sync_rep сохраняется только отдельное ожидание commit, поэтому обязанность repair существенно сильнее.

<a id="four-modes"></a>

## 6. Четыре сочетания capture / commit wait

**В Dirac это две независимые настройки, а не четыре разных протокола репликации.** `wal_capture=fuse|hook` определяет, как демон получает WAL primary; `commit_wait=fsync|sync_rep` — в какой точке primary ждёт Raft. По умолчанию выбраны `fuse` и `fsync`. Ниже — пояснение ролей и режимов, уточнённое 2026-12-21 по той же ревизии. [Config][capture-config], [tracker][tracker].

### PG standby: штатный получатель, локальный поставщик WAL

Во всех четырёх режимах локальный PostgreSQL на follower — **настоящая физическая standby**: `Node::write_standby_config` создаёт `standby.signal` и задаёт `primary_conninfo` с Unix socket собственного `WalSenderServer`. Штатный walreceiver PG инициирует подключение к демону, получает и сохраняет WAL; процесс startup/recovery выполняет redo. Серверную сторону PG replication protocol реализует C++-демон, а не walsender удалённого PG primary. [Конфигурация][node-config], [server][sender-server], [sender][sender], [native receiver][native-receiver].

```text
Между машинами:   демон лидера ── собственный Raft ──► демон follower
                                                           │
Внутри follower:                 raft/wal → C++ replication server
                                                           │ PG physical stream
                                                           ▼
                                      PG walreceiver → pg_wal → redo
```

Схема показывает направление данных; walreceiver подключается к локальному server, поток идёт обратно. Это **штатная физическая приёмная сторона PG**, а слово «синтетическая» ниже относится к другому компоненту — `SyncAcker` на primary. Выдача WAL локальной standby ограничена состоянием, применённым внешним Raft; её replay не является условием межузлового Raft ACK. [Node apply][node-apply], [граница sender](#4-standby-где-именно-удерживается-wal).

### PG primary: четыре способа включить ожидание

| Режим | Как primary ждёт Raft | Нужен ли штатный PG walsender для этого ожидания |
| --- | --- | --- |
| **FUSE + `fsync`** | Перехваченный файловый fsync не завершается до Raft commit/apply соответствующей операции | Нет; ожидание встроено в FUSE I/O |
| **FUSE + `sync_rep`** | Flush возвращается после локального append; COMMIT ждёт штатный SyncRep и feedback синтетического `SyncAcker` | **Да; walsender обслуживает локальный `SyncAcker`** |
| **WAL hooks + `fsync`** | Патченный `wal_flush_hook` отправляет запрос `F`; ответ демона задерживает завершение flush до Raft commit/apply | Нет; ожидание встроено в WAL flush hook |
| **WAL hooks + `sync_rep`** | Flush подтверждает append; патченный `sync_rep_wait_hook` отправляет запрос `C` и ждёт нужный Raft progress | Нет; custom hook заменяет штатное ожидание SyncRep |

Таблица относится к **ожиданию кворума на primary**: она не утверждает отсутствия PG walsender для иных задач, например `pg_basebackup`. В hooks-режиме нужен патч PG и модуль `pg_raft_wal`; это не штатный extension-only путь. Для `sync_rep` действуют условия `SyncRepRequested()` и ограничения настроек, перечисленные ниже. [Tracker][tracker], [module][hook], [patch][patch], [backup][mode-backup].

<a id="synthetic-standby"></a>

### FUSE + sync_rep: как работает синтетическая standby

1. **Настройка:** только при `sync_rep_ && !hook_mode()` Node задаёт `synchronous_standby_names = 'pg_raft'` и перед открытием клиентского трафика запускает локальный `SyncAcker`. [Config][node-config], [создание][node-promote-end].
2. **Подключение:** `SyncAcker` входит в PG primary по TCP loopback как physical replication client с `application_name=pg_raft`, выполняет `IDENTIFY_SYSTEM` и `START_REPLICATION PHYSICAL`. На стороне PG это настоящий штатный walsender; его поток идёт в демон той же машины. [Startup][acker].
3. **Данные:** `SyncAcker` читает и отбрасывает WAL payload. В межузловой Raft эти байты из него не передаются: основной capture по-прежнему выполняет FUSE. `SyncAcker` не хранит вторую PGDATA и не выполняет redo. [Read loop][acker], [capture][fuse].
4. **Подтверждение:** `Node::on_applied` передаёт `state.wal_end.lsn` в `ack()`. `SyncAcker` сообщает минимум этой границы и своего `received_` как write/flush/**apply** feedback. Native walsender обрабатывает ответ, а SyncRep освобождает подходящие backend waits. Поэтому синтетический `apply` здесь означает Raft progress, не replay другой PG-ноды. [Callback][node-apply], [feedback][acker], [native reply][native-reply], [release][native-release], [wake][native-wake].

```text
PG primary / native walsender ── WAL ──► локальный SyncAcker
                                                 │
                    Raft apply ──► ack(wal_end) ──┤
                                                 ▼
PG SyncRep wait ◄── native walsender ◄── feedback min(wal_end, received_)
```

Таким образом, **доставка данных между машинами и освобождение COMMIT — разные каналы**. Первый использует Raft; второй в этом режиме использует реальное PG replication connection с синтетическим получателем. `WalSenderServer` демона выдаёт WAL своей PG standby, а `SyncAcker` получает WAL от своего PG primary: это разные компоненты и противоположные роли.

**Роль PG primary возникает после promotion и не требует наличия синхронной standby.** `SyncAcker` нужен выбранному способу ожидания. В hooks + `sync_rep` демон ожидается напрямую через запрос `C`: патч вызывает hook до штатной проверки наличия `synchronous_standby_names`, если выполняется `SyncRepRequested()`. Поэтому наличие слова `sync_rep` в настройке проекта не означает обязательного запуска walsender/SyncAcker во всех режимах. [Promotion][node-promote], [acker condition][node-promote-end], [patched wait][patch], [native gate][native-syncrep-macro].

### Трассировка ожиданий и поведение при отказах

| Режим | Точка ожидания и кто завершает | Состояние на успешном освобождении | Отказ / отмена / роль |
| --- | --- | --- | --- |
| **FUSE + fsync** | `op_fsync → WalFuseSegment::fsync → tracker.async_fsync`; `future` ждёт handler Raft | FlushOp committed и применён демоном; WAL materialized, PG redo не требуется | Non-leader/fenced → ошибка fsync; native WAL sync failure ведёт к PANIC. Поведение всех сигналов/FUSE interrupt не проверено |
| **FUSE + sync_rep** | FUSE flush заканчивается после append; SQL ждёт native SyncRep. `on_applied → SyncAcker → native walsender feedback` освобождает wait | Reported LSN покрыт Raft-applied WAL и получен SyncAcker по native stream; это synthetic feedback | Native cancel/terminate может закончить ожидание до кворума. Stepdown останавливает acker и убивает PG |
| **Hooks + fsync** | Patch вызывает `wal_flush_hook → F request → async_fsync`; ответ демона освобождает блокирующий recv | Та же commit/apply entry; hook возвращает true, native local fsync пропускается | Ошибка/отрицательный ответ → PANIC; `F` не повторяется вслепую. Проверенный cancel не освобождает socket wait |
| **Hooks + sync_rep** | F подтверждает append; `SyncRepWaitForLSN → C request → async_commit(commitEnd)` ждёт committed_end | Успешный callback Write/FlushOp покрыл LSN; не ожидание PG redo | Смена tracker epoch сбрасывает waits с no-consensus → PANIC. Проверенный cancel не освобождает C; `local/off` не вызывают C |

Основание: [FUSE handlers][fuse], [FUSE wait][fuse-segment], [tracker][tracker], [epoch / commit waits][tracker-carry], [acker][acker], [module][hook], [Unix server][hook-server], [PG patch][patch], [native cancel][native-cancel]. При отсутствии кворума wait может длиться неопределённо: это не сигнал успеха и не обещание bounded availability.

### Настройки и достижимость перехвата

- **Штатная конфигурация проекта:** `fdatasync`, `wal_recycle=off`, `wal_init_zero=off`, `fsync=on`, `synchronous_commit=on`. `PgInstance::write_config` позволяет override; session-level `synchronous_commit` также меняет контракт. [Defaults/merge][pg-defaults].
- **`synchronous_commit=off`:** per-transaction flush/SyncRep может быть пропущен; ранний SQL reply нельзя считать Raft ACK. **`local`:** сохраняет local flush, но не включает SyncRep/custom C. Следовательно, `local` не убирает fsync-барьер в fsync-режиме, но обходит отдельный commit wait в `sync_rep`. Macro требует также `max_wal_senders>0`. [Native commit][native-commit], [SyncRepRequested][native-syncrep-macro].
- **FUSE + `fsync=off`:** native sync syscall может не достигнуть FUSE; гарантии fsync-режима больше не следуют из кода. **FUSE + `open_sync/open_datasync`:** PG полагается на flags при open/write вместо явного sync. `WalFuseOps::op_open` ставит `direct_io=1`, backing mapping открывается обычным `O_RDWR`, а write не ожидает кворума. На проверенном Linux mount записи `O_SYNC/O_DSYNC` не вызывали tracker fsync. Эти методы нельзя считать эквивалентной заменой `fdatasync` для барьера. [Native sync][native-sync], [open flags][native-open], [FUSE][fuse], [mapping][mapping]; выполненная проверка — §9.
- **Hooks:** patch вызывает flush hook **перед** выбором/пропуском native sync method. Поэтому F request достигается и при `open_datasync`; это проверено. Из этого не следует поддержка любой небезопасной комбинации GUC, crash durability или async commit. [Patch][patch], [module][hook].
- **FUSE `op_flush` не fsync:** для специализированного WAL handle он возвращает 0. `op_create` унаследован от passthrough и не создаёт специализированный handle. Но нормальный `XLogFileInitInternal` PG18.7 создаёт `xlogtemp`, закрывает, устанавливает и затем **заново открывает окончательное имя**: именно этот open подключает capture. Rename открытого passthrough handle сам по себе его не переклассифицирует; rename `.history` отдельно публикует TimelineOp. [FUSE handlers][fuse], [create][create], [rename][rename], [native initialization/reopen][native-init].

## 7. Диаграмма барьера

```mermaid
sequenceDiagram
    participant PG as PostgreSQL primary
    participant T as Capture / NodeWalTracker
    participant A as SyncAcker (FUSE + sync_rep)
    participant R as RaftServer leader
    participant F as Raft followers
    participant S as Local sender on follower
    participant ST as PostgreSQL standby
    PG->>PG: SQL modifies pages, generates WAL
    PG->>T: write ranges, flush request
    T->>R: append WriteOp / FlushOp + payload
    R->>F: AppendEntries
    F-->>R: matched index (disk sync only if configured)
    R->>R: majority + current term => commit_idx
    R->>R: ordered apply => raft/wal + state
    alt commit_wait = fsync
        R-->>T: entry handler succeeds after apply
        T-->>PG: complete WAL flush
    else hooks + sync_rep
        Note over PG,T: local flush returned, PG waits on C(commitEnd)
        R-->>T: entry handler advances committed_end
        T-->>PG: C response releases the commit wait
    else FUSE + sync_rep
        Note over PG,A: local flush returned, PG waits in native SyncRep
        R-->>A: Node.on_applied calls ack(wal_end)
        Note over PG,A: Acker also receives the native PG WAL stream
        A-->>PG: bounded feedback to native walsender releases SyncRep
    end
    Note over R,F: later RPC conveys leaderCommit
    F->>F: commit => apply => raft/wal
    F->>S: on_applied advances state.flushed_lsn
    S->>ST: only permitted WAL bytes
    ST->>ST: native write / flush / redo
```

Это две независимые стороны одного согласования. Успешный ответ primary не требует, чтобы все PG standby уже сделали replay. В диаграмме опущены metadata-only poll entry, backup и локальные источники recovery; они разобраны выше.

## 8. Смена лидера, restart и физическое состояние

[Смена ролей PG с точки зрения конфигурации](architecture-analysis.ru.md#pg-role-transitions): callbacks/transition thread, штатное отключение walreceiver при promotion, `standby.signal`, локальный `primary_conninfo` и обязательный restart для возврата прежнего primary в standby. Ниже — связанные границы журнала и восстановления.

**Потеря роли:** higher term переводит Raft в follower; pending entry handlers получают not-leader. `Node::on_stepped_down` немедленно ставит tracker fenced, сбрасывает custom commit waits, отключает acker, посылает SIGSTOP postmaster и SIGKILL его детям / postmaster. Это локальное fencing при обработанном событии, не доказательство защиты от всех пауз процесса, daemon abort или прямых чтений старого primary. [Role transition][role], [Node fencing][fencing], [kill][kill].

**Promotion:** после нового current-term no-op и принятия конца ledger Node продвигает sender до applied `wal_end`; ждёт **reported standby flush**, не явного PG replay index. Затем устанавливает committed history, включает tracker leader, вызывает PG promote, ждёт выхода из recovery и принятия новой timeline. Перед serving пытается сделать `CHECKPOINT`; его ошибка **только логируется**. FUSE/sync_rep создаёт acker до `serving=true`. Новые соединения к sender первоначально получают `committed_` (=flushed_lsn), тогда как `advance_senders(wal_end)` обновляет существующие senders: reconnect в этом окне — отдельный availability-тест. [Full leader][full-leader], [promotion][node-promote], [promotion completion][node-promote-end], [sender registration][node-start].

**Restart Raft:** meta сохраняет checkpoint state, не каждый новый commit index. `checkpoint()` синхронизирует dirty materialized files, затем сохраняет state; compaction не удаляет нужные для повторного apply entries. `start()` устанавливает `commit_idx = applied_idx = saved state.log_idx`; более поздние ledger records не объявляются committed только из-за своего наличия. Новый leaderCommit либо current-term entry снова закрепляет и применяет хвост. Term/vote хранятся отдельно. [Checkpoint][checkpoint], [meta snapshot][metadata], [start][raft-start], [compaction][compaction].

**Restart PG:** rebuild заменяет существующие segment files копиями `raft/wal`, удаляет лишние suffix/history/hidden/temp files, сохраняет считающийся compacted старый WAL и восстанавливает prefix первого segment новой timeline из предков либо старой PG-копии. Это реконструкция WAL с предпосылками о доверенном прошлом, не undo страниц. Если нужный redo WAL утрачен либо обычный restart не удался, предусмотрен backup restore. `pg_rewind` в рассмотренном rejoin-пути не вызывается. [Rebuild][rebuild], [restart][node-rejoin], [fallback][demote].

**Незакрытая обязанность:** в `sync_rep` ordinary permanent pages могут уйти на диск до кворума, что подтверждено проверкой PG caller с задержанным C. Rebuild не восстанавливает heap/index/pg_xact/pg_control. Он не доказан как repair такого состояния; fallback restore при неуспешном старте не исправляет случай, когда PG запускается с незамеченным расхождением. Повреждение данных в полноценном Dirac failover пока не воспроизведено. Для fsync-режима обычный FlushBuffer даёт более сильную защиту, но все пути записи PGDATA не проаудированы. [Native buffer flush][native-buf], [tracker][tracker], [rebuild][rebuild], [fallback][demote].

**Snapshot/backup:** InstallSnapshot передаёт первый retained ledger file с header state, проверяет и sync-ит install file, сохраняет pending install meta, заменяет ledger и ставит `needs_backup`. Restart завершает незаконченный ledger install. Callback останавливает PG и инициирует отдельное восстановление physical backup; сам snapshot не содержит атомарный PGDATA image. `needs_backup` запрещает собственное выдвижение, а не получение/voting всех RPC. Restore заменяет содержимое прежнего PGDATA in place; `restored_backup` проверяет segment coverage, это не полный криптографический сертификат совпадения состояния на Raft index. [Install][install], [проверка install file][install-check], [callback/restore scheduling][install-callback], [ledger open][ledger-open], [restore][restore], [PGDATA restore][pg-restore], [coverage][restored], [candidate restriction][pre-vote].

**Ещё одна durability-граница:** checkpoint sync-ит новые WAL files, но в рассмотренном `wal_file → checkpoint` пути не найден обязательный sync каталога `raft/wal` перед устойчивой meta. Потеря directory entry после power loss при уже сохранённом applied checkpoint — выведенный fault-сценарий; успешный rematerialization test с удалением **и WAL, и meta** его не покрывает. Это не наблюдавшаяся потеря данных. [Creation][wal-file], [checkpoint][checkpoint], [rematerialize test][rematerialize-test].

### Статическая перепроверка: Figure 8 и границы восстановления

[Разбор (a)–(e)](source-verification.ru.md#figure8) разделяет завершившийся SQL-backend, сохранённый ledger suffix и перестроенный рабочий WAL. Старый запрос после restart не продолжает ожидание; entry может сохраниться и позднее быть принята либо заменена. Automatic no-op и full leadership удерживают managed PG promotion до фиксации записи текущего term. Это условное рассуждение, не выполненная Figure 8.

[Проверка recovery](source-verification.ru.md#recovery) устанавливает staged ledger install и отдельно — in-place PGDATA restore. Проверка backup при создании не равна повторной проверке при restore: численное покрытие segment LSN не удостоверяет system ID и timeline ancestry. Универсальное исправление изменённых страниц и durability всех прерываний остаются недоказанными.

## 9. Что выполнено и где кончается доказательство

Сборки и стенды находятся во внешнем research-cache; исходный pinned checkout не изменялся. PostgreSQL 18.7 tarball проверен по SHA256 `19c2dc7d8520e10532d082b43c36c4d2dcc6cd9e40506c6f598e7338f84bbde7`; native tag — `f5c41f6681c910b3f69951bf6fb97c6d74605d25`. В отдельной копии применены два проектных PG patch, собраны PG и оригинальный `pg_raft_wal`. Для C++ подготовлены проверенные проектными checksum Boost 1.90.0/cxxopts/toml, локальные FUSE/liburing packages; prefix/search paths изменены только в build-copy. GCC13 отклонил `#pragma once` при сборке PCH из-за `-Werror`; в build-copy убран только `-Werror`, implementation sources не исправлялись.

| Проверка | Выполненный результат | Граница |
| --- | --- | --- |
| Штатный `node_test::steady_state` | **Все четыре режима прошли**: три узла, запись через proxy, 800 строк до передачи лидерства и 1200 после, сходимость replay/row counts | Реальные PG18.7, FUSE или hooks; штатная передача роли, default ledger sync flags; не потеря питания / repair speculative pages. [Test][node-test] |
| Upstream component tests | **56 cases прошли**: ledger 23, rematerialization 1, tracker 7, rebuild 5, FUSE ops 20 | Ensemble tests используют `no_sync=true`; это не power-loss проверка |
| Дополнительный actual Raft + tracker probe | Без двух followers fsync wait не завершился; materialized segment не появился; закрытие leader вернуло ошибку. В sync_rep local flush завершился, отдельный commit wait остался заблокирован и завершился ошибкой при fencing | In-process Raft; без PostgreSQL; проверяется ожидание, не устойчивость диска |
| Настоящий FUSE mount | Existing WAL: `O_SYNC/O_DSYNC` write — 0 tracker fsync; explicit fsync — 1. Create окончательного имени — passthrough; temp-close-rename-reopen — capture | Actual FUSE/WalFuseOps с recording tracker; без Raft / SQL |
| Actual PG18.7 + оригинальный hook module | F удерживает видимость и cancel при fdatasync/open_datasync; C удерживает ordinary visibility/cancel; local/off обходят C; при задержанном C checkpoint записывает heap page | Управляемый Unix endpoint заменяет Raft; его OK — тестовое разрешение, не quorum |
| Native SyncRep того же PG без загруженного hook | Пока wait активен, строка скрыта; checkpoint записывает страницу; cancel отпускает wait, клиент получает warning, строка видна | Проверка используемой PG-механики, не Dirac failover |

Upstream тесты выполнены без правок implementation sources. Для FUSE использовался тот же PG build с неактивными hooks; отдельный stock PG binary в этой серии не собирался.

Воспроизводимые probes и краткие результаты: [experiments/commit-barrier](experiments/commit-barrier/README.ru.md). Логи сборок и полные test logs оставлены в cache; предусмотренные fault-сценарии ниже **не выдаются за выполненные**.

## 10. Условия применимости и следующие различающие проверки

Для дальнейшей проверки строгих гарантий исходная конфигурация — фиксированный состав, capture без пропусков, `commit_wait=fsync`, штатный `fdatasync`, `fsync=on`, synchronous commit, оба ledger sync-флага true, запуск/recovery только через node и доверенные backup/archive. Требование включить оба sync-флага следует из кода; четыре успешных node-smoke прогона использовали значения по умолчанию false и не подтверждают эту комбинацию. Ниже перечислены оставшиеся обязательства проверки.

| Приоритет | Различающий fault-сценарий | Что должен установить |
| --- | --- | --- |
| P0 | `sync_rep`: остановить quorum, записать heap/index/transaction status и checkpoint, потерять leader, вернуть старый primary через штатный rejoin | Не только замена WAL: проверка PGDATA, строк, индексов, pg_xact и control; доказать repair либо необходимость полного restore |
| P0 | Stable flags false/true; power loss подтверждавшего большинства после клиентского ACK | Устойчивость ledger и term/vote; process kill недостаточен |
| P0 | Power loss между созданием materialized WAL, checkpoint и meta; сохранить meta, потерять новый directory entry | Достаточность checkpoint/rematerialization и directory persistence |
| P1 | FUSE: buffer pressure, ротация/recycling, вся матрица fsync/wal_sync_method, DDL/SLRU/2PC | Полнота capture и всех native flush/page-write callers; primitive probes не заменяют полный SQL fault test |
| P1 | Pause/abort только демона, потеря сети, прямые PG-клиенты и старые соединения; cancel/terminate в каждом wait | Fencing и видимость при реальном отказе, а не только вызове role callback |
| P1 | Crash в каждом шаге InstallSnapshot/PGDATA restore; удалённый или несогласованный backup/archive WAL | Совместимость physical state, retained ledger, timeline и restart metadata |
| P2 | Sender reconnect между wal_end advance и promotion, серия смен timeline, неполный последний record | Отсутствие зависания и потери принятого префикса при смене роли |

**Статусы выводов:** обычные цепочки и guards установлены по коду; перечисленные в §9 результаты подтверждены выполнением; directory persistence и последствия speculative pages — выведенные сценарии с незакрытым доказательством; power-loss, полный PGDATA repair и все special SQL paths не проверены.

**Архитектурный результат:** Dirac вводит commit barrier не новым полем в каждом PG WAL record, а связкой **Raft index → применённые WAL ranges → разрешённый sender LSN / завершение ожидания PG**. Полезный для PGiraffe механизм установлен; равенство «это автоматически даёт все гарантии Raft поверх любого PostgreSQL» из него не следует.

<!-- immutable-source-links -->
[acker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L133-L273
[attach]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L765-L803
[backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1040
[bootstrap]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L59-L108
[checkpoint]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L410-L443
[commands]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L1-L142
[commit]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274
[compaction]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1423
[create]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/fuse_ops.cc#L194-L213
[demote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[durability]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81
[election]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L639
[exec]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L228-L279
[fatal]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1565-L1587
[fencing]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[follower-ack]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L984
[full-leader]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L987-L1023
[fuse]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L60-L125
[fuse-parser]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_segment.cc#L50-L187
[fuse-segment]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_segment.cc#L190-L227
[hook]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L148-L284
[hook-server]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L55-L115
[install]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869
[install-callback]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L517-L566
[install-check]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1766-L1810
[kill]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L254-L264
[ledger-append]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L964-L1041
[ledger-errors]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L707-L733
[ledger-open]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L514-L559
[ledger-sync]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1143-L1197
[ledger-write]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L834-L947
[mapping]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/wal_segment.cc#L40-L76
[match]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L43
[match-algo]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.cc#L1-L24
[metadata]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.h#L421-L436
[native-buf]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4341-L4397
[native-cancel]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L271-L344
[native-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1477-L1573
[native-heap]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2140-L2260
[native-init]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L3184-L3392
[native-issue-sync]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L8732-L8805
[native-open]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L8644-L8689
[native-procarray]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2367-L2405
[native-reader]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogreader.c#L1197-L1229
[native-receiver]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L976-L1114
[native-recovery]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3813-L3847
[native-redo]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2015-L2047
[native-release]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L474-L567
[native-reply]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walsender.c#L2455-L2547
[native-stream]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3949-L3997
[native-sync]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L2522-L2556
[native-syncrep-macro]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/replication/syncrep.h#L14-L25
[native-wake]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L907-L948
[node-apply]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485
[node-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L465
[node-dirs]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L174-L186
[node-promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L708
[node-promote-end]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L709-L740
[node-rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[node-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L321-L355
[node-start-repair]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L298
[node-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_test.cc#L70-L194
[patch]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L60-L221
[periodic]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L108-L146
[pg-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L1-L73
[pg-defaults]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L116
[pg-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L445
[poll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L855-L939
[pre-vote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L560-L591
[process]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/process.cc#L29-L86
[raft-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L86
[rebuild]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L98-L193
[rematerialize-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_rematerialize_test.cc#L1-L54
[rename]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L157-L169
[restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[restored]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L293-L309
[role]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L508-L540
[sender]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender.cc#L567-L731
[shutdown]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L1045-L1110
[state]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_state.h#L5-L73
[termfile]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204
[tracker-carry]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L5-L104
[wal-file]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L358-L382
[wal-materialize]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L385-L408
[peer-send]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_peer_connection.cc#L71-L118
[sender-server]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender_server.cc#L35-L88
[tcp-server]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/net/server.cc#L6-L12
[capture-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81
[mode-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L343-L385
[native-commit-insert]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1443-L1453
[native-commit-record]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L5982-L5998
