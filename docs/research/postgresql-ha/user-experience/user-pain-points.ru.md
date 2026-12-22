# Клиентские боли PostgreSQL-кластеров: приоритеты для PGiraffe

[English](user-pain-points.md) · [Реестр](README.ru.md) · [Сравнение](comparison.ru.md)

**Результат:** 17 проблем, выделенных из 18 топологий и 36 классов сценариев. Главные последствия — потеря подтверждённой истории, неясный исход операции и ошибочные предположения о контексте/свежести; далее — недоступность и обязанности по восстановлению. Это статическая сводка механизмов закреплённых ревизий, а не частота инцидентов или результат запуска кластеров.

## 1. Как читать и как выбраны приоритеты

**P0 — корректность:** риск потерять подтверждённые изменения, повторить бизнес-операцию или получить неверный результат при указанных условиях. **P1 — доступность и восстановление:** работа прекращается, ждёт внешнего условия либо требует восстановления сессии/Tx. **P2 — совместимость и задержки:** дополнительные договорённости, очереди, lifecycle и настройка приложения. **P3 — диагностика:** сложнее определить причину и выбрать действие. Уровни — порядок архитектурного внимания, не SLA, число пострадавших или оценка вероятности.

Внутри P0 сначала стоит утрата подтверждённой истории, затем ошибки повторов/отмены и зависимость корректности от контекста/чтения. В P1 сначала восстановление приложения и ожидание ACK, затем внешние ручные и управляющие зависимости. Это качественный порядок при сопоставимых требованиях, не универсальная шкала для любого workload. **P0** (*) действует при зависимости бизнес-корректности от состояния или свежести; предсказуемый отказ неподдержанного prepared/temp-механизма обычно относится к P2, допустимо устаревшее чтение само по себе не является дефектом. P2 подразумевает ограниченные ожидания или восстановимую несовместимость; длительная массовая недоступность повышает тяжесть до P1. P3 оценивает разбор причины, а не снижает тяжесть исходного отказа.

Все карточки наследуют [версии и настройки](settings.ru.md): PG/libpq 18.7, Patroni 5.0.0, etcd 3.6.0 либо Consul 1.22.0, Odyssey RC-снимок, PgBouncer 1.26.2; PG ×3 и ASYNC в базе; у пулеров S, у цепочек S/S, у direct штатная PG-сессия без пула. T, SYNC/strict и RO — явно помеченные варианты. Краткое условие в сводке раскрыто в матрице; отсутствие условия не подразумевается. Ссылки на досье не означают, что каждая проблема возникает при каждом запросе.

**Доказанность:** K/D — локальный механизм из кода/документации, см. ссылки «Основание»; A — описанное клиентское последствие при данных условиях; приоритет и требование — проектная оценка. Полная совместимость бинарных сборок цепочек и все сочетания отказов не доказаны; O вынесены отдельно. Неопределённость COMMIT и потеря сессии уже есть у [single PG](baseline.ru.md), их не приписываем уникально HA-продуктам. Требования ниже уточняют [продуктовые принципы](../../../project-principles.ru.md) и ещё не являются реализованными гарантиями PGiraffe.

## 2. Сводка по убыванию критичности

| Приоритет | Проблема | Последствие | Где и при каком условии | Требование к PGiraffe |
| --- | --- | --- | --- | --- |
| P0 | [UX01](#ux01) — Подтверждённая запись может исчезнуть после переключения | Исчезает уже подтверждённое изменение. | [ASYNC](#conditions), [Все 18](#ux01) | Для явно заданного класса отказов успешный ACK должен означать сохранение операции после переключения; ослабление гарантии должно быть явным. |
| P0 | [UX02](#ux02) — После обрыва неизвестно, выполнилась ли операция; повтор может её продублировать | Повтор может создать дубликат. | [RESP](#conditions), [Все 18](#ux02) | Определить клиентский контракт выяснения исхода и безопасного повтора, включая честный статус «неизвестно»; не обещать exactly-once от одного наличия Raft. |
| P0 | [UX03](#ux03) — Отмена или таймаут не означают, что запись отменена | Запись остаётся после сообщения об отмене. | [CXL](#conditions), [Все 18](#ux03) | Явно различать результат операции и результат отмены; отмена ожидания не должна молча трактоваться как отсутствие записи или достижение требуемой межузловой устойчивости. |
| P0* | [UX04](#ux04) — Следующий запрос может получить другой контекст SQL-сессии | Ошибка функции или неверный контекст SQL. | [STATE](#conditions), [С пулером](#ux04) | Для поддержанных функций сохранять заявленную семантику сессии; неподдержанные сочетания явно отклонять или документировать, не обещая молчаливую совместимость. |
| P0* | [UX05](#ux05) — После успешной записи чтение может показать старые данные | Старое состояние принимается за последнее. | [RO](#conditions), [Все 18](#ux05) | Определить наблюдаемые гарантии чтения, включая read-your-writes, и условия выбора копии; единый адрес не должен подменять контракт свежести. |
| P1 | [UX06](#ux06) — После переключения приходится заново создавать сессию и повторять работу | Прерываются Tx/потоки; теряется session state. | [LOSS](#conditions), [Все 18](#ux06) | Обеспечить предсказуемое переподключение и явно описать границы сохранения соединения, сессии, Tx и потоков; не выдавать новый endpoint за продолжение старой Tx. |
| P1 | [UX07](#ux07) — Живой primary может перестать подтверждать записи из-за реплик | COMMIT ждёт при живом primary. | [SYNC](#conditions), [Все 18](#ux07) | Явно задавать компромисс устойчивости и доступности; показывать ожидание согласования и не ослаблять гарантию незаметно для клиента. |
| P1 | [UX08](#ux08) — При отказе primary работа ждёт действий администратора | Работа ждёт ручного promotion. | [MAN](#conditions), [X0, D1–D5](#ux08) | При наличии допустимого кандидата штатное переключение не должно требовать ручного promotion; невозможность переключения должна иметь понятную причину. |
| P1 | [UX09](#ux09) — Новый primary уже готов, а клиентский маршрут ещё ведёт к старому | Роль сменилась, путь записи ещё не готов. | [M](#conditions), [B-маршрут: D2/D3, G/I1, H2/H3](#ux09) | Согласованно обеспечивать смену роли и восстановление клиентского маршрута без обязательного ручного шага в поддержанном сценарии. |
| P1 | [UX10](#ux10) — Проблема управляющего слоя может остановить доступ к исправной БД | Управляющая недоступность влияет на SQL. | [CTL](#conditions), [Patroni + DCS](#ux10) | Ясно описывать зависимость доступности от права лидера и показывать клиенту стадию восстановления; режимы продолжения работы должны иметь явные условия. |
| P1 | [UX11](#ux11) — Исправный PG-кластер недоступен из-за клиентской обвязки | Доступа нет при исправных PG. | [HOP](#conditions), [С пулером](#ux11) | Сохранение работоспособной копии должно сопровождаться доступным клиентским путём в заявленных доменах отказа; явно описывать резервирование точки входа. |
| P2 | [UX12](#ux12) — Обновление обвязки может прервать сессию без отказа PostgreSQL | Плановое обслуживание требует reconnect. | [MAINT](#conditions), [С пулером](#ux12) | Определить клиентские гарантии обновления и drain, включая судьбу новых подключений, существующих сессий и открытых Tx. |
| P2 | [UX13](#ux13) — Запрос ждёт соединения, хотя PostgreSQL ещё не начал его выполнять | Очередь тратит бюджет до исполнения SQL. | [QUEUE](#conditions), [С пулером](#ux13) | Делать очередь и стадию допуска наблюдаемыми, ограничивать ожидание и объяснять отказ; эффективность оценивать вместе с задержкой пользователя. |
| P2 | [UX14](#ux14) — Несколько таймаутов не складываются в понятный срок операции | Неясны срок ожидания и момент повтора. | [TIME](#conditions), [Все 18](#ux14) | Предоставить понятный бюджет и стадию ожидания с явным поведением при истечении; не выдавать настройки за абсолютный срок восстановления. |
| P2 | [UX15](#ux15) — Два входа в один кластер ведут себя по-разному | Разный клиентский контракт одного кластера. | [BRANCH](#conditions), [D3, I1, H3](#ux15) | Предоставлять единый понятный клиентский контракт; при нескольких входах явно определить их эквивалентность или различия. |
| P2 | [UX16](#ux16) — Приложение должно знать адреса нескольких PostgreSQL | Топология попадает в конфигурацию приложения. | [DSN](#conditions), [X0, E, H0](#ux16) | По возможности скрывать состав и смену primary за стабильным клиентским адресом, сохраняя наблюдаемые гарантии маршрута и его доступности. |
| P3 | [UX17](#ux17) — Похожие ошибки требуют принципиально разных действий | Труднее выбрать rollback/reconnect/retry. | [DIAG](#conditions), [Все 18](#ux17) | Выдавать диагностируемые ошибки со стадией и известным исходом, явно сохраняя «неизвестно»; документировать допустимые действия приложения. |

## 3. Карточки проблем

<a id="ux01"></a>

### UX01 · P0 — Подтверждённая запись может исчезнуть после переключения

**Приложение уже получило успешный COMMIT, но на новом primary изменения отсутствуют. Пользователь видит исчезнувший заказ, платёжную запись или результат другой завершённой операции.**

**Механизм и условия:** В базовом ASYNC ACK означает локальную устойчивость: выбранная для promotion standby могла ещё не получить WAL. Переключение выбирает одну историю; возврат старого primary через follow/rewind/reinitialize не объединяет автоматически потерянные записи с новой историей. Это допустимый компромисс ASYNC, а не установленный дефект реализации. [ASYNC](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Согласовать допустимую потерю данных; при необходимости выбрать более сильную политику ACK и допуска кандидатов. После расхождения сверять бизнес-состояние; внешний эффект мог сохраниться.

**Отличие от single PG:** У одиночного PG нет выбора отставшей копии при failover. Физическая утрата его диска — другой сценарий и не исключается.

**Требование к PGiraffe:** Для явно заданного класса отказов успешный ACK должен означать сохранение операции после переключения; ослабление гарантии должно быть явным.

**Основание:** [F01](scenario-catalog.ru.md#f01), [F10](scenario-catalog.ru.md#f10), [F14](scenario-catalog.ru.md#f14), [C03](scenario-catalog.ru.md#c03). K/D: [PG-COMMIT](sources.ru.md#pg-commit) [PG-WAL](sources.ru.md#pg-wal) [PAT-CANDIDATE](sources.ru.md#pat-candidate) [PAT-REJOIN](sources.ru.md#pat-rejoin). Последствие — A при указанных условиях.

<a id="ux02"></a>

### UX02 · P0 — После обрыва неизвестно, выполнилась ли операция; повтор может её продублировать

**Клиент не получил ответ COMMIT и не знает, сохранены ли изменения. Повтор запроса может создать вторую бизнес-операцию, а отказ от повтора — оставить пользователя без понятного результата.**

**Механизм и условия:** Ответ теряется до решения PG, во время sync wait или после commit; один EOF не различает эти окна. Пулеры и libpq reset не добавляют универсальную дедупликацию. В ASYNC отсутствие результата на новом primary не доказывает, что старый primary не исполнял операцию (UX01). [RESP](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Использовать идентификатор операции и результат, фиксируемые атомарно вместе с бизнес-изменением, если это предусмотрено приложением; выяснять исход до повтора. Отдельно согласовать внешние эффекты и срок хранения идентификаторов.

**Отличие от single PG:** Неопределённость потерянного ответа уже есть у одиночного PG. Кластер добавляет участки разрыва и выбор истории, но не создаёт саму проблему.

**Требование к PGiraffe:** Определить клиентский контракт выяснения исхода и безопасного повтора, включая честный статус «неизвестно»; не обещать exactly-once от одного наличия Raft.

**Основание:** [C01](scenario-catalog.ru.md#c01), [C02](scenario-catalog.ru.md#c02), [C03](scenario-catalog.ru.md#c03), [C05](scenario-catalog.ru.md#c05), [F08](scenario-catalog.ru.md#f08), [F09](scenario-catalog.ru.md#f09). K/D: [PG-COMMIT](sources.ru.md#pg-commit) [PG-RESET](sources.ru.md#pg-reset) [PG-RESULT](sources.ru.md#pg-result). Последствие — A при указанных условиях.

<a id="ux03"></a>

### UX03 · P0 — Отмена или таймаут не означают, что запись отменена

**Приложение сообщает пользователю об отмене, хотя операция могла завершиться и изменить данные. Особенно неожиданно ожидание синхронных реплик: отменяется ожидание, а локальный commit остаётся.**

**Механизм и условия:** Клиентский deadline не выполняет rollback; успешная отправка libpq Cancel не подтверждает результат отмены. В `SyncRepWaitForLSN` обработка `QueryCancelPending` выдаёт WARNING и прекращает ожидание без undo. Обычная SQL-отмена с `57014` — другой путь; читать нужно финальный результат и предупреждения. [CXL](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Различать отмену исполнения, прекращение ожидания ACK и потерянный ответ. Перед повтором проверить исход по UX02; не считать любое исключение доказанным rollback.

**Отличие от single PG:** Обычная отмена и deadline имеют эту границу уже у single PG; окно sync wait появляется при включении синхронной репликации.

**Требование к PGiraffe:** Явно различать результат операции и результат отмены; отмена ожидания не должна молча трактоваться как отсутствие записи или достижение требуемой межузловой устойчивости.

**Основание:** [U07](scenario-catalog.ru.md#u07), [C02](scenario-catalog.ru.md#c02), [C04](scenario-catalog.ru.md#c04), [F08](scenario-catalog.ru.md#f08). K/D: [PG-CANCEL](sources.ru.md#pg-cancel) [PG-SYNC](sources.ru.md#pg-sync) [PG-RESULT](sources.ru.md#pg-result). Последствие — A при указанных условиях.

<a id="ux04"></a>

### UX04 · P0* — Следующий запрос может получить другой контекст SQL-сессии

**Приложение рассчитывает на прежние настройки и объекты сессии, а после смены backend получает ошибку или работает в другом контексте. Если логика зависит от этого состояния, результат может оказаться неверным.**

**Механизм и условия:** В T backend может меняться между транзакциями; любой T в цепочке снимает общее обещание привязки к одной PG-сессии. Непереносимы произвольное состояние, session advisory locks, temp tables и held cursors; SQL PREPARE отличается от protocol Parse/Bind. При этом tracked GUC и protocol prepared имеют поддержку: например, PgBouncer 1.26.2 с PG18 отслеживает search_path. Это не запрет всех SET или prepared statements. [STATE](#conditions).

**Где:** [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Сверить функции приложения с матрицей совместимости; выбрать S либо состояние в пределах одной Tx и поддержанные механизмы виртуализации. Для LISTEN учитывать pinning и отдельный срок жизни; проверять ограничения P отдельно.

**Отличие от single PG:** У прямой неизменной PG-сессии backend сохраняется между Tx. Это дополнительное условие режима пула; в S без потери backend описанной смены нет.

**Требование к PGiraffe:** Для поддержанных функций сохранять заявленную семантику сессии; неподдержанные сочетания явно отклонять или документировать, не обещая молчаливую совместимость.

**Основание:** [U04](scenario-catalog.ru.md#u04), [U05](scenario-catalog.ru.md#u05), [U10](scenario-catalog.ru.md#u10), [U11](scenario-catalog.ru.md#u11), [U12](scenario-catalog.ru.md#u12), [U13](scenario-catalog.ru.md#u13), [X02](scenario-catalog.ru.md#x02). K/D: [OD-DETACH](sources.ru.md#od-detach) [OD-GUC](sources.ru.md#od-guc) [OD-PREP](sources.ru.md#od-prep) [OD-PREP-SQL](sources.ru.md#od-prep-sql) [PB-POOL](sources.ru.md#pb-pool) [PB-GUC](sources.ru.md#pb-guc) [PB-PREP](sources.ru.md#pb-prep) [PG-LOCK](sources.ru.md#pg-lock) [PG-CURSOR](sources.ru.md#pg-cursor) [PG-LISTEN](sources.ru.md#pg-listen). Последствие — A при указанных условиях.

[Матрица сессионных функций и P-ограничений](session-compatibility.ru.md) · [Непроверенные варианты O2/O6](#open-questions)

<a id="ux05"></a>

### UX05 · P0* — После успешной записи чтение может показать старые данные

**Пользователь сохранил изменение, обновил экран и не увидел его через RO-маршрут. Если приложение принимает такой ответ за последнее состояние, оно может принять неправильное бизнес-решение.**

**Механизм и условия:** Standby может отставать по replay; роль RO и балансировка не задают read-your-writes. `remote_apply` относится к выбранной sync-реплике, а не ко всем. Дополнительно действует snapshot: новый replay не обновляет уже удерживаемый снимок; в READ COMMITTED новый запрос может получить новый снимок. [RO](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Для критичных чтений выбрать primary с подходящим snapshot либо явно обеспечить causal/LSN-условие на выбранной копии. Для допустимо устаревших чтений явно зафиксировать этот контракт.

**Отличие от single PG:** Snapshot-ограничения есть и у single PG; межузловое отставание добавляется реплицированным кластером. Базовый RW-маршрут не объявлен отстающим RO-чтением.

**Требование к PGiraffe:** Определить наблюдаемые гарантии чтения, включая read-your-writes, и условия выбора копии; единый адрес не должен подменять контракт свежести.

**Основание:** [U14](scenario-catalog.ru.md#u14), [F03](scenario-catalog.ru.md#f03), [F10](scenario-catalog.ru.md#f10). K/D: [PG-WAL](sources.ru.md#pg-wal) [PG-SYNC](sources.ru.md#pg-sync) [PG-SNAPSHOT](sources.ru.md#pg-snapshot) [OD-TSA](sources.ru.md#od-tsa) [PB-HOST](sources.ru.md#pb-host). Последствие — A при указанных условиях.

<a id="ux06"></a>

### UX06 · P1 — После переключения приходится заново создавать сессию и повторять работу

**Смена primary не переносит выполняющийся запрос или открытую транзакцию на новый сервер. Приложению приходится переподключаться, восстанавливать контекст и разбираться с незавершённой работой.**

**Механизм и условия:** Потеря используемого PG backend уничтожает его session resources; активный backend failure может закрыть и связанного клиента пулера. `PQreset` создаёт новое соединение. COPY/частичный результат не возобновляется автоматически; LISTEN и locks требуют нового жизненного цикла. Detached клиенты другого пула не обязаны терять соединение. [LOSS](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Переподключиться, восстановить только необходимое состояние, выяснить COMMIT outcome и допустимо повторить целую операцию. Для длинного потока отдельно предусмотреть checkpoint/дедупликацию; после LISTEN reconnect перечитать устойчивое состояние.

**Отличие от single PG:** Потеря backend у single PG также обрывает сессию. Кластер быстрее может дать другую копию, но она не содержит прежнюю память сессии.

**Требование к PGiraffe:** Обеспечить предсказуемое переподключение и явно описать границы сохранения соединения, сессии, Tx и потоков; не выдавать новый endpoint за продолжение старой Tx.

**Основание:** [U05](scenario-catalog.ru.md#u05), [U08](scenario-catalog.ru.md#u08), [U10](scenario-catalog.ru.md#u10), [U11](scenario-catalog.ru.md#u11), [U12](scenario-catalog.ru.md#u12), [U13](scenario-catalog.ru.md#u13), [F01](scenario-catalog.ru.md#f01), [F02](scenario-catalog.ru.md#f02), [F08](scenario-catalog.ru.md#f08), [F09](scenario-catalog.ru.md#f09), [F14](scenario-catalog.ru.md#f14), [C05](scenario-catalog.ru.md#c05). K/D: [PG-RESET](sources.ru.md#pg-reset) [PG-LISTEN](sources.ru.md#pg-listen) [PG-CURSOR](sources.ru.md#pg-cursor) [OD-FAIL](sources.ru.md#od-fail) [PB-FAIL](sources.ru.md#pb-fail) [PAT-SWITCH](sources.ru.md#pat-switch). Последствие — A при указанных условиях.

<a id="ux07"></a>

### UX07 · P1 — Живой primary может перестать подтверждать записи из-за реплик

**Соединение с primary исправно, но COMMIT продолжает ждать подтверждений. Для пользователя система выглядит зависшей, хотя SQL уже мог зафиксироваться локально.**

**Механизм и условия:** В SYNC с `synchronous_commit=on` ACK зависит от нужной sync-копии; strict-политика не отключает требование при её отсутствии. Отказ одной standby не всегда блокирует работу: может быть выбрана другая пригодная копия. Пуловая очередь и DCS-кворум не являются этим ожиданием. [SYNC](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Ограничивать ожидание, различать sync stall и отказ primary, отслеживать итог операции. Автоматически повторять «зависший» COMMIT нельзя: см. UX02–UX03.

**Отличие от single PG:** У одиночного PG нет remote ACK; его локальные I/O и lock waits при этом также могут задерживать операцию.

**Требование к PGiraffe:** Явно задавать компромисс устойчивости и доступности; показывать ожидание согласования и не ослаблять гарантию незаметно для клиента.

**Основание:** [F03](scenario-catalog.ru.md#f03), [F10](scenario-catalog.ru.md#f10), [C02](scenario-catalog.ru.md#c02), [C04](scenario-catalog.ru.md#c04). K/D: [PG-COMMIT](sources.ru.md#pg-commit) [PG-SYNC](sources.ru.md#pg-sync) [PAT-CANDIDATE](sources.ru.md#pat-candidate). Последствие — A при указанных условиях.

<a id="ux08"></a>

### UX08 · P1 — При отказе primary работа ждёт действий администратора

**Исправная реплика есть, но новый primary автоматически не появляется. Пользователь ждёт ручного выбора истории и переключения; пулинг соединений эту паузу не устраняет.**

**Механизм и условия:** В X0/D1–D5 управляющего HA-controller нет; etcd в X0 не используется для управления. Оператор должен выбрать пригодную копию, прекратить старую writable-роль, выполнить promotion и организовать возврат узла. TSA лишь находит уже существующую роль. [MAN](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md).

**Действие приложения:** Ждать завершения процедуры и затем переподключаться по штатному маршруту. Не заставлять приложение самостоятельно назначать primary или писать на любой доступный PG.

**Отличие от single PG:** Single PG тоже не имеет автоматической замены. Здесь вторая копия есть, но отсутствие управляющего механизма не превращает её в доступный primary.

**Требование к PGiraffe:** При наличии допустимого кандидата штатное переключение не должно требовать ручного promotion; невозможность переключения должна иметь понятную причину.

**Основание:** [F01](scenario-catalog.ru.md#f01), [F02](scenario-catalog.ru.md#f02), [F14](scenario-catalog.ru.md#f14). K/D: [PG-PROMOTE](sources.ru.md#pg-promote) [PAT-DCS](sources.ru.md#pat-dcs) [ETCD-KV](sources.ru.md#etcd-kv) [OD-TSA](sources.ru.md#od-tsa) [PB-HOST](sources.ru.md#pb-host). Последствие — A при указанных условиях.

<a id="ux09"></a>

### UX09 · P1 — Новый primary уже готов, а клиентский маршрут ещё ведёт к старому

**Выбор нового primary завершился, но приложение продолжает получать ошибки через PgBouncer. В выбранной схеме доступ восстанавливается лишь после отдельного обновления назначения.**

**Механизм и условия:** Маршрут M означает update host оператором и RELOAD; в S старое соединение может сохраняться до освобождения, а раннее закрытие разрывает клиента. В parallel затронута B-ветка. Это не свойство всех поставок PgBouncer: дополнительная автоматизация может менять маршрут. В двух serial-схемах назначение PG выбирает Odyssey, поэтому M здесь не приписан им. [M](#conditions).

**Где:** [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md).

**Действие приложения:** Дождаться обновления маршрута, создать новую сессию и обработать прежний outcome. Различать готовность PG и готовность пути через пулер.

**Отличие от single PG:** У single PG нет переключения между копиями; смена адреса сервера там также требует обновления маршрута.

**Требование к PGiraffe:** Согласованно обеспечивать смену роли и восстановление клиентского маршрута без обязательного ручного шага в поддержанном сценарии.

**Основание:** [U02](scenario-catalog.ru.md#u02), [F01](scenario-catalog.ru.md#f01), [F02](scenario-catalog.ru.md#f02), [F13](scenario-catalog.ru.md#f13). K/D: [PB-HOST](sources.ru.md#pb-host) [PB-RELOAD](sources.ru.md#pb-reload) [PB-FAST](sources.ru.md#pb-fast) [PAT-ROLE](sources.ru.md#pat-role). Последствие — A при указанных условиях.

<a id="ux10"></a>

### UX10 · P1 — Проблема управляющего слоя может остановить доступ к исправной БД

**PG-хосты могут быть доступны, но запись прекращается или новый primary не выбирается из-за управляющих зависимостей. Пользователю недостаточно видеть, что сервер отвечает на TCP или SELECT.**

**Механизм и условия:** При недоступности DCS базовый Patroni (`failsafe_mode=false`, не paused) выполняет demotion primary. REST peers влияют на оценку кандидата и failsafe; отдельная REST-ошибка не обязана немедленно закрывать SQL. Failsafe продолжает существующего лидера только по своим условиям, а не выбирает нового без DCS. [CTL](#conditions).

**Где:** [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Использовать согласованный клиентский маршрут, ждать допустимого восстановления в пределах deadline, отличать управляющую недоступность от SQL-ошибки. Не обходить процедуру выборов.

**Отличие от single PG:** У single PG такого внешнего слоя координации нет. Неиспользуемый etcd в X0 не создаёт эту зависимость.

**Требование к PGiraffe:** Ясно описывать зависимость доступности от права лидера и показывать клиенту стадию восстановления; режимы продолжения работы должны иметь явные условия.

**Основание:** [F06](scenario-catalog.ru.md#f06), [F07](scenario-catalog.ru.md#f07), [F11](scenario-catalog.ru.md#f11), [F12](scenario-catalog.ru.md#f12). K/D: [PAT-DCSError](sources.ru.md#pat-dcserror) [PAT-DEMO](sources.ru.md#pat-demo) [PAT-PEER](sources.ru.md#pat-peer) [PAT-FAILSAFE](sources.ru.md#pat-failsafe) [PAT-CONSUL-LOCK](sources.ru.md#pat-consul-lock) [PAT-ETCD](sources.ru.md#pat-etcd). Последствие — A при указанных условиях.

<a id="ux11"></a>

### UX11 · P1 — Исправный PG-кластер недоступен из-за клиентской обвязки

**База продолжает работать, но отказ пулера или используемого сетевого участка лишает приложение доступа. Наличие нескольких PG не резервирует автоматически клиентскую точку входа.**

**Механизм и условия:** Базовый профиль имеет один вход каждого используемого типа без дополнительной frontend HA. В serial нужны оба звена; в parallel отказ одной ветки не обязан затронуть другую. Живой frontend при downstream failure также не сохраняет Tx. [HOP](#conditions).

**Где:** [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Переподключаться после восстановления или через заранее предусмотренный альтернативный вход; проверять исход отправленных writes. Переход на другую ветку создаёт новую сессию.

**Отличие от single PG:** При прямом single PG нет дополнительного pooler hop; его собственная сеть и endpoint всё равно могут отказать.

**Требование к PGiraffe:** Сохранение работоспособной копии должно сопровождаться доступным клиентским путём в заявленных доменах отказа; явно описывать резервирование точки входа.

**Основание:** [F04](scenario-catalog.ru.md#f04), [F08](scenario-catalog.ru.md#f08), [F09](scenario-catalog.ru.md#f09), [X02](scenario-catalog.ru.md#x02). K/D: [OD-FAIL](sources.ru.md#od-fail) [PB-FAIL](sources.ru.md#pb-fail) [PG-COMMIT](sources.ru.md#pg-commit). Последствие — A при указанных условиях.

<a id="ux12"></a>

### UX12 · P2 — Обновление обвязки может прервать сессию без отказа PostgreSQL

**Приложение теряет соединение во время обслуживания пулера, хотя PG-кластер не переключался. Поэтому reconnect и восстановление сессии нужны и для плановых работ.**

**Механизм и условия:** В изученной Odyssey online restart по умолчанию постепенно закрывает старые соединения между Tx. PgBouncer WAIT_FOR_CLIENTS ждёт ухода клиентов; принудительное завершение может их оборвать, а rolling-процедура требует дополнительных условий. Сам по себе любой RELOAD не объявлен разрывом всех соединений. [MAINT](#conditions).

**Где:** [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Поддерживать повторный вход и восстановление нужного состояния, учитывать период обслуживания. Не принимать слово graceful за сохранение сессии или перенос активной Tx.

**Отличие от single PG:** PG restart тоже прерывает сессии; отдельный пулер добавляет ещё один независимый цикл обслуживания.

**Требование к PGiraffe:** Определить клиентские гарантии обновления и drain, включая судьбу новых подключений, существующих сессий и открытых Tx.

**Основание:** [F05](scenario-catalog.ru.md#f05), [C05](scenario-catalog.ru.md#c05). K/D: [OD-RESTART](sources.ru.md#od-restart) [PB-RESTART](sources.ru.md#pb-restart) [PB-RELOAD](sources.ru.md#pb-reload) [PB-FAST](sources.ru.md#pb-fast). Последствие — A при указанных условиях.

<a id="ux13"></a>

### UX13 · P2 — Запрос ждёт соединения, хотя PostgreSQL ещё не начал его выполнять

**Пользователь видит медленную операцию или timeout из-за очереди к backend. Длинные транзакции и потоки удерживают ограниченные соединения и мешают остальным клиентам.**

**Механизм и условия:** Лимит выбранного пула — 20 backend на исследуемую пару db/user/endpoint, ожидание — 10s; это не общий лимит PG. T не освобождает backend внутри открытой Tx; S удерживает его дольше. В serial внешний слот может ждать внутренний пул; parallel имеет независимые очереди. [QUEUE](#conditions).

**Где:** [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Ограничивать параллелизм и длину Tx, различать получение соединения и выполнение SQL; применять ограниченные повторы. Не считать каждый pool timeout медленным запросом PG.

**Отличие от single PG:** Прямой PG также ограничен ресурсами и max_connections, но не имеет этой внешней пуловой очереди.

**Требование к PGiraffe:** Делать очередь и стадию допуска наблюдаемыми, ограничивать ожидание и объяснять отказ; эффективность оценивать вместе с задержкой пользователя.

**Основание:** [U03](scenario-catalog.ru.md#u03), [U08](scenario-catalog.ru.md#u08), [U09](scenario-catalog.ru.md#u09), [F15](scenario-catalog.ru.md#f15), [X02](scenario-catalog.ru.md#x02). K/D: [OD-ATTACH](sources.ru.md#od-attach) [OD-DETACH](sources.ru.md#od-detach) [PB-TIMEOUT](sources.ru.md#pb-timeout) [PB-POOL](sources.ru.md#pb-pool). Последствие — A при указанных условиях.

<a id="ux14"></a>

### UX14 · P2 — Несколько таймаутов не складываются в понятный срок операции

**Приложение ограничило один этап, но продолжает ждать другой: connect, свободный backend, SQL или переключение. Пользователю трудно понять, сколько ждать и можно ли уже повторять действие.**

**Механизм и условия:** libpq connect_timeout относится к отдельным попыткам, а не ко всему recovery; pool wait и PG statement_timeout — разные таймеры. DCS, обнаружение, promotion, маршрут и восстановление сессии добавляют этапы. Из суммы выбранных параметров не следует доказанный RTO; локальный deadline не прекращает серверную работу (UX03). [TIME](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Вести общий бюджет операции и ограниченные reconnect/retry с учётом уже потраченного времени. После истечения бюджета отдельно определить исход записи.

**Отличие от single PG:** У single PG тоже есть несколько таймеров; кластер добавляет роли, маршруты и управляющее восстановление, а пулеры — дополнительные ожидания.

**Требование к PGiraffe:** Предоставить понятный бюджет и стадию ожидания с явным поведением при истечении; не выдавать настройки за абсолютный срок восстановления.

**Основание:** [U01](scenario-catalog.ru.md#u01), [U03](scenario-catalog.ru.md#u03), [U07](scenario-catalog.ru.md#u07), [F01](scenario-catalog.ru.md#f01), [F13](scenario-catalog.ru.md#f13), [F15](scenario-catalog.ru.md#f15), [C05](scenario-catalog.ru.md#c05). K/D: [PG-CONNECT](sources.ru.md#pg-connect) [OD-CONFIG](sources.ru.md#od-config) [PB-TIMEOUT](sources.ru.md#pb-timeout) [PB-RETRY](sources.ru.md#pb-retry) [PAT-ROLE](sources.ru.md#pat-role). Последствие — A при указанных условиях.

<a id="ux15"></a>

### UX15 · P2 — Два входа в один кластер ведут себя по-разному

**Одно приложение уже восстановило доступ через Odyssey, а другое ещё не работает через PgBouncer. Переключение между адресами не продолжает прежнюю сессию или транзакцию.**

**Механизм и условия:** В выбранном parallel-профиле O-ветка использует TSA, B-ветка — маршрут M; очереди и режимы каждой ветки независимы. Нет общего атомарного переключения endpoints и автоматического переноса клиента между продуктами. Здесь не подразумевается serial-путь. [BRANCH](#conditions).

**Где:** [D3](pg-parallel-manual/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md).

**Действие приложения:** Знать контракт выбранного входа и заново проходить connect/session setup при смене ветки. Заранее определить политику выбора адреса и outcome-check.

**Отличие от single PG:** У прямого single PG нет двух разных клиентских слоёв к одной системе.

**Требование к PGiraffe:** Предоставлять единый понятный клиентский контракт; при нескольких входах явно определить их эквивалентность или различия.

**Основание:** [U01](scenario-catalog.ru.md#u01), [U02](scenario-catalog.ru.md#u02), [F04](scenario-catalog.ru.md#f04), [F13](scenario-catalog.ru.md#f13), [X02](scenario-catalog.ru.md#x02). K/D: [OD-TSA](sources.ru.md#od-tsa) [PB-HOST](sources.ru.md#pb-host) [PB-RELOAD](sources.ru.md#pb-reload) [PG-RESET](sources.ru.md#pg-reset). Последствие — A при указанных условиях.

<a id="ux16"></a>

### UX16 · P2 — Приложение должно знать адреса нескольких PostgreSQL

**Вместо одного серверного адреса приложение получает список PG-узлов и правила выбора primary. Изменение состава или устаревший DSN может усложнить новые подключения.**

**Механизм и условия:** В выбранном direct-профиле libpq сам перебирает pg1/pg2/pg3 с `target_session_attrs=read-write` при новом connect. Это уже автоматический выбор, но список адресов остаётся конфигурацией приложения; открытый socket не следует за новым primary. Отдельный service endpoint здесь не добавлен. [DSN](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md).

**Действие приложения:** Поддерживать актуальный DSN и параметры выбора, создавать новое соединение после отказа. Не реализовывать собственные выборы лидера вместо libpq/controller.

**Отличие от single PG:** Single PG также требует адреса сервера, но не списка взаимозаменяемых копий и выбора между их ролями.

**Требование к PGiraffe:** По возможности скрывать состав и смену primary за стабильным клиентским адресом, сохраняя наблюдаемые гарантии маршрута и его доступности.

**Основание:** [U01](scenario-catalog.ru.md#u01), [U02](scenario-catalog.ru.md#u02), [F01](scenario-catalog.ru.md#f01), [F13](scenario-catalog.ru.md#f13), [C05](scenario-catalog.ru.md#c05). K/D: [PG-CONNECT](sources.ru.md#pg-connect) [PG-RESET](sources.ru.md#pg-reset). Последствие — A при указанных условиях.

<a id="ux17"></a>

### UX17 · P3 — Похожие ошибки требуют принципиально разных действий

**Приложение видит ERROR, timeout или разрыв, но для одного случая нужен rollback, для другого — reconnect, а для третьего — проверка COMMIT. Неправильная классификация затягивает восстановление или приводит к опасному повтору.**

**Механизм и условия:** SQLSTATE PG, сообщения пулера и локальные ошибки libpq имеют разные источники; при обрыве SQLSTATE может отсутствовать. `25P02` — уже aborted Tx, `40001`/`40P01` требуют политики повтора целой Tx; `08P01` у PgBouncer может быть собственным кодом ошибки. Через пулер отдельно возможны frontend auth, downstream auth и очередь. [DIAG](#conditions).

**Где:** [X0](pg-etcd-unconsumed/user-experience.ru.md), [D1](pg-odyssey-manual/user-experience.ru.md), [D2](pg-pgbouncer-manual/user-experience.ru.md), [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md), [E](patroni-etcd-direct/user-experience.ru.md), [F](patroni-etcd-odyssey/user-experience.ru.md), [G](patroni-etcd-pgbouncer/user-experience.ru.md), [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md), [H0](patroni-consul-direct/user-experience.ru.md), [H1](patroni-consul-odyssey/user-experience.ru.md), [H2](patroni-consul-pgbouncer/user-experience.ru.md), [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md).

**Действие приложения:** Классифицировать источник, стадию и определённость результата; читать PGresult и warnings, применять rollback/reconnect/retry по причине. Ошибки C libpq не выдавать за конкретные исключения Java/Python.

**Отличие от single PG:** Различать ошибки нужно и у single PG. Кластер и пулеры добавляют источники и этапы; P3 относится к диагностической нагрузке, а ошибки повторов уже учтены в UX02–UX03.

**Требование к PGiraffe:** Выдавать диагностируемые ошибки со стадией и известным исходом, явно сохраняя «неизвестно»; документировать допустимые действия приложения.

**Основание:** [U01](scenario-catalog.ru.md#u01), [U03](scenario-catalog.ru.md#u03), [U06](scenario-catalog.ru.md#u06), [U07](scenario-catalog.ru.md#u07), [U09](scenario-catalog.ru.md#u09), [F08](scenario-catalog.ru.md#f08), [F09](scenario-catalog.ru.md#f09), [F15](scenario-catalog.ru.md#f15). K/D: [PG-CODES](sources.ru.md#pg-codes) [PG-ERROR](sources.ru.md#pg-error) [PG-RESULT](sources.ru.md#pg-result) [PB-ERROR](sources.ru.md#pb-error) [PB-TIMEOUT](sources.ru.md#pb-timeout) [OD-FAIL](sources.ru.md#od-fail) [PB-AUTH](sources.ru.md#pb-auth) [OD-AUTH](sources.ru.md#od-auth). Последствие — A при указанных условиях.

## 4. Применимость по конфигурациям

<a id="conditions"></a>

### Условия и обозначения

Код в ячейке означает условную применимость; «—» — отсутствие именно этого механизма в выбранном профиле, а не отсутствие всех ошибок. `(branch)` — используемая ветка parallel, для M только B; `(chain)` — одно/оба звена serial. Код условия связан с карточкой: например, LOSS не означает потерю данных, а RESP не доказывает rollback.

| Код | Обязательное условие / исключения |
| --- | --- |
| ASYNC | ASYNC + потеря/изоляция primary + promotion копии без подтверждённой записи. К SYNC со всеми выполненными условиями не переносится; forced promotion, отмена sync wait и потеря всех носителей ACK — отдельные границы. |
| RESP | Запрос/COMMIT отправлен, окончательный ответ не получен; любой режим репликации и пула. Нормальный успех без разрыва этим пунктом не объявлен неопределённым. |
| CXL | Deadline или Cancel во время выполнения; специальная ветка C04 — только при SYNC wait после local commit. Эффективная обычная SQL-отмена с ERROR имеет другой исход. |
| STATE | T на используемой ветке или изученном звене serial + зависимость от неподдержанного cross-Tx состояния. В O→B внутренний fixed-host B остаётся S, T-вариант относится к внешнему O; для обоих serial сохраняется O1. S/S без потери backend исключён. Для PB/P установлен запрет transaction blocks; полный контракт Odyssey/P остаётся O6. |
| RO | Отдельно настроенный RO-маршрут + требование свежести, которое он не обеспечивает. База RW-only, поэтому RO — вариант, не утверждение о каждом SELECT. ASYNC lag, remote_apply и isolation/snapshot рассматриваются раздельно. |
| LOSS | Потеря используемого PG backend/сессии или его остановка при смене роли; затронутая работа, а не все клиенты всех пулов. Режим T не переносит открытую Tx. |
| SYNC | SYNC-вариант, synchronous_commit=on и нет нужного ACK. Patroni strict=true; manual использует заданный FIRST 1. ASYNC без такого ожидания исключён. |
| MAN | Manual-профили X0/D1–D5: нет другого HA-controller, primary потерян или меняется роль. Неиспользуемый etcd не назначает primary. |
| M | Только выбранный M-route. В D3/I1/H3 — B-ветка; O-ветка имеет TSA. В O→B и B→O serial маршрут PG выбирает Odyssey: этим строкам M не приписан. |
| CTL | Patroni + используемый etcd/Consul, непригодная authority/candidate-связность; в базе failsafe=false, paused off, watchdog off. Не каждое REST-событие останавливает PG; глобальный safety verdict остаётся O4. |
| HOP | Отказ используемого pooler/hop при выбранном единственном входе этого типа. Parallel: только затронутая ветка; serial: любое необходимое звено. Дополнительная frontend HA не подразумевается. |
| MAINT | Restart/upgrade либо изменение маршрута с закрытием соединений; не любой RELOAD. В parallel — обслуживаемая ветка; в serial — любой используемый пулер. Точный общий handoff двух продуктов не доказан. |
| QUEUE | Пул занят или downstream медленный; запрос ещё ждёт admission, либо длинная Tx удерживает ресурс. Parallel: очередь выбранной ветки; serial: потенциально вложенные очереди. Прямой PG не имеет этой очереди. |
| TIME | Задействовано несколько попыток/этапов connect, восстановления или выполнения; overall deadline ведёт приложение. Это не утверждение, что всякая операция превышает свой deadline. |
| BRANCH | Только parallel с двумя независимыми endpoints и выбранными O/TSA и B/M. К двум serial-порядкам не применяется. |
| DSN | Только выбранный direct libpq multi-host профиль без дополнительного стабильного service endpoint; касается состава DSN и новых подключений, не ручных выборов лидера приложением. |
| DIAG | Ошибка/ожидание уже возникли: требуется классификация причины. Через пулер добавляются источники; в direct остаются PG/libpq и этапы role recovery. P3 оценивает разбор причины, не тяжесть каждого исходного отказа. |

Составы и точные пути подключения — в заголовках досье; здесь те же ID, что в [реестре](README.ru.md). Все 18 профилей представлены ниже. Досье manual с неиспользуемым etcd и объединённые overlays сохраняют условия исходного реестра; незаполненный Patroni без выбранного DCS не превращён в рабочую девятнадцатую конфигурацию.

### Ручное управление / неиспользуемый etcd

| Проблема | [X0](pg-etcd-unconsumed/user-experience.ru.md) | [D1](pg-odyssey-manual/user-experience.ru.md) | [D2](pg-pgbouncer-manual/user-experience.ru.md) | [D3](pg-parallel-manual/user-experience.ru.md) | [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md) | [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md) |
| --- | --- | --- | --- | --- | --- | --- |
| <a id="matrix-ux01"></a> [UX01](#ux01) | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC |
| <a id="matrix-ux02"></a> [UX02](#ux02) | RESP | RESP | RESP | RESP | RESP | RESP |
| <a id="matrix-ux03"></a> [UX03](#ux03) | CXL | CXL | CXL | CXL | CXL | CXL |
| <a id="matrix-ux04"></a> [UX04](#ux04) | — | STATE | STATE | STATE(branch) | STATE(chain) | STATE(chain) |
| <a id="matrix-ux05"></a> [UX05](#ux05) | RO | RO | RO | RO | RO | RO |
| <a id="matrix-ux06"></a> [UX06](#ux06) | LOSS | LOSS | LOSS | LOSS | LOSS | LOSS |
| <a id="matrix-ux07"></a> [UX07](#ux07) | SYNC | SYNC | SYNC | SYNC | SYNC | SYNC |
| <a id="matrix-ux08"></a> [UX08](#ux08) | MAN | MAN | MAN | MAN | MAN | MAN |
| <a id="matrix-ux09"></a> [UX09](#ux09) | — | — | M | M(branch) | — | — |
| <a id="matrix-ux10"></a> [UX10](#ux10) | — | — | — | — | — | — |
| <a id="matrix-ux11"></a> [UX11](#ux11) | — | HOP | HOP | HOP(branch) | HOP(chain) | HOP(chain) |
| <a id="matrix-ux12"></a> [UX12](#ux12) | — | MAINT | MAINT | MAINT(branch) | MAINT(chain) | MAINT(chain) |
| <a id="matrix-ux13"></a> [UX13](#ux13) | — | QUEUE | QUEUE | QUEUE(branch) | QUEUE(chain) | QUEUE(chain) |
| <a id="matrix-ux14"></a> [UX14](#ux14) | TIME | TIME | TIME | TIME | TIME | TIME |
| <a id="matrix-ux15"></a> [UX15](#ux15) | — | — | — | BRANCH | — | — |
| <a id="matrix-ux16"></a> [UX16](#ux16) | DSN | — | — | — | — | — |
| <a id="matrix-ux17"></a> [UX17](#ux17) | DIAG | DIAG | DIAG | DIAG | DIAG | DIAG |

### Patroni + etcd

| Проблема | [E](patroni-etcd-direct/user-experience.ru.md) | [F](patroni-etcd-odyssey/user-experience.ru.md) | [G](patroni-etcd-pgbouncer/user-experience.ru.md) | [I1](patroni-etcd-parallel/user-experience.ru.md) | [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md) | [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [UX01](#ux01) | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC |
| [UX02](#ux02) | RESP | RESP | RESP | RESP | RESP | RESP |
| [UX03](#ux03) | CXL | CXL | CXL | CXL | CXL | CXL |
| [UX04](#ux04) | — | STATE | STATE | STATE(branch) | STATE(chain) | STATE(chain) |
| [UX05](#ux05) | RO | RO | RO | RO | RO | RO |
| [UX06](#ux06) | LOSS | LOSS | LOSS | LOSS | LOSS | LOSS |
| [UX07](#ux07) | SYNC | SYNC | SYNC | SYNC | SYNC | SYNC |
| [UX08](#ux08) | — | — | — | — | — | — |
| [UX09](#ux09) | — | — | M | M(branch) | — | — |
| [UX10](#ux10) | CTL | CTL | CTL | CTL | CTL | CTL |
| [UX11](#ux11) | — | HOP | HOP | HOP(branch) | HOP(chain) | HOP(chain) |
| [UX12](#ux12) | — | MAINT | MAINT | MAINT(branch) | MAINT(chain) | MAINT(chain) |
| [UX13](#ux13) | — | QUEUE | QUEUE | QUEUE(branch) | QUEUE(chain) | QUEUE(chain) |
| [UX14](#ux14) | TIME | TIME | TIME | TIME | TIME | TIME |
| [UX15](#ux15) | — | — | — | BRANCH | — | — |
| [UX16](#ux16) | DSN | — | — | — | — | — |
| [UX17](#ux17) | DIAG | DIAG | DIAG | DIAG | DIAG | DIAG |

### Patroni + Consul

| Проблема | [H0](patroni-consul-direct/user-experience.ru.md) | [H1](patroni-consul-odyssey/user-experience.ru.md) | [H2](patroni-consul-pgbouncer/user-experience.ru.md) | [H3](patroni-consul-parallel/user-experience.ru.md) | [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md) | [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [UX01](#ux01) | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC |
| [UX02](#ux02) | RESP | RESP | RESP | RESP | RESP | RESP |
| [UX03](#ux03) | CXL | CXL | CXL | CXL | CXL | CXL |
| [UX04](#ux04) | — | STATE | STATE | STATE(branch) | STATE(chain) | STATE(chain) |
| [UX05](#ux05) | RO | RO | RO | RO | RO | RO |
| [UX06](#ux06) | LOSS | LOSS | LOSS | LOSS | LOSS | LOSS |
| [UX07](#ux07) | SYNC | SYNC | SYNC | SYNC | SYNC | SYNC |
| [UX08](#ux08) | — | — | — | — | — | — |
| [UX09](#ux09) | — | — | M | M(branch) | — | — |
| [UX10](#ux10) | CTL | CTL | CTL | CTL | CTL | CTL |
| [UX11](#ux11) | — | HOP | HOP | HOP(branch) | HOP(chain) | HOP(chain) |
| [UX12](#ux12) | — | MAINT | MAINT | MAINT(branch) | MAINT(chain) | MAINT(chain) |
| [UX13](#ux13) | — | QUEUE | QUEUE | QUEUE(branch) | QUEUE(chain) | QUEUE(chain) |
| [UX14](#ux14) | TIME | TIME | TIME | TIME | TIME | TIME |
| [UX15](#ux15) | — | — | — | BRANCH | — | — |
| [UX16](#ux16) | DSN | — | — | — | — | — |
| [UX17](#ux17) | DIAG | DIAG | DIAG | DIAG | DIAG | DIAG |

### Проверка сценариев без искусственного умножения проблем

Ниже — трассировка всех 36 классов, а не объявление каждого штатного сценария дефектом. U04/U05 в поддержанном S проходят штатно; ссылка показывает, где возникает дополнительное ограничение. Для неприменимых механизмов действует исходная coverage-matrix. X01 оставлен O4; для X02 подтверждённые структурные последствия отделены от O1.

| Сценарий | Связанные проблемы / граница |
| --- | --- |
| [U01](scenario-catalog.ru.md#u01) | [UX14](#ux14), [UX16](#ux16), [UX17](#ux17) |
| [U02](scenario-catalog.ru.md#u02) | [UX08](#ux08), [UX09](#ux09), [UX15](#ux15), [UX16](#ux16) |
| [U03](scenario-catalog.ru.md#u03) | [UX13](#ux13), [UX14](#ux14), [UX17](#ux17) |
| [U04](scenario-catalog.ru.md#u04) | [UX04](#ux04) |
| [U05](scenario-catalog.ru.md#u05) | [UX04](#ux04), [UX06](#ux06) |
| [U06](scenario-catalog.ru.md#u06) | [UX17](#ux17) |
| [U07](scenario-catalog.ru.md#u07) | [UX03](#ux03), [UX14](#ux14), [UX17](#ux17) |
| [U08](scenario-catalog.ru.md#u08) | [UX06](#ux06), [UX13](#ux13) |
| [U09](scenario-catalog.ru.md#u09) | [UX13](#ux13), [UX17](#ux17) |
| [U10](scenario-catalog.ru.md#u10) | [UX04](#ux04), [UX06](#ux06) |
| [U11](scenario-catalog.ru.md#u11) | [UX04](#ux04), [UX06](#ux06) |
| [U12](scenario-catalog.ru.md#u12) | [UX04](#ux04), [UX06](#ux06) |
| [U13](scenario-catalog.ru.md#u13) | [UX04](#ux04), [UX06](#ux06) |
| [U14](scenario-catalog.ru.md#u14) | [UX05](#ux05) |
| [F01](scenario-catalog.ru.md#f01) | [UX01](#ux01), [UX02](#ux02), [UX06](#ux06), [UX08](#ux08), [UX09](#ux09), [UX14](#ux14), [UX16](#ux16) |
| [F02](scenario-catalog.ru.md#f02) | [UX06](#ux06), [UX08](#ux08), [UX09](#ux09) |
| [F03](scenario-catalog.ru.md#f03) | [UX05](#ux05), [UX07](#ux07) |
| [F04](scenario-catalog.ru.md#f04) | [UX11](#ux11), [UX15](#ux15) |
| [F05](scenario-catalog.ru.md#f05) | [UX12](#ux12) |
| [F06](scenario-catalog.ru.md#f06) | [UX10](#ux10) |
| [F07](scenario-catalog.ru.md#f07) | [UX10](#ux10) |
| [F08](scenario-catalog.ru.md#f08) | [UX02](#ux02), [UX03](#ux03), [UX06](#ux06), [UX11](#ux11), [UX17](#ux17) |
| [F09](scenario-catalog.ru.md#f09) | [UX02](#ux02), [UX06](#ux06), [UX11](#ux11), [UX17](#ux17) |
| [F10](scenario-catalog.ru.md#f10) | [UX01](#ux01), [UX05](#ux05), [UX07](#ux07) |
| [F11](scenario-catalog.ru.md#f11) | [UX10](#ux10) |
| [F12](scenario-catalog.ru.md#f12) | [UX10](#ux10) |
| [F13](scenario-catalog.ru.md#f13) | [UX09](#ux09), [UX14](#ux14), [UX15](#ux15), [UX16](#ux16) |
| [F14](scenario-catalog.ru.md#f14) | [UX01](#ux01), [UX06](#ux06), [UX08](#ux08) |
| [F15](scenario-catalog.ru.md#f15) | [UX13](#ux13), [UX14](#ux14), [UX17](#ux17) |
| [C01](scenario-catalog.ru.md#c01) | [UX02](#ux02) |
| [C02](scenario-catalog.ru.md#c02) | [UX02](#ux02), [UX03](#ux03), [UX07](#ux07) |
| [C03](scenario-catalog.ru.md#c03) | [UX01](#ux01), [UX02](#ux02) |
| [C04](scenario-catalog.ru.md#c04) | [UX03](#ux03), [UX07](#ux07) |
| [C05](scenario-catalog.ru.md#c05) | [UX02](#ux02), [UX06](#ux06), [UX12](#ux12), [UX14](#ux14), [UX16](#ux16) |
| [X01](scenario-catalog.ru.md#x01) | [O4](#open-questions) |
| [X02](scenario-catalog.ru.md#x02) | [UX04](#ux04), [UX11](#ux11), [UX13](#ux13), [UX15](#ux15); [O1](#open-questions) |

<a id="open-questions"></a>

## 5. Что пока не является установленной проблемой

Сохраняем [O1–O6 из исходного покрытия](coverage-matrix.ru.md#открытые-вопросы-и-способ-закрытия). Им не назначен приоритет установленного дефекта: отсутствие доказательства совместимости не доказывает её нарушение.

| O | Что известно | Чего недостаточно для вывода |
| --- | --- | --- |
| O1 | Два звена и очереди существуют; S/S affinity выводится из двух закреплений. | Не установлена полная совместимость точных auth/TLS, Cancel, startup/GUC, prepared и COPY между двумя бинарными продуктами. Не утверждаем, что они обязательно ломаются. |
| O2 | Есть tracked GUC/protocol-cache и известные backend-local ресурсы. | Нет полного доказательства всех GUC/SET ROLE/savepoint/extension combinations; не заявляем установленное смешение контекстов для любого SET. |
| O3 | Известны отдельные таймеры и источники сообщений. | Нет измеренных RTO/latency, частот проблем, точных transport errors всех драйверов или рейтинга скорости. C libpq не заменён выдуманным ORM. |
| O4 | Изучены authority, WAL ACK и routing отдельно. | Нет глобального доказательства всех частичных связностей и combined failures; watchdog=off не объявлен доказанным split-brain. Нельзя из одного health check вывести линеаризуемость или её нарушение. |
| O5 | Альтернативный DCS здесь — Consul. | Другие DCS, deprecated Raft DCS, managed-сервисы и дополнительные HAProxy/VIP-композиции требуют своих условий; M-route не обобщён на них. |
| O6 | Odyssey parser принимает P; PgBouncer документирует запрет transaction blocks в P. | Не доказано полное равенство Odyssey/P и PgBouncer/P или весь pipeline/error-recovery cross-product. |

Различаем повторяющиеся симптомы: UX01 — сохранность выбранной истории; UX02 — знание исхода; UX03 — семантика отмены; UX06 — жизнь backend; UX08 — создание primary; UX09 — маршрут к нему; UX11 — доступность клиентского слоя; UX13 — очередь; UX14 — общий бюджет; UX17 — распознавание причины. Один инцидент может затронуть несколько пунктов, но ни один не засчитывается как несколько независимых потерь данных.

Требования сформулированы как поведение и гарантии для дальнейшего проектирования. Здесь не выбраны отдельный WAL, два журнала, тип прокси или конкретная реализация Raft. Устранение одной проблемы не доказывает устранение остальных.
