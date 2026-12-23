# Raft со штатным исполнением PostgreSQL на лидере

[English version](native-execution-raft-design.md) · [Состояние до Raft commit](pre-raft-commit-state.ru.md) · [Вопросы проектирования](../../architecture/design-questions.ru.md)

**Статус:** архитектурное предложение и статическое исследование, 2026-12-23. Реализация, сборки, серверы и эксперименты не запускались. Фиксированное условие: штатные SQL-исполнение, изменения shared buffers, eviction, bgwriter и сохранение страниц до Raft commit. Принятые решения не изменяются.

**Исходники:** PostgreSQL 18.7, `REL_18_7`, `f5c41f6681c910b3f69951bf6fb97c6d74605d25`. Все цепочки кода ниже относятся к этой ревизии. Прежние исследования корпуса по 18.0 используются для контекста и не подменяют доказательства 18.7. Названия `PgRaft*` и состояния lifecycle ниже — предлагаемые контракты, а не существующие API PostgreSQL.

## Архитектурный ответ: пять основных решений

**Предлагаемая архитектура: спекулятивное исполнение PostgreSQL с исправлением расходящейся рабочей копии перед возвратом в обслуживание.** Изменения памяти и запись страниц допускаются до кворума при выполнении следующих условий.

1. **Окончательную историю определяет Raft.**

   Локально записанные страницы, WAL и SQL commit ещё не означают, что кластер принял соответствующее решение. Рабочая копия PostgreSQL может содержать неподтверждённые изменения.

2. **Разделение исполнения и публикации результата.**

   PostgreSQL выполняет SQL и пишет страницы штатно. До Raft commit заблокированы публикация соответствующего транзакционного исхода другим клиентам и успешное подтверждение COMMIT. Собственные изменения внутри открытой транзакции остаются доступны её владельцу.

3. **Восстановление через остановку и исправление копии.**

   При конфликте с новой историей бывший лидер выводится из обслуживания и останавливается. Его состояние приводится к выбранной истории через безопасно применимый `pg_rewind` либо восстановление проверенной копии с последующим replay. Исправление охватывает страницы и транзакционные статусы, а не только WAL.

4. **Отдельный допуск к клиентскому обслуживанию после запуска и выборов.**

   После restart или избрания узел проверяет историю, приводит локальное состояние в соответствие и устанавливает необходимые гарантии консенсуса. Клиентское обслуживание открывается только после этих проверок.

5. **Сохранение возможности восстановления.**

   Сохраняются необходимый журнал и проверенное исходное состояние. Замена данных узла не должна откатывать его устойчивые обещания Raft — term и vote. В обычном режиме followers воспроизводят только принятый префикс, ограничивая распространение спекулятивного состояния.

Цена — возможная остановка и восстановление бывшего лидера. Универсальный физический откат внутри работающего PostgreSQL не требуется. Корректность реализации барьеров публикации, допуска и восстановления требует доказательства.

<a id="1-answer-and-guarantee"></a>

## 1. Ответ и границы гарантии

**Возможен условный архитектурный вариант: сохранить штатное спекулятивное исполнение, контролировать публикацию и исправлять либо заменять расходящуюся копию перед её возвратом.** Это не доказательство готовой реализации или совместимости со всеми возможностями PostgreSQL. Одного штатного ожидания синхронной репликации недостаточно.

Основной кандидат: preload-модуль консенсуса с собственными межузловыми RPC, проверки в ядре на границах транзакций/обслуживания/startup и поставляемый вместе с продуктом локальный контроллер восстановления. Изменение heap/B-tree и обычная запись страниц сохраняются. Дополнительная работа сосредоточена на границах, определяющих, когда рабочей копии можно доверять и делать её состояние наблюдаемым. [N01–N09](#sources)

Требование Raft — **сохранить committed-префикс и заменить конфликтующий неподтверждённый хвост**. Совместимый неподтверждённый хвост может сохраниться и позднее стать committed. «Не оставить отвергнутых эффектов» означает отсутствие их влияния на допущенное состояние, SQL-гарантии и сертифицированную передачу состояния; уничтожать каждый старый файл или диагностический след не требуется. [Raft Figure 2 и §5.4](https://raft.github.io/raft.pdf#page=4)

Должны выполняться четыре самостоятельных обязательства:

1. Устойчивая matching-история, election metadata, term/configuration-aware commit и правильные протоколы полномочий/чтения.
2. Неподтверждённое SQL-решение не публикуется через защищаемые пути наблюдения.
3. Локально восстановленная/исправленная БД не допускается к обслуживанию до проверки её истории и физического состояния.
4. Отвергнутая копия выводится из работы либо перестраивается crash-safe способом, включая вспомогательные файлы и локальные обещания voter.

Клиент может видеть собственные неподтверждённые изменения и предварительные результаты statements в рамках обычного SQL-контракта. Успешный устойчивый commit требует покрытия решения; обрыв соединения может оставлять неизвестный исход. Из этого не следуют перенос сессий или exactly-once повторы. Уже committed-операция может завершиться после потери лидерства: потеря роли не отменяет её фиксацию. [N02–N07, N15](#sources), [Raft §8](https://raft.github.io/raft.pdf#page=13)

**Область предлагаемой первой реализации:** обычные permanent logged heap/B-tree транзакции, native MVCC, SQL обслуживает уполномоченный лидер. На followers локальный пользовательский SQL закрыт; в обычном follower-режиме replay только committed. Prepared outcomes требуют отдельной интеграции ниже. DDL, sequences, unlogged objects, произвольные extensions и внешние outputs не включаются незаметно в универсальную гарантию; политика их допуска разобрана в §9.

**Обязательные предпосылки:** crash/restart failures и корректные Raft participants; надёжное durable I/O с `fsync=on`; проверенная initial image; совместимые WAL/resource-manager formats; `wal_level` не ниже `replica`, чтобы операции имели достаточный WAL для физического восстановления. Настройка определяет состав WAL, а не включает штатный межузловой PG transport. Rewind дополнительно требует своих checksums/`wal_log_hints` и `full_page_writes` prerequisites. При отключении необходимой durability или обходе lifecycle продукт не должен продолжать обещать ту же гарантию. [N01, N10, N17, N25](#sources)

<a id="2-conceptual-architecture"></a>

## 2. Концептуальная архитектура

**Рабочая копия PG может опережать согласование. Отдельное решение о допуске определяет, можно ли публиковать её состояние и повторно её использовать.** Это заменяемое спекулятивное представление, а не автоматически каноническое applied state.

```mermaid
flowchart TD
    C[Клиентская сессия] --> S[Проверки допуска и snapshot в ядре]
    S --> B[Штатные backends PostgreSQL]
    B --> W[Штатный физический WAL]
    B --> D[Shared buffers и обычные записи PGDATA]
    W --> R[Raft workers и проверяемый адаптер журнала]
    R <-->|Собственные AppendEntries и election RPC| V[Raft workers других узлов]
    R --> K[Принятая история и полная граница C]
    K --> P[Обязательный барьер публикации транзакции]
    P --> B
    K --> F[Барьер обычного follower replay]
    F --> REDO[Штатные recovery и redo PG]
    R --> G[Поколение обслуживания и lifecycle]
    G --> S
    G --> X[Вывести расходящуюся копию из работы]
    X -.-> H[Локальный offline repair controller в поставке]
    H -.-> D
```

Это единый продукт с несколькими процессами, а не кластер на штатном PG streaming. Локальный контроллер работает при остановленном target PostgreSQL; он не ещё один voter Raft и не внешняя система консенсуса. Если требовать буквально только исполняемый файл PG и extension, понадобится новый maintenance-режим postmaster: worker не может жить после остановки своего экземпляра. Выбор поставки требует согласования. [N09, N13, N17](#sources), [продуктовые принципы](../../project-principles.ru.md)

История — выбранная упорядоченная цепочка журнала. Поколение копии — конкретный установленный набор файлов/runtime state. Эпоха обслуживания меняется при закрытии/перезапуске допуска: старый ticket не открывает новое обслуживание. Устойчивая node incarnation для выдачи timeline ID — отдельная сущность, переживающая обычный restart/repair. Эти идентичности нельзя свести к process ID или native TLI.

### Владельцы состояния

| Владелец | Состояние и ответственность | Сохранение/восстановление |
| --- | --- | --- |
| Raft-модуль | Membership, `currentTerm`, `votedFor`, matching history, match-позиции peers, известный commit | Локальные обещания устойчивы до ответа. История восстанавливается, знание commit подтверждается после restart |
| WAL adapter | Полные записи, terms, допустимый конец журнала, generation/fork mapping, retention pins | Учитываются только WAL и интерпретирующие метаданные, переживающие crash; заменяемые поколения сохраняются для repair |
| Transaction core | Descriptors незавершённых решений, штатные XID/ProcArray/locks, завершение публикации | Runtime descriptors не копируются после restart: восстанавливать по выбранному WAL и проверенному состоянию PG |
| Service/startup core | Default-closed допуск, поколение копии, recovery mode, SQL readiness | После пересоздания shared memory допуск закрыт. Прежний production/clean-shutdown flag не является сертификатом допуска |
| Repair controller | Offline repair/rebuild, проверка и активация установленного состояния | Устойчивая фаза/поколение repair; прерванная работа остаётся закрытой; сохраняется election identity данного узла |

**Одна история, несколько разных позиций:**

| Обозначение | Значение; нельзя подменять соседним штатным указателем |
| --- | --- |
| `Hpg` | Полный native WAL tip, включая возможные private cleanup/recovery records |
| `L` | Полные WAL entries, допущенные в Raft log данной истории/поколения; после закрытия может быть ниже `Hpg` |
| `D` | Локально устойчивый, matching и интерпретируемый допустимый префикс; одной записи в OS cache недостаточно |
| `C` | Известный committed-префикс; выпуск требует локального покрытия и доказательства по действующим term/configuration rules |
| `P` | Полный классифицированный префикс завершённой публикации покрытых C SQL-решений; не максимальный LSN опубликованного commit |
| `A` | Завершённое committed redo follower и consensus effects; спекулятивные изменения страниц лидера не являются этой позицией |
| `E` | Контекст обслуживания/writer: группа, поколение копии, эпоха обслуживания, история, writer term, configuration context; не штатное поле PG |

Для кандидата после локального согласования `C ≤ D ≤ L ≤ Hpg`. Позиции сравнимы только в одной идентифицированной истории. `P ≤ C`; открытая транзакция без решения не образует publication gap. Raft-committed data record не делает SQL-транзакцию committed. [N05, N10, N23](#sources)

### Хранение без автоматического введения второго replicated log

Кандидат Raft entries — полные native WAL records, дополненные term boundaries и snapshot anchors. Исключающий конец полной записи — рассматриваемый в Q2/Q5 индекс; `LSN + 1` не является следующей записью. Matching `(term,endLSN)` по-прежнему требует доказательства уникальности/префикса Q10; последовательные индексы остаются fallback. [N10, N23](#sources), [отображение](../../architecture/raft-state-mapping.md)

Устойчивые election promises, installation phase и интерпретация term/fork должны переживать усечение WAL и замену PGDATA. Это **локальные метаданные узла**, а не автоматически второй replicated command log. Размещение остаётся решением: защищённые поля ядра требуют изменений формата/инструментов; durable store расширения должен быть исключён из donor replacement. Неизвестный файл внутри PGDATA не защищён только потому, что принадлежит extension. Предпочтение существующих механизмов хранения Q4 сохраняется. [N17, N22](#sources)

Page checkpoint может включать спекулятивное состояние. Он не Raft snapshot и не разрешение compact-ить consensus history. Retention должен покрывать восстановление консенсуса, отставшие peers, восстановление копии и старый target WAL для rewind. Native slot caps способны нарушить удержание; необходима явная recovery/admission policy, а не незаметная потеря свидетельств. [N16](#n16)

### Локальная доставка follower при собственном Raft-транспорте

Raft peers доставляют WAL; штатный startup-процесс может выполнять redo. В обычном коде receiver пишет сегменты, fsync-ит, обновляет received-TLI/flush watermark и вызывает `WakeupRecovery`; цикл доступности recovery читает `GetWalRcvFlushRecPtr` и способен запросить native walreceiver. Это зависимости интеграции, а не автоматическое следствие размещения файлов в pg_wal. [N28](#n28)

В Raft mode адаптер предоставляет durable-availability выбранной истории, цикл не запускает штатный межузловой receiver, а apply limit C отделён от durable availability D. Новая полная durable-запись и продвижение C отдельно будят соответствующее ожидание, даже если другая позиция не изменилась. После пробуждения normal apply перепроверяет историю и commit; смена поколения сбрасывает prefetched records. Native receiver helpers внутренние/static: нужны проверенный refactoring/API либо эквивалентный storage adapter, а не предполагаемый вызов экспортированной WAL-replay функции из extension.

<a id="3-ordinary-write-and-publication"></a>

## 3. Обычная запись и публикация

**Обязательное ожидание размещается после выхода локального commit bookkeeping из critical section и до публикации через ProcArray.** Обычная запись страниц сохраняется; checkpoint-start delay не удерживается на всё сетевое ожидание. При этом локальное решение уже committed, но не опубликовано: обработка отказов — часть архитектуры.

Проверенный порядок: `XactLogCommitRecord → XLogFlush → TransactionIdCommitTree → снять DELAY_CHKPT_START / END_CRIT_SECTION → SyncRepWaitForLSN → ProcArrayEndTransaction → callbacks/invalidation/lock release`. Native SyncRep опционален и допускает отмену; при включённом Raft в этой точке требуется независимая обязательная проверка консенсуса перед штатным ожиданием либо вместо него. Выбор штатных standby не подменяет протокол Raft. [N02–N04](#sources)

Raft gate независим от `synchronous_commit` и `synchronous_standby_names`. При включённом Raft более слабая настройка сессии не обходит кластерную гарантию: обеспечить выбранный durability contract либо отвергнуть неподдержанную настройку. Если native commit идёт по asynchronous local path, адаптер всё равно устанавливает устойчивое локальное покрытие до учёта этого узла и выпуска K. Remote PostgreSQL replay не является предусловием обычного durable quorum ACK. [N02, N04, N10](#sources)

### Предлагаемый интерфейс решения

| Операция | Контракт |
| --- | --- |
| `PgRaftRegisterDecision` | Зарезервировать descriptor owner/XID-tree/kind/generation до того, как decision record станет доступен WAL-reader. Выделить ресурсы до critical sections; нельзя обнаруживать нехватку уже после local commit |
| `PgRaftDecisionInserted(K)` | Опубликовать точный полный конец и идентичность записи через ограниченную неблокирующую синхронизацию. Reader не должен считать незарегистрированное/unknown-end решение завершённым |
| `PgRaftAwaitDecision` | Вне page/WAL/ProcArray locks и commit critical sections ждать покрытия именно этого решения C выбранной matching history. Смена конфигурации и отмена клиентом не означают успех |
| `PgRaftPublicationComplete` | Отметить завершение в проверенной штатной точке публикации/cleanup; продвигать P через все классифицированные покрытые решения. Завершения одного более позднего backend недостаточно |

Обычная последовательность:

1. Допустить statement в проверенном writer generation и получить нужный snapshot barrier. Выполнить штатные SQL, WAL и page I/O.
2. Зарезервировать descriptor решения, сформировать K, выполнить штатную локальную durability/status-работу. Собственная копия лидера учитывается только при устойчивом matching WAL/metadata.
3. Raft workers независимо от ожидающего backend читают полный допустимый WAL и передают его peers. Голосующие peers подтверждают matching entries после устойчивого сохранения; learners и backup connections не считаются voters.
4. Вычислить commit по правилу current term и действующей конфигурации, включая оба большинства в joint mode. Одних новых копий унаследованной записи старого term недостаточно.
5. Обязательное ожидание проверяет покрытие K и разрешает штатный ProcArray/cleanup. MVCC сохраняет native tuple visibility; прежние чтения собственных изменений не меняются.
6. Зафиксировать проверенное завершение публикации и разрешить устойчивый результат commit. Потеря ответа оставляет неизвестный исход; дедупликация повторов — отдельный протокол.

```mermaid
sequenceDiagram
    participant U as Клиент
    participant PG as PG backend
    participant R as Raft worker
    participant Q as Голосующие peers
    U->>PG: SQL и COMMIT
    PG->>PG: Штатные изменения, WAL K, local flush и status
    Note over PG: XID остаётся активным; страницы уже могут быть записаны
    R->>Q: Собственные AppendEntries до K
    Q-->>R: Устойчивые matching entries
    R->>R: Current-term и configuration commit rule
    R-->>PG: Matching committed coverage K
    PG->>PG: Штатные публикация и cleanup
    PG-->>U: COMMIT завершён
```

Descriptor нужен **до возможности наблюдать K при WAL insertion**, а не только после возврата `XLogInsert`. Независимый decoder может увидеть полный WAL раньше, чем producer вернулся из insertion. Штатные API отдельно резервируют и копируют записи; прежний разбор publication gaps выделяет эту гонку. Точная синхронизация и владение ресурсами требуют реализации/доказательства. [N02, N10](#sources), [Q18](../../architecture/publication-and-promotion.md#q18-can-a-fresh-read-avoid-waiting-for-publication-gaps)

Конкретный кандидат завершения — хвост `CommitTransaction` после native cleanup, с shared decision handle вне освобождаемого transaction memory context, до возврата/возобновления interrupts. Для prepare завершение включает перенос locks и `PostPrepare_Twophase`; для prepared resolution — нужный resource/state-file cleanup до хвоста `FinishPreparedTransaction`. Ошибка между native visibility и этим bookkeeping закрывает поколение, если другой проверенный owner не может завершить работу. Видимость heap отличается от полной локальной готовности; одного `XACT_EVENT_COMMIT` недостаточно как финальной точки completion. [N03, N06–N07](#sources)

### Отмена, выход процесса и отказ worker

**После локального commit обычный abort не является безопасной веткой отказа.** Штатная отмена SyncRep может продолжить исполнение до снятия XID из ProcArray. `shmem_exit` также вызывает process-removal callbacks; отключившийся writer не обязательно продолжает защищать видимость. [N04, N09](#sources)

Базовое предложение допускает два исхода ожидания:

- **Решение подтверждено:** завершить его, в том числе после утраты лидерства, если неотменяемый commit установлен. Это не даёт старому лидеру права принимать новые операции.
- **Решение не определено, backend не может оставаться owner:** атомарно закрыть service generation копии **до** exit/cleanup, способного открыть локальный исход, инвалидировать pending admission/output tickets, вывести копию из работы и перезапустить изолированно. Нельзя пройти обычный commit-success или объявить SQL rollback. Уже работающие readers/consumers также не должны обходить закрытие.

Query cancel можно запомнить, сохранив backend владельцем незавершённого решения; выпускать consensus barrier он не может. Принудительное завершение, смерть worker или shutdown требуют второй ветки, если подтверждённое завершение невозможно. Такой грубый baseline способен оборвать все сессии и вызвать failover/rejoin; это существенная UX-цена, а не заявленный production-оптимум. Detached resolver с сохранением ownership мог бы сузить область отказа, но требует нового протокола передачи владения и не считается существующим.

Сертификат committed K не теряет силу от смерти worker или смены term. Обратно, restart worker и timeout не доказывают полномочия для свежего чтения. Время обнаружения влияет на доступность; safety определяется закрытым допуском и проверенными решениями. Неожиданный crash backend может использовать штатный instance-wide crash lifecycle, но restart должен снова входить в default-closed qualification. [N09](#n09)

### Другие транзакционные пути

**Штатный bookkeeping переиспользуется, но необходимо покрыть каждый тип решения.** Общий transaction callback проблему целиком не решает.

| Путь | Необходимая обработка |
| --- | --- |
| Parallel DML | Финальным решением владеет parallel leader; workers сообщают WAL end. Сохранить это различие, закрывать поколение при отказе owner неразрешённого решения |
| Ordinary abort / subabort до local commit | Native abort может скрыть ordinary unfinished changes без восстановления before-images. Не требовать кворума для каждого ordinary rollback только из-за существования data WAL. Abort records/file effects и общий журнал всё равно подчиняются политике истории/поддерживаемых возможностей |
| Subcommit | Child state входит в исход parent; отдельного SQL commit promise нет. Согласованно покрыть child XIDs и overflow |
| PREPARE | Собственный WAL end. `EndPrepare` сохраняет и делает gxact valid до ожидания. `locking_backend` не даёт параллельно разрешить его, пока блокировка удерживается, но exit/`PostPrepare_Twophase` могут снять её. Подтвердить до выдачи безопасно разрешаемого prepared outcome |
| COMMIT PREPARED | Ждать покрытия именно resolution record до удаления prepared PGPROC, освобождения ресурсов и удаления состояния в `FinishPreparedTransaction` |
| ROLLBACK PREPARED | Также внешне значимое решение; защитить его запись и cleanup. Неподтверждённый abort не должен стирать единственное сохранённое принятое prepare |

Обычная точка ожидания — после commit/abort-prepared critical sections, до возврата в destructive resolution cleanup. Допуск resolver должен проверять принадлежность prepare выбранной проверенной истории. Если gxact стал локально неотменяемым и owner выходит, штатный `AtAbort_Twophase` нельзя считать consensus-aware rollback. [N06–N08](#sources)

`XACT_EVENT_PRE_COMMIT` предшествует финальному ordinary commit record; `XACT_EVENT_COMMIT` следует за ProcArray publication. Ни один callback по отдельности не может дождаться K в нужной точке. Custom WAL resource manager управляет собственными типами записей и не заменяет штатный transaction manager через регистрацию. [N03, N13](#sources)

<a id="4-authority-snapshots-and-other-outputs"></a>

## 4. Полномочия, snapshots и другие outputs

**Закрытие новых подключений не закрывает существующие сессии, portals, внутренние snapshots и output streams.** Нужна shared generation-aware service policy, проверяемая на соответствующих границах входа и завершения. [N05, N14–N15](#sources)

Для нового свежего Read Committed snapshot, включая выбор строк для записи:

1. Получить current-term quorum-confirmed read barrier с уникальным request context; зафиксировать его target R.
2. Проверить локальную выбранную историю, `C ≥ R`, полную классификацию решений и публикацию `P ≥ R`.
3. Взять native snapshot и связать использование с допустимым поколением. Проверить переходы так, чтобы racing service closure не открыл unresolved local state.

Не ждать каждую открытую транзакцию: ждать покрытые **решения**. Независимые native commits могут публиковаться не по WAL-порядку, поэтому `max(published K)` не равен P. Более поздние видимые решения выше R тоже обязаны быть Raft-committed. Кандидат обещает свежие snapshots в рамках штатной изоляции, а не точный исторический WAL snapshot и не незаметное повышение до serializable. Уже установленные Repeatable Read/Serializable snapshots должны оставаться фиксированными либо завершаться ошибкой; cursor/portal и parallel execution наследуют нужный ticket. [N05, N14](#sources)

Ожидание P при удержании прежних транзакционных блокировок может создавать зависимости. Бесконечное ожидание движущегося target не является решением. Зафиксировать R, учитывать owners, определить retry/cancellation policy для не способных безопасно продвинуться чтений; post-local-commit writers требуют закрытия поколения вместо фиктивного abort. Полная deadlock/progress-интеграция здесь не доказана.

**Конкретное наблюдение вне обычных строк:** при включённом `track_commit_timestamp` функция `RecordTransactionCommit` устанавливает timestamp до optional wait; `pg_xact_commit_timestamp` читает его без такой же проверки ProcArray membership, которую делает `pg_xact_status`. `pg_prepared_xact` перечисляет локально valid gxacts; resolver ownership проверяется отдельно. Поэтому ordinary snapshot gate сам по себе не фильтрует все транзакционные метаданные выше C. Для public metadata APIs нужны certified-outcome filtering/guarding либо явный node-local diagnostic contract, отличный от обещания cluster commit. Обёртка только над system view при неизменной нижележащей функции полного покрытия не даёт. [N02, N06, N26](#sources)

Snapshot может выбираться до `ExecutorStart`; utility/extended-protocol пути также требуют покрытия. На уровне протокола INSERT `CommandComplete` внутри явной либо extended-protocol транзакции не равен автоматически durable commit acknowledgement. Проверить `finish_xact_command`, явные COMMIT/PREPARE, Sync, ошибки и ReadyForQuery; нельзя поместить всю гарантию в `EndCommand`. [N14–N15](#sources)

| Потребитель | Политика кандидата и оставшееся обязательство |
| --- | --- |
| SQL лидера | Полномочия для новой работы; покрытая публикация устойчивых исходов; generation rules для старых сессий/потоков. Старый лидер может исполнять приватно до обнаружения смены, но не получает новый valid commit или fresh quorum read barrier |
| SQL follower | Локально выключен в базовом варианте. Routing/proxying к лидеру — отдельный client-access design, а не неявное право читать локальную копию |
| Transaction metadata APIs | Фильтровать/защищать timestamps и prepared-state exposure по certified outcome либо явно обозначить поддержанную локальную диагностику. Не приравнивать каждую такую функцию к heap MVCC [N26](#n26) |
| Logical decoding | Ограничить сертифицированный вывод выбранной историей и publication coverage; native `DecodeCommit` следует WAL, а не будущему снятию writer из ProcArray. Provisional streaming и custom plugins требуют отдельного явного контракта |
| Backup / donor | Raw backup может быть приватным recovery artifact. Для Raft snapshot нужны полные PG recovery interval, история и committed coverage; одного PG-success недостаточно |
| Background/maintenance writers | Привязать к writer generation и исключить public proposals после closure; оставшиеся private cleanup writes исправляются вместе с копией |

Асинхронная система не узнаёт мгновенно о выборах на другой стороне. Локальный epoch сам по себе не доказывает лидерство. Свежим чтениям нужен корректный quorum-read protocol, новым durable write promises — Raft commit. Уже безопасно линеаризованную/committed-операцию не требуется отменять из-за обнаруженной позднее смены лидера. [Raft §§5.6, 8](https://raft.github.io/raft.pdf#page=10)

<a id="5-lifecycle-restart-and-new-leader-bootstrap"></a>

## 5. Lifecycle, restart и bootstrap нового лидера

**SQL readiness строже production-state PG и строже победы на выборах.** Это дополнительное default-closed состояние; допуск клиентов, prepared resolution, backup certification и голосование разделены.

| Состояние | Разрешённая работа | Условие выхода |
| --- | --- | --- |
| CLOSED / VALIDATING | Читать identity/history, узнавать term/configuration; без user SQL и непроверенных durable append ACK | Проверить интерпретацию log, совместимость копии и план recovery/repair |
| REPAIRING | Offline repair/rebuild или изолированное tool recovery; без voting/client/donor permission | Crash-safe установленное проверенное поколение, сохранённые обещания получателя |
| FOLLOWER_READY | Own Raft receive/durable matching; голосование при eligibility; обычное committed-only PG redo; без local user SQL | Победа на выборах, фиксированный selected tip, записанный authority/context |
| LEADER_RECOVERING | Приватные selected-tip recovery и controlled current-term WAL generation/replication; без user/maintenance SQL | Current-term marker committed, локальные исходы восстановлены/опубликованы, branch и authority проверены |
| LEADER_READY | Штатные SQL/page I/O с обязательными decision/snapshot/output rules | Закрытие роли/копии, неопределённое ownership, отказ либо плановый переход |
| CLOSING | Без новой допущенной работы; завершить только certified outcomes либо изолировать unresolved, затем остановить | Следующее поколение через VALIDATING/REPAIRING; одного restart worker для открытия недостаточно |

Repairing former voter не исчезает из membership автоматически: кворум считается по действующей конфигурации. Его term/vote не сбрасываются. Неповреждённый follower может голосовать по проверенному Raft log до готовности быть SQL-лидером; расходящийся former primary по Q11 не допускается до выполнения repair/admission conditions. Неоднозначное/утраченное voter state требует replacement/reconfiguration, а не заимствования идентичности донора.

### Recovery modes должны иметь явный смысл

| Режим | Разрешённые история/replay | Почему выделен отдельно |
| --- | --- | --- |
| Обычный follower | Совместимая база; matching records до C перед общим apply, включая local/archive sources и final promotion reads | Committed-only копия; pending bytes в pg_wal не разрешают redo |
| Private target recovery для repair | Старую локальную ветку можно воспроизвести только для подготовки остановленного target к исправлению; не публиковать/не допускать | Штатный pg_rewind способен вызывать single-user crash recovery. Глобальный always-on committed-only ceiling мешал бы этому пути |
| Private bootstrap выбранного лидера | Совместимая копия; неизменяемый selected complete tip T может превышать известный C; все эффекты изолированы до подтверждения | Предлагаемое расширение обычного replay rule: именно открытый вопрос Q20 |

Нужны durable installation plan и внутреннее lifecycle-разрешение; пользовательского GUC, случайно приостанавливающего recovery, недостаточно. Реализация режимов предлагается. Приватная работа не создаёт voter freshness из произвольных PG-файлов и не превращает вывод в certified snapshot. Если она применила впоследствии отвергнутый хвост, исправление требуется и этой копии. [N09, N11–N12, N17](#sources)

### Конкретный startup-кандидат для Q20

**Факт кода:** `StartupXLOG` приватно разрешает WAL insertion через `LocalSetXLogInsertAllowed`, формирует необходимые recovery/parameter WAL и только позднее устанавливает shared `RECOVERY_STATE_DONE`. Этот интервал даёт кандидата controlled writer до разрешения WAL обычным backend. `GetFlushRecPtr` требует завершённого shared recovery, поэтому стандартный sender API здесь нельзя просто использовать без изменений. [N12](#n12)

Предлагаемая последовательность, не доказанный патч:

1. Выиграть допустимые выборы по всему валидному durable candidate log, а не только C. Зафиксировать выбранный полный tip T и проверить PGDATA; при чужой ветке сначала repair/rebuild. Сохранить историю/term/vote.
2. Закрыть SQL/consumer admission. В private bootstrap mode воспроизвести именно выбранную историю до T. Не позволять штатному promotion trigger дочитать дополнительные невыбранные local/archive records. При superseding authority прекратить попытку; ожидание доказательства не трактовать как EOF.
3. До генерации новой ветки устойчиво связать writer term/generation, fork parent и selected end. Зарезервировать native timeline ID без повторного использования для другой ветки. `findNewestTimeLine` проверяет видимые histories и не является distributed allocator. Протокол выдачи ID, exhaustion и failed-promotion recovery остаются blockers. [N12, N21](#sources)
4. Разрешить startup-процессу необходимые native recovery actions. После них, пока ordinary writers закрыты, вставить custom current-term certification marker M и выполнить native `XLogFlush(M)` из startup writer. В явный диапазон нового term включить **весь** промежуточный startup WAL, а не только M.
5. После успешного startup flush передать Raft worker early durable-end notification. Worker читает/реплицирует полный WAL независимо от завершения SQL/recovery; не вызывает `GetFlushRecPtr` до его предусловия и не требует normal walsender/SQL connection.
6. Правильное current-term большинство до M фиксирует выбранный inherited-префикс и все startup records. Собственные durability/term metadata также подтверждены. Затем проверить восстановленные исходы и native PG completion, инициализировать publication coverage и атомарно открыть обслуживание только при текущих valid authority.
7. При отказе worker, higher term, crash либо отсутствии marker proof оставаться закрытым, сохранять допустимые durable entries и монотонные promises, а после restart проходить validation/repair. Потерянный ответ не разрешает удалить M, если он фактически стал committed.

Ожидание должно происходить вне `ControlFileLock`, ProcArray locks и WAL insertion critical sections. Точная точка относительно commit-timestamp initialization, публикации control file, очистки KnownAssignedXids и готовности worker требует implementation proof. `InRecovery=false` в startup-процессе недостаточно для SQL readiness. [N12](#n12)

**Следствие для term map:** M может следовать за обязательным startup WAL. Если term узнаётся только на M, предшествующие записи новой ветки будут классифицированы неверно. Durable ownership первого record/диапазона нужно задать до emission; M подтверждает этот диапазон. Это уточнение marker-only reconstruction и требует review относительно Q6/Q8. Относить все предшествующие байты к старому term нельзя.

**Конкретный вариант выдачи timeline ID для review:** заранее выделить непересекающиеся числовые классы остатков node incarnations через уже committed membership/bootstrap metadata при фиксированном шаге пространства. Перед fork владелец устойчиво расходует следующее значение своего класса, строго больше parent TLI и собственного ранее выделенного high-water mark. Retired class не перевыделяется; exhaustion или потеря allocation state закрывает promotion. IDs различаются и при отсутствии history чужого failed promotion; TLI не равен Raft term, новый allocation quorum во время startup не нужен. Descriptor защищён от donor rollback и доступен до допуска узла в будущие лидеры.

Это предлагаемая схема выдачи, не штатный механизм PG и не завершённое доказательство. Native TLI 32-битный, IDs ancestry должны возрастать: одних непересекающихся непрерывных диапазонов недостаточно, если последующий parent выше диапазона узла. Несмежные IDs требуют явного Raft-selected recovery target и проверки native `latest` discovery: `findNewestTimeLine` останавливается на отсутствующем следующем history. Membership replacement, конечная ёмкость пространства, restore и совместимость обычного PITR требуют acceptance до выбора варианта. [N21, N27](#sources)

**Статус Q20:** найдены конкретный участок кода и интерфейс, способный разорвать зависимость. Безопасная изоляция private replay, crash-safe term/fork mapping, уникальные timelines и точная реализация не доказаны. Отдельный consensus no-op/intent до PG promotion — альтернатива, но меняет mapping «один полный PG record на entry» и его durable representation; это не бесплатное свойство native WAL.

<a id="6-rejoin-physical-repair-and-retention"></a>

## 6. Возврат узла, исправление файлов и retention

**Выбор Raft log и исправление PG-копии — согласованные, но разные задачи.** Замена log bytes не исправляет уже изменённые heap/index/pg_xact; копирование PGDATA донора не должно заменять promises данного voter.

1. **Закрыть и сохранить.** Зафиксировать конец public proposals/admission старого writer generation. Сохранить верхнюю допустимую durable log history, term map, old PG WAL для repair, timeline ancestry и installation state. Старый cleanup способен приватно продлить Hpg; он не должен незаметно стать Raft proposals нового term.
2. **Сопоставить проверенные истории.** Для verified compatible ancestor при наличии нужного WAL достаточно catch-up. Restart процесса и различие TLI сами по себе не требуют rewind. Совпадение текущих WAL bytes не доказывает совместимость pages/status, если копия ранее исполняла другую ветку.
3. **Исправить/перестроить offline.** По Q11 использовать stopped-target rewind только при поддерживаемом ancestry и предпосылках; иначе восстановить проверенную базу. Поставляемый controller исключает client/voting service, пока worker остановленного PG отсутствует.
4. **Согласовать замену log.** Native pg_rewind копирует WAL/control/другие файлы наряду с выбранными блоками данных. Закрыть Raft ACK, зависящие от заменяемых файлов, сохранить незаменяемые log/election evidence и crash-safe активировать новое поколение. Staging copies — физические представления/свидетельства, а не автоматически второй независимо replicated log.
5. **Восстановить и допустить.** Согласовать backup_label/minRecoveryPoint и выбранный WAL. Live rewind source может требовать replay до своей insertion position, выше известного C: дождаться доказательства нужной истории либо выбрать donor/copy с certified interval. Не объявлять normal follower generation, пока нужен uncertified replay. Сохранять удерживаемые данные до однозначных activation/crash recovery. [N16–N18](#sources)

Штатный rewind проверяет совместимые system/control/catalog versions и stopped target; checksums или `wal_log_hints`, а также `full_page_writes` должны удовлетворять предпосылкам. При равных timeline IDs выбирается no-rewind без побайтовой проверки. Для определения изменённых блоков читается target WAL от предшествующего checkpoint; предварительное удаление WAL способно уничтожить repair path. Single-user cleanup может воспроизвести старую ветку и породить дополнительные local effects: это вход для repair, не допущенное состояние. [N17](#n17)

Подготовительный helper инструмента явно запускает single-user PG с `-F` и пустым SQL input; финальная синхронизация выполняется отдельно. Исключение допустимо только в private non-voting repair workflow: несинхронизированные записи не учитываются как новые durable Raft appends. Результат repair с `--no-sync` не открывает обслуживание: installation устанавливает собственное durable completion до activation. Глобальный startup-запрет такой приватной работы без альтернативы сломал бы интеграцию со штатным rewind. [N17](#n17)

Private helper по-прежнему должен загрузить handlers custom WAL records, которые читает, но elections, counted append replies и client admission выключены. Подготовка target не создаёт второй действующий экземпляр voter. [N13, N17](#sources)

**Durable promises:** защищать node ID, максимальный принятый term и vote от donor copying, restore и прерванного repair. Хранить вне replacement set либо реализовать проверенное preserve/restore в ядре/инструментах. Padding pg_control не extension API; изменение формата и защита его полей от rewind требуют работы. При утрате свидетельств удерживать voting identity закрытой до явного membership replacement. Ранее учтённый durable append должен оставаться интерпретируемым после restart; иначе узел недоступен, а не голосует с выдуманным более коротким log. [N17, N22](#sources)

**Сохранение страниц при checkpoint остаётся штатным.** Меняется retention/qualification, а не разрешение писать dirty pages. Consensus anchors, term/membership metadata и repair intervals защищаются независимо от локального checkpoint. Нехватка ресурсов может потребовать остановить admission либо перестроить replica; потеря единственной сохранённой committed history недопустима как «retention policy». Backup-success не превращает спекулятивную копию live leader в committed snapshot без подтверждения. [N16, N18](#sources)

<a id="7-concrete-postgresql-integration-inventory"></a>

## 7. Конкретные точки интеграции PostgreSQL

**Таблица перечисляет обязанности и кандидаты размещения, а не доказанный минимум hooks.** Обычные access-method/page-write algorithms не меняются. Нужна core support на следующих границах; networking и custom records расширения автоматически их не покрывают.

### Расположение и существующее поведение

| ID | Требуемое поведение; исходник | Штатный механизм | Предлагаемое изменение / владелец |
| --- | --- | --- | --- |
| I01 | Ordinary decision: `xact.c::RecordTransactionCommit` [N02](#n02) | WAL, flush/status, optional wait, затем сброс end-LSN | Регистрация/публикация K и независимый обязательный `PgRaftAwaitDecision` после critical section, до сброса/возврата |
| I02 | Publication: `CommitTransaction`, `procarray.c::ProcArrayEndTransaction` [N03, N05](#sources) | Снятие XID, callbacks/invalidation/lock cleanup | Non-bypassable qualified release, проверенный completion bookkeeping P; регистрация до наблюдаемости decision WAL |
| I03 | Prepare: `twophase.c::EndPrepare`, `LockGXact`, `PostPrepare_Twophase` [N06](#n06) | Устойчивый valid gxact с native owner lock | Prepare certificate, resolver-admission check и failure-safe ownership до unlock/объявления завершения |
| I04 | Resolution: `RecordTransactionCommitPrepared`, `RecordTransactionAbortPrepared`, `FinishPreparedTransaction` [N07](#n07) | Status update, optional wait, снятие ProcArray, destructive cleanup | Обязательный барьер собственного решения обоих типов до освобождения ресурсов/файлов |
| I05 | Abort/parallel/subtransactions: `xact.c` [N08](#n08) | Native abort trees, parallel owner report, child resources | Отличить ordinary abort от неотменяемого local decision; не заменять MVCC, передавать decision ownership/tree |
| I06 | Failure lifecycle: `ProcessInterrupts`, `shmem_exit`, `RemoveProcFromArray`, postmaster crash handling [N09](#n09) | Backend может выйти; instance crash handling останавливает/перезапускает остальные процессы | Закрыть shared service generation до unsafe cleanup; изолированный restart; отмена не выпускает unconfirmed local commit |
| I07 | SQL/read admission: postmaster, `PostgresMain`, `PortalStart`, snapshot APIs [N05, N14–N15](#sources) | Connection states и native snapshots; старые сессии активны | Default-closed role/generation checks, fixed quorum-read/publication ticket до нужных snapshots, включая write selection |
| I08 | Log adapter: `XLogInsertRecord`, reader, insertion/flush APIs [N10, N23, N28](#sources) | Reserve/copy/flush positions; native WAL не содержит Raft term field | Полные допустимые generation-bound entries, early descriptor visibility, startup durable-end notification; собственные RPC |
| I09 | Redo: `PerformWalRecovery`, `ApplyWalRecord`, final promotion reads [N11](#n11) | Common apply и local/archive/stream sources | Проверки ordinary committed-only mode и отдельных private modes; сброс stale prefetched records при смене истории |
| I10 | Bootstrap: `StartupXLOG` до shared recovery completion [N12](#n12) | Startup-only writer, recovery WAL, затем global production state | Owned current-term startup range, marker M/flush, независимое quorum wait, отдельный SQL-ready transition |
| I11 | Branch identity: `timeline.c::findNewestTimeLine`, startup fork [N12, N21](#sources) | Следующий видимый TLI и history file | Durable globally unique branch reservation, совместимый с native tools; fail closed при ambiguity/exhaustion |
| I12 | Retention: checkpoint `KeepLogSeg`, slot invalidation [N16](#n16) | Local redo/slot/size horizons, WAL recycling | Consensus/snapshot/repair pins и durable anchors; page flushing остаётся штатным |
| I13 | Repair/install и local promises: pg_rewind/controller/control metadata [N17, N22](#sources) | Offline physical repair, source recovery | Crash-safe maintenance controller; нет counted ACK по заменяемым файлам; voter-state protection, qualified activation |
| I14 | Outputs/feature boundaries: protocol, decoding, backup, relmap, sequences [N15, N18–N20, N24](#sources) | Несколько путей обходят ordinary heap-reader publication | Явные output/admission contracts либо отказ от неподдержанной операции до необратимой работы |
| I15 | Transaction metadata: `pg_xact_commit_timestamp`, `pg_prepared_xact`, `pg_xact_status` [N26](#n26) | Разные native active-XID/validity checks; не единая snapshot-фильтрация | Проверка/фильтр public outcomes в самих getters либо явная local diagnostic semantics; проверить cached/indirect calls |

### Контракты, блокировки и недостающие доказательства

| IDs | Входные данные / контракт вызова | Ограничения locks и отказов | Реализуемость / что осталось доказать |
| --- | --- | --- | --- |
| I01–I02 | Group/history/generation, decision kind, XID tree, точный K, valid committed coverage, pending owner | Ресурсы до critical work; неблокирующая публикация descriptor; сетевое ожидание после critical section, не под ProcArray/WAL locks | Точка ядра существует; race-free registration, P completion и failure transitions предложены, не реализованы |
| I03–I05 | Prepare/resolve identity, собственный WAL end, native owner, child/parallel state | Не ждать под TwoPhaseStateLock, не стирать unresolved accepted prepare; ordinary pre-decision abort — другой случай | Native queues/locks переиспользуемы; callbacks пропускают prepared resolution и финальную ordinary commit-позицию |
| I06–I07 | Generation closure/read ticket, authority context, R, classification/P, portal/isolation state | Unresolved backend не выходит в открытую копию. Не освежать fixed snapshot и не ждать бесконечно барьер, зависящий от удерживаемых locks | Нужна core-wide lifecycle/read integration; registered exit callbacks сами по себе не доказывают покрытие всех crashes |
| I08–I11 | Complete record identity/term, admissible/durable ends, selected T, reserved fork, M, election/config proof | Нет quorum wait под insertion/content/ControlFile locks. Не использовать startup API до предусловий. При higher term сохранять irrevocable records и закрывать readiness | Workers/custom rmgr штатны; startup/redo/fork требуют core support и ещё не доказанного crash-safe metadata protocol |
| I12–I13 | Snapshot/reconstruction/repair intervals, generation manifest, неоткатываемые local term/vote | Target остановлен; нет counted ACK по заменяемым файлам; size cap не удаляет незаменяемые свидетельства | Native repair/file I/O переиспользуемы; metadata placement, unique TLI и controller packaging — решения на согласование |
| I14–I15 | Consumer type, certified history/recovery interval, provisional/durable result contract | Не добавлять generic blocking wait внутрь sequence/relmap critical sections. Неподдержанные пути закрывать до неограничиваемых внешних эффектов | Совместимость с неограниченным PG не доказана; нужны feature-specific patches/audits |

<a id="8-static-scenario-walkthroughs"></a>

## 8. Статический разбор сценариев

**Это выводы о контрактах кандидата, а не тесты реализованного кластера.** Успешность условна относительно описанной core enforcement и правильного Raft. Предполагаются фиксированные voter sets, если отдельно не рассматривается membership.

| Сценарий | Журнал / локальный PG; знание Raft | Клиент и разрешённая работа | Сохранение / исправление; что не доказано |
| --- | --- | --- | --- |
| Штатный commit | K local/durable, страницы могут быть записаны; current-term quorum даёт C≥K | Native publication после certificate, затем durable commit result | Должны выполняться matching-prefix/decision registration и publication implementation |
| Кворум достигнут, ответ потерян | K неотменяем, даже если другой узел ещё не узнал C | Исход клиенту неизвестен; повтор не предполагает abort | Следующий лидер сохраняет K; deduplication/outcome lookup — отдельная задача |
| Нет кворума, commit record локален | C<K, pg_xact может быть committed, XID активен | Ждать без success; при невозможности сохранить owner — закрыть поколение и остановить | Сохранить log evidence; выбранная история может удержать K либо отвергнуть; не abort-ить committed XID штатным путём |
| Страницы и pg_xact сохранены | PGDATA/status выше C; native checkpoint может завершиться | Не trusted donor и не автоматически ready после restart | Проверка совместимости либо repair/rebuild, включая pg_xact counterexample прежнего исследования |
| Cancel / backend termination во время wait | K локально может быть неотменяем, но commit Raft не известен | Cancel не выпускает барьер; termination unresolved owner закрывает копию до cleanup; исход соединения неизвестен | Атомарное покрытие closure/exit/output — критическое незакрытое обязательство |
| Лидер потерял полномочия, PG жив | В старом поколении dirty state и private cleanup WAL | Нет новой уполномоченной работы; certified old outcomes могут завершиться; остальные старые сессии закрываются | Заморозить допустимую историю, остановить копию, применить Q11 при расхождении; live memory rollback не заявлен |
| Crash/restart | Native recovery может вернуть local committed status без Raft proof | Запуск закрыт; early worker проверяет log/election metadata | Проверить копию до service; private tool recovery — только вход для repair |
| Новый лидер выбрал конфликтующий хвост | Committed prefix неизменен; old primary может содержать отвергнутые pages/status | Новый лидер обслуживает после bootstrap; старая копия закрыта | Сохранить old evidence, repair/rebuild до возврата; нет автоматического truncate-and-replay |
| Совместимый неподтверждённый хвост сохранён | Выбранный log его содержит; старая копия совместима | Возможно подтвердить через current-term M и затем открыть | Проверять всю физическую совместимость, не только текущие WAL bytes |
| Старый primary вернулся после checkpoint | Redo/control/status и retention продвинулись | Clean-shutdown flag не открывает доступ | Удержать target WAL/history; rewind при поддержке, иначе qualified rebuild |
| Отказ во время repair/rebuild | Частично скопированные pages/control/WAL generation | Нет votes/client SQL/certified donor; перезапуск installer в closed state | Durable install protocol восстанавливает одно проверенное поколение и сохраняет local promises |
| Old-term entry на большинстве | Figure 8(c): старую запись скопировали, current-term certification отсутствует | Выбранный узел остаётся LEADER_RECOVERING; copy count не разрешает SQL commit publication | M текущего term должен получить кворум; при отказе хвост ещё может смениться; private generation может требовать repair |
| Worker умер/завис | Прежний committed C действителен; новое доказательство не выдумывается | Завершать доказанные решения, где безопасно; fresh reads/new writes ждут/ошибка; uncertain owner закрывает копию | Transport/control resources независимы от SQL locks; timeout не commit |
| Прерван PREPARE/prepared resolution | Native gxact/status существует либо изменён до optional wait | Не делать unconfirmed prepare безопасно разрешаемым, не удалять accepted prepared state по unconfirmed resolution | Нужны отдельные prepare/commit-prepared/abort-prepared barriers и exit handling |

<a id="9-alternatives-cost-and-supported-contract"></a>

## 9. Альтернативы, цена и поддерживаемый контракт

**Основной компромисс: сохранить быстрые native page operations, заплатив за service/repair boundaries.** Числа throughput/latency не заявляются.

| Кандидат | Native leader execution | Интеграция и доказательная нагрузка | Failover/rejoin и администрирование |
| --- | --- | --- | --- |
| Основной: extension consensus + core boundaries + offline controller | Сохраняется, нет pre-quorum page-write ban | Явные wait/publication, lifecycle, startup, retention и feature contracts | Новый лидер готов независимо от repair старого; старая копия требует stop/scan/copy/replay и может потерять сессии |
| Полностью в ядре | То же условие data path | Те же гарантии; проще контролировать startup/postmaster/control formats, больше maintenance/upstream surface | Можно встроить maintenance lifecycle; repair/identity/fork proof остаётся |
| Stock PG extension только с ordinary SyncRep | Native execution сохраняется | Проверенные callbacks/waits не доказывают обязательные publication, recovery и exit coverage | Полную гарантию Raft на этих механизмах заявлять нельзя |
| Сначала rebuild-only repair policy | Сохраняется | Проще выбор fork-specific repair, но branch/log/identity и donor correctness всё равно нужны | Больше transfer/I/O возможно; это изменение предпочтения Q11 требует согласования и здесь не выбрано |
| Private elected-tip bootstrap либо independent pre-promotion certification entry | Оба допускают native leader execution | Первый использует startup gap с явными term ranges; второй меняет entry/storage mapping | Сравнить availability при stable majority, failed promotions и сохранение histories; один найденный function ничего целиком не доказывает |

### Допуск возможностей

| Возможность | Контракт / граница кандидата |
| --- | --- |
| Ordinary logged heap/B-tree DML | Основной путь; собственные uncommitted reads и штатная изоляция сохраняются. Полная integration/proof всё равно необходима |
| Prepared transactions | Только при всех трёх барьерах и ownership/state handling; иначе запрет до PREPARE, не после появления durable state |
| DDL, каталоги, relation map/file operations | Общая гарантия не следует из heap commit gate. `AtEOXact_RelationMap(true)` бывает до `RecordTransactionCommit`; direct storage/invalidation требуют containment по операциям. Неподдержанные операции запрещать до работы |
| Sequences | Non-MVCC shared effects, cached values и WAL prelogging отличаются от row publication. Определить покрытие возвращённых значений/`setval`; native gaps не гарантируют устойчивость внешне использованных значений. Не ставить sequence barrier простым блокированием внутри critical section |
| Unlogged/temp objects | Durable Raft promise не наследуется; явно определить session-local behavior/loss semantics |
| Logical decoding, backups, user extensions, external effects | Разрешать под проверенными output/donor contracts. Исправление файлов не отзывает завершённое внешнее действие |
| Repeatable Read/Serializable, cursors, parallel execution | Сохранить установленную изоляцию/snapshot ownership; без молчаливого cross-node transaction transfer и snapshot refresh. Доказать наследование generation/admission |

Факты кода об исключениях: [N08, N14–N15, N18–N20, N24](#sources). Это граница охвата, а не утверждение, что пользователям не нужны эти возможности. До общего внедрения продуктовые цели требуют расширить и проверить этот набор.

Backpressure нужен и при native eviction: без кворума накапливаются WAL, pending decisions и заблокированные транзакции. Резервировать ограниченные descriptors и consensus transport/control capacity до необратимой работы; закрывать новый admission по ресурсному порогу. Waiter не должен удерживать locks, нужные Raft worker для продвижения C. Checkpoints продолжаются, но retention растёт. Graceful shutdown не обходит unresolved barriers; whole-instance closure позволяет изолированную остановку/repair. Отдельно измерять commit latency, время до safe new service и до восстановленной избыточности.

<a id="10-decision-alignment-and-remaining-proof"></a>

## 10. Связь с решениями и оставшиеся доказательства

**Исследование предлагает конкретное направление интеграции, а не завершённое доказательство Raft и не незаметно принятую архитектуру.**

| Существующий пункт | Связь / предлагаемое уточнение |
| --- | --- |
| Q1–Q5, Q7–Q10 native WAL candidate | Сохраняются штатные headers и complete-record payload. Durable term ranges, generation-qualified ends и metadata placement требуют implementation/prefix proof |
| Q6 и Q20 | M до client writes сохраняется. Private selected-tip redo и startup term ownership до завершающего M — новые явные детали кандидата для review; ordinary committed-only replay не ослабляется незаметно |
| Q11 | Offline repair/rebuild расходящегося former primary остаётся baseline. Controller и сохранение voter state делают lifecycle/ownership cost явной |
| Q14 page-write prevention | При фиксированном условии этой задачи не выбран; отдельная исследовательская альтернатива |
| Q16/Q17 speculative follower SQL | Не предполагается: local follower SQL закрыт, normal replay committed-only. Для более широкого speculative follower обязательства исправления сохраняются |
| Product own-Raft transport | Штатный межузловой PG sender/receiver pipeline не предлагается. Local storage/redo и maintenance tools переиспользуемы. При более строгом понимании «только PG executable» требуется согласовать controller packaging |

Для БД вне Raft сохраняются исходные PG paths. Отключение барьеров не является ordinary per-session настройкой действующего участника. Standalone/PITR export требует явной изоляции от живой voting identity; handlers custom WAL могут оставаться необходимыми для чтения истории. Совместимость при выключенном Raft и управляемый decommission/export — разные проверки. [N13](#n13)

Обязательства, мешающие безусловной гарантии:

1. **Log refinement:** crash-safe admissible-prefix/term/generation interpretation, matching-key uniqueness, snapshot/configuration reconstruction, сохранение counted appends при замене копии.
2. **Наблюдаемость:** каждый publication, owner exit, snapshot и поддержанный output подчиняется атомарному generation/decision protocol. Доказать отсутствие гонки closure с visibility/resource release, открывающей unconfirmed outcome.
3. **Recovery/fork:** изоляция private bootstrap, точный selected tip, earliest current-term ownership, unique native timeline allocation, early durability notification, restart на каждой startup boundary.
4. **Установка:** qualified donor interval, target WAL, восстановление прерванного rewind/rebuild, crash-safe activation, monotonic voter promises вне копируемого состояния.
5. **Прогресс:** конечные ресурсы, publication-gap ownership, read/DDL lock dependencies, worker death, долгое отсутствие кворума, shutdown. Safety fallback с частым restart лидера может не удовлетворить UX-целям.
6. **Охват:** prepared paths и non-MVCC/DDL/external effects имеют механизм либо enforced pre-execution support boundary. Неограниченная совместимость PostgreSQL не доказана.

При этих условиях отвергнутые байты принадлежат выведенной из работы копии и не влияют на вновь допущенное состояние. Native leader memory/page writes тогда совместимы с архитектурой. Одно ожидание в одной функции, успешный запуск pg_rewind или clean shutdown по отдельности полного аргумента не дают.


<a id="sources"></a>

## 11. Источники и воспроизводимость

Все ссылки на код закреплены одной ревизией. Для повторения статического разбора получить `REL_18_7`, проверить SHA и проследить перечисленные функции. Checkout исходников не изменялся. Контракты и state machines PGiraffe в этом документе остаются предложениями.

<a id="n01"></a>

**N01. Native execution and page output:** [heapam.c:2139](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2139), [heapam.c:2250](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2250), [nbtinsert.c:1280](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L1280), [bufmgr.c:2354](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L2354), [bufmgr.c:4371](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4371), [bufmgr.c:4393](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4393).

<a id="n02"></a>

**N02. Ordinary commit record, status, wait and LSN reset:** [xact.c:1316](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1316), [xact.c:1446](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1446), [xact.c:1506](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1506), [xact.c:1518](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1518), [xact.c:1546](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1546), [xact.c:1567](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1567), [xact.c:1573](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1573).

<a id="n03"></a>

**N03. Commit publication and cleanup:** [xact.c:2296](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2296), [xact.c:2361](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2361), [xact.c:2381](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2381), [xact.c:2405](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2405), [xact.c:2423](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2423), [xact.c:2453](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2453), [xact.c:2468](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2468), [xact.c:2522](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2522).

<a id="n04"></a>

**N04. Optional wait, cancellation and irrevocable local commit:** [syncrep.c:148](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L148), [syncrep.c:178](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L178), [syncrep.c:300](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L300), [syncrep.c:317](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L317), [syncrep.c:964](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L964), [xact.c:1802](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1802).

<a id="n05"></a>

**N05. ProcArray and native MVCC visibility:** [procarray.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L667), [procarray.c:731](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L731), [procarray.c:2175](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2175), [procarray.c:2324](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2324), [heapam_visibility.c:960](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L960), [heapam_visibility.c:1063](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L1063), [nbtinsert.c:210](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L210).

<a id="n06"></a>

**N06. PREPARE and gxact ownership:** [twophase.c:295](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L295), [twophase.c:305](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L305), [twophase.c:345](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L345), [twophase.c:553](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L553), [twophase.c:1144](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1144), [twophase.c:1210](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1210), [twophase.c:1256](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1256), [xact.c:2710](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2710), [xact.c:2774](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2774), [xact.c:2819](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2819).

<a id="n07"></a>

**N07. Prepared resolution and destructive cleanup:** [twophase.c:1489](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1489), [twophase.c:1553](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1553), [twophase.c:1578](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1578), [twophase.c:1654](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1654), [twophase.c:1671](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1671), [twophase.c:2398](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2398), [twophase.c:2411](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2411), [twophase.c:2486](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2486), [twophase.c:2499](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2499).

<a id="n08"></a>

**N08. Abort, children and parallel owner:** [xact.c:1764](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1764), [xact.c:1861](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1861), [xact.c:2397](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2397), [xact.c:2827](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2827), [xact.c:5125](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L5125), [xact.c:5240](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L5240), [parallel.c:1593](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/parallel.c#L1593).

<a id="n09"></a>

**N09. Connection admission, interrupts, exits and instance crash:** [postmaster.c:1810](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/postmaster.c#L1810), [postmaster.c:2700](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/postmaster.c#L2700), [postmaster.c:2785](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/postmaster.c#L2785), [postgres.c:3303](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L3303), [ipc.c:229](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/ipc.c#L229), [ipc.c:245](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/ipc.c#L245), [proc.c:592](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/lmgr/proc.c#L592), [proc.c:911](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/lmgr/proc.c#L911).

<a id="n10"></a>

**N10. WAL reservation, completion and flush APIs:** [xlog.c:747](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L747), [xlog.c:859](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L859), [xlog.c:908](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L908), [xlog.c:1506](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L1506), [xlog.c:2777](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L2777), [xlog.c:6533](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6533), [xlog.c:9479](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9479), [xlog.c:9511](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9511).

<a id="n11"></a>

**N11. Common recovery apply and native replay limits:** [xlogrecovery.c:796](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L796), [xlogrecovery.c:1830](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1830), [xlogrecovery.c:1856](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1856), [xlogrecovery.c:1873](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1873), [xlogrecovery.c:1943](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1943), [xlogrecovery.c:2625](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2625), [xlogrecovery.c:3667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3667), [xlogutils.c:445](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogutils.c#L445).

<a id="n12"></a>

**N12. Startup-only writer before global recovery completion:** [xlog.c:5984](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5984), [xlog.c:6015](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6015), [xlog.c:6109](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6109), [xlog.c:6138](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6138), [xlog.c:6145](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6145), [xlog.c:6159](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6159), [xlog.c:6172](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6172), [xlog.c:6195](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6195), [xlog.c:6221](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6221), [xlog.c:6318](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6318), [xlog.c:6423](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6423), [xlog.c:6533](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6533).

<a id="n13"></a>

**N13. Preloaded workers, callbacks and custom WAL managers:** [xact.h:128](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xact.h#L128), [xact.h:493](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xact.h#L493), [bgworker.h:76](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/postmaster/bgworker.h#L76), [bgworker.c:651](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/bgworker.c#L651), [rmgr.c:105](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/rmgr.c#L105), [test_custom_rmgrs.c:41](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/test/modules/test_custom_rmgrs/test_custom_rmgrs.c#L41).

<a id="n14"></a>

**N14. Snapshots before executor and fixed snapshot ownership:** [postgres.c:1162](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1162), [pquery.c:483](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/pquery.c#L483), [snapmgr.c:271](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L271), [snapmgr.c:321](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L321), [snapmgr.c:353](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L353).

<a id="n15"></a>

**N15. Simple and extended protocol completion:** [postgres.c:1012](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1012), [postgres.c:1298](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1298), [postgres.c:1337](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1337), [postgres.c:2112](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2112), [postgres.c:2301](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2301), [postgres.c:2332](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2332), [postgres.c:2830](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2830), [postgres.c:4691](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L4691), [dest.c:169](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/dest.c#L169), [dest.c:256](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/dest.c#L256).

<a id="n16"></a>

**N16. Checkpoint, SLRU persistence and WAL retention:** [xlog.c:6636](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6636), [xlog.c:7289](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7289), [xlog.c:7367](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7367), [xlog.c:7546](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7546), [xlog.c:7991](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7991), [slot.c:1235](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/slot.c#L1235), [clog.c:937](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L937), [slru.c:893](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/slru.c#L893).

<a id="n17"></a>

**N17. Rewind, local recovery, fork checks and copied state:** [pg_rewind.c:321](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L321), [pg_rewind.c:373](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L373), [pg_rewind.c:431](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L431), [pg_rewind.c:462](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L462), [pg_rewind.c:488](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L488), [pg_rewind.c:555](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L555), [pg_rewind.c:704](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L704), [pg_rewind.c:735](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L735), [pg_rewind.c:1131](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L1131), [pg_rewind.sgml:96](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L96), [pg_rewind.sgml:394](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L394), [pg_rewind.c:1171](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L1171), [file_ops.c:317](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/file_ops.c#L317).

<a id="n18"></a>

**N18. Backup copy and required recovery end:** [basebackup.c:237](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/backup/basebackup.c#L237), [basebackup.c:410](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/backup/basebackup.c#L410), [basebackup.c:661](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/backup/basebackup.c#L661), [xlog.c:9158](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9158), [xlog.c:9283](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9283), [xlog.c:9297](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9297).

<a id="n19"></a>

**N19. Logical decoding commit path:** [decode.c:88](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L88), [decode.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L667), [decode.c:734](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L734).

<a id="n20"></a>

**N20. Relation map and direct storage beyond heap publication:** [xact.c:2361](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2361), [relmapper.c:541](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/cache/relmapper.c#L541), [relmapper.c:889](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/cache/relmapper.c#L889), [storage.c:122](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L122), [storage.c:289](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L289), [storage.c:673](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L673), [bulk_write.c:242](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L242).

<a id="n21"></a>

**N21. Native timeline ID selection:** [timeline.c:264](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L264), [xlog.c:5981](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5981), [xlog.c:6015](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6015).

<a id="n22"></a>

**N22. Local control formats and durable file helpers:** [pg_control.h:30](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/catalog/pg_control.h#L30), [pg_control.h:241](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/catalog/pg_control.h#L241), [fd.c:779](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/file/fd.c#L779), [pg_rewind.c:638](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L638), [pg_rewind.sgml:394](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L394).

<a id="n23"></a>

**N23. Physical record headers and decoded boundaries:** [xlogrecord.h:41](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlogrecord.h#L41), [xlogreader.h:199](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlogreader.h#L199), [xlog.c:1120](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L1120).

<a id="n24"></a>

**N24. Non-MVCC sequence state and cached/prelogged values:** [sequence.c:635](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L635), [sequence.c:680](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L680), [sequence.c:816](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L816), [sequence.c:834](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L834), [sequence.c:957](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L957), [sequence.c:1024](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L1024).

<a id="n25"></a>

**N25. WAL completeness at replica level:** [xlog.h:109](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlog.h#L109), [rel.h:632](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/utils/rel.h#L632), [bulk_write.c:130](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L130).

<a id="n26"></a>

**N26. SQL-visible transaction metadata: different checks:** [xact.c:1476](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1476), [commit_ts.c:274](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L274), [commit_ts.c:397](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L397), [commit_ts.c:464](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L464), [twophase.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L667), [twophase.c:754](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L754), [xid8funcs.c:640](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/adt/xid8funcs.c#L640), [xid8funcs.c:663](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/adt/xid8funcs.c#L663).

<a id="n27"></a>

**N27. Timeline ID width and native ancestry constraints:** [xlogdefs.h:60](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlogdefs.h#L60), [timeline.c:171](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L171), [timeline.c:191](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L191), [timeline.c:264](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L264), [xlogrecovery.c:2428](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2428).

<a id="n28"></a>

**N28. Receiver persistence, availability watermark and recovery wakeups:** [walreceiver.c:976](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L976), [walreceiver.c:1071](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1071), [walreceiver.c:1094](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1094), [walreceiverfuncs.c:246](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiverfuncs.c#L246), [walreceiverfuncs.c:336](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiverfuncs.c#L336), [xlogrecovery.c:3918](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3918), [xlogrecovery.c:3951](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3951), [xlogrecovery.c:4569](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L4569).

Первичные источники: [Raft specification](https://raft.github.io/raft.pdf), [background workers](https://www.postgresql.org/docs/18/bgworker.html), [pg_rewind](https://www.postgresql.org/docs/18/app-pgrewind.html), [logical decoding](https://www.postgresql.org/docs/18/logicaldecoding-explanation.html).
