# Отказоустойчивый кластер PostgreSQL: компоненты и варианты архитектуры

[English](architecture-overview.md) · [Задача №2](../tasks.ru.md#2-исследовать-пользовательский-путь-в-существующем-ha-стеке-postgresql) · [Продуктовые принципы](../../project-principles.ru.md)

**Проверено:** 2026-12-22. **Метод:** статическая сверка ключевых механизмов по реальным исходникам, официальной документации и upstream-тестам. Изученные ревизии:

| Проект | Версия / основание выбора | Commit |
| --- | --- | --- |
| PostgreSQL | `REL_18_7`; проверены файлы репликации, recovery, commit и libpq | [f5c41f6681c9](https://github.com/postgres/postgres/tree/f5c41f6681c910b3f69951bf6fb97c6d74605d25) |
| Patroni | Тег `v5.0.0` | [b9178e7f15ac](https://github.com/patroni/patroni/tree/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec) |
| etcd | Тег `v3.6.0` | [f5d605a93abe](https://github.com/etcd-io/etcd/tree/f5d605a93abe2fdfa13880aab0f1f3a4203628dd) |
| Odyssey | Снимок `master`; файл `VERSION` содержит `1.7.0-rc1`, а не обозначение стабильного релиза | [1c1188e082ec](https://github.com/yandex/odyssey/tree/1c1188e082ec0683ad5c1e78a136371f911df046) |
| PgBouncer | Тег `pgbouncer_1_26_2` | [b346c7d623d5](https://github.com/pgbouncer/pgbouncer/tree/b346c7d623d50fd0e681ef4b9fded0da249a2d78) |

Документация: PostgreSQL 18, Patroni `latest` (5.0.0 на дату проверки), etcd 3.6, справочники пулеров. Если документация и код расходятся, ниже указан механизм закреплённой ревизии. Это не проверенная совместная поставка: продукты не собирались, стенд и тесты не запускались. Карта доказательств — §10.

## 1. Предмет исследования и главный вывод

**PostgreSQL, Patroni, etcd, Odyssey и PgBouncer — набор компонентов разных слоёв, из которого собирают разные конфигурации. Все пять одновременно не обязательны.**

В рамках задачи №2 исследуем три связанных механизма:

1. **Данные:** кто исполняет SQL, хранит данные и переносит WAL между копиями PostgreSQL.
2. **Управление:** кто определяет право узла быть primary, запускает переключение и возвращает бывший primary в кластер.
3. **Клиентский доступ:** кто находит действующий primary, принимает подключения и управляет пулом серверных соединений.

Цель — установить, из каких компонентов складывается пользовательский путь, а затем сравнить его с одиночным PostgreSQL: обычная работа, смена primary, состояние соединений и сессий, исход транзакций и действия приложения. Дополнительно оцениваем сложность развёртывания и сопровождения по [продуктовым принципам](../../project-principles.ru.md).

Здесь **кластер PostgreSQL** означает несколько связанных PG-серверов одной реплицируемой системы. Один PostgreSQL с пулером — допустимая конфигурация доступа, но дополнительной копии данных для failover она не создаёт. Состав компонентов сам по себе ещё не устанавливает гарантии доступности или сохранности данных.

## 2. Ответственность пяти компонентов

| Компонент | Слой и конкретная функция | Чего его наличие само по себе не обеспечивает |
| --- | --- | --- |
| **PostgreSQL** | Исполняет SQL и транзакции, хранит страницы, генерирует WAL. В рассматриваемой физической репликации primary передаёт WAL, standby принимает и воспроизводит его | Встроенной полной системы обнаружения отказа и автоматического выбора нового primary |
| **Patroni** | Агент управления локальным PG и участник общей координации через DCS: bootstrap, роли, promotion, failover/switchover и возврат узлов | SQL-прокси, пул соединений или отдельный транспорт WAL |
| **etcd** | Распределённое хранилище координации — DCS, Distributed Configuration Store. Хранит используемые Patroni управляющие ключи, состояние и конфигурацию | Репликации данных PostgreSQL, promotion без управляющего ПО или маршрутизации SQL |
| **Odyssey** | PostgreSQL-прокси и пулер. Переиспользует backend-соединения; в соответствующих версиях выбирает сервер по заданным атрибутам роли | Создания реплик, назначения нового primary и переноса выполняющейся транзакции на другой PG |
| **PgBouncer** | PostgreSQL-прокси и пулер с несколькими режимами привязки клиента к backend-сессии | Управления ролями PG или автоматического восстановления серверной сессии после потери PG |

Основания по слоям: [PostgreSQL: физическая репликация](https://www.postgresql.org/docs/18/warm-standby.html), [PostgreSQL: границы встроенного failover](https://www.postgresql.org/docs/18/warm-standby-failover.html), [Patroni: управление PostgreSQL](https://patroni.github.io/latest/faq.html#comparison-with-other-ha-solutions), [Odyssey: pooling](https://pg-odyssey.tech/features/pooling.html), [PgBouncer: режимы пула](https://www.pgbouncer.org/features.html).

### 2.1. Patroni: зачем нужен управляющий компонент

**Patroni — внешняя HA-система для PostgreSQL, реализованная агентами на Python рядом с управляемыми PG-серверами.** Через DCS агенты координируют право быть primary и управляют жизненным циклом PG: инициализацией, конфигурацией, promotion и возвратом узлов. Его задача — автоматизировать согласованную смену ролей: выбрать пригодную standby, перевести её в primary, прекратить работу прежнего primary в этой роли и организовать его возврат как реплики. Передачу WAL и recovery выполняет PostgreSQL. [Координация promotion](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324), [управление локальным PG](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/postgresql/__init__.py#L1302).

### 2.2. Odyssey и PgBouncer: назначение и различия

**Оба — внешние PostgreSQL-прокси и пулеры на C:** принимают клиентские подключения, управляют отдельными соединениями к PG и переиспользуют их, ограничивая число backend-соединений.

**Odyssey — пулер и маршрутизатор с настраиваемыми worker-потоками и выбором backend по роли через TSA. PgBouncer — пулер с основным событийным циклом Libevent в каждом процессе и выбором backend по настроенному адресу или списку адресов.**

Сравнение относится к закреплённым выше ревизиям:

| Аспект | Odyssey | PgBouncer |
| --- | --- | --- |
| **Параллелизм** | Несколько worker-потоков одного процесса с общими пулами | Основная обработка соединений — один event loop на процесс; использование нескольких CPU-ядер организуют несколькими экземплярами |
| **Выбор primary для новых привязок к backend** | TSA проверяет recovery-роль и позволяет выбрать подходящий endpoint; точная семантика — §6 | В 1.26.2 нет TSA; список hosts не различает primary и standby. Маршрут к primary поддерживается отдельно |
| **Маршрутизация по SQL** | В изученной RC-ревизии есть отдельный режим `auto_route_ro_on_standby` с ограничениями (§6) | В 1.26.2 нет аналогичного встроенного разделения SQL на чтения и записи |

Основание различий: [worker pool Odyssey](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/include/worker_pool.h#L29), [событийный цикл PgBouncer](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/main.c#L868), [масштабирование экземплярами](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/doc/config.md#L1167); механизмы маршрутизации разобраны в §6. Ни один пулер не заменяет Patroni в назначении primary; режим пула отдельно определяет совместимость с состоянием PG-сессии (§7).

### 2.3. Понимание ролей PG: управление, обнаружение и маршрутизация

**Для работы с реплицированным кластером разделяем три способности: распознавать primary/standby, управлять сменой ролей и выбирать сервер для клиентского подключения.** Они реализованы разными компонентами. Таблица относится к закреплённым выше ревизиям и их встроенным механизмам.

| Компонент | Различает primary и standby PostgreSQL? | Управляет сменой ролей PG? | Направляет клиентские подключения к primary? |
| --- | --- | --- | --- |
| **Patroni** | **Да:** отслеживает состояние управляемых PG, их роли и прогресс репликации, использует DCS и статусы других агентов | **Да:** выбирает пригодного кандидата, организует promotion, demotion и возврат узлов при выполнении условий управления | **Не пересылает SQL:** предоставляет сведения о роли, в том числе через REST API; клиентский маршрут поддерживает драйвер или отдельный компонент |
| **etcd** | **Нет:** хранит записанные Patroni ключи и метаданные; сам не проверяет recovery-роль PG и не интерпретирует её как PostgreSQL-контроллер | **Нет:** согласует управляющие записи; решения и действия над PG выполняет Patroni | **Нет:** не является PostgreSQL-прокси и не выбирает сервер для SQL-подключения |
| **Odyssey** | **Да, при настроенном TSA:** проверяет recovery-роль endpoints через `pg_is_in_recovery()` с кешированием результата | **Нет:** обнаруживает подходящую существующую роль, но не выполняет promotion или demotion | **Да, для новых привязок к backend при соответствующем TSA:** выбирает подходящий endpoint; существующая PG-сессия на другой сервер не переносится |
| **PgBouncer** | **В 1.26.2 нет встроенного выбора по роли:** использует настроенный host или список hosts; доступность адреса не определяет, primary это или standby | **Нет:** не назначает primary и не перенастраивает репликацию | **Пересылает к настроенному назначению:** актуальность маршрута обеспечивает внешняя интеграция либо оператор. Сам список hosts не обеспечивает выбор primary |

Основания: [Patroni: управление primary](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324), [Patroni: REST-сведения о роли](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/api.py#L347), [etcd: обработка KV-записи](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144), [Odyssey: проверка recovery-роли](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1015), [PgBouncer: выбор host](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1702).

**Практический вывод:** Patroni управляет ролями; Odyssey может выбирать backend по роли; PgBouncer обслуживает заданный маршрут; etcd хранит координационные данные. PgBouncer применим и перед реплицированным PG-кластером — отдельно необходимо обеспечить его направление к нужному primary или standby. Поэтому характеристика «не умеет работать с кластером» слишком широка: нужно указывать конкретно отсутствующую функцию.

Проверка роли Odyssey и сведения Patroni REST имеют разные основания и ограничения (§6): `recovery=false` не подтверждает владение Patroni leader lock, готовность записи или свежесть данных. Лидер собственного Raft-кластера etcd и primary PostgreSQL также являются разными ролями (§7).

## 3. Зависимости: что обязательно, а что заменяемо

| Вопрос | Ответ |
| --- | --- |
| Нужен ли PostgreSQL? | Да, это исследуемая СУБД; остальные четыре продукта не заменяют её SQL-движок и данные |
| Нужен ли Patroni каждому реплицируемому PG-кластеру? | Нет. Возможны ручное переключение или другое управляющее решение. Если выбираем управление Patroni, оно должно охватывать управляемые PG-узлы |
| Нужен ли Patroni механизм DCS? | Да, для рассматриваемого автоматического управления. Удалить etcd без замены координации недостаточно |
| Обязательно ли DCS должен быть именно etcd? | Нет. Поддерживаются и другие варианты, например Consul, ZooKeeper и Kubernetes. В основной конфигурации задачи №2 фиксируем etcd |
| Нужен ли пулер? | Нет. Клиент может подключаться непосредственно к PG; обнаружение primary и переподключение при этом должны быть организованы |
| Нужны ли Odyssey и PgBouncer одновременно? | Нет. Для сравнения рассматриваем их как альтернативы клиентского слоя; совместное использование требует отдельного обоснования |

Выбор DCS подтверждён [документацией Patroni](https://patroni.github.io/latest/installation.html#general-installation-for-pip). При использовании Kubernetes как DCS отдельный etcd-кластер, управляемый командой PostgreSQL, может отсутствовать; это не означает отсутствия координации. Также существует [отдельное исследование Raft DCS Patroni](../existing-solutions/postgresql/patroni-raft/README.ru.md): его не смешиваем с вариантом Patroni + etcd.

Для рассматриваемого etcd 3.6 используем API v3 и backend Patroni **`etcd3`**. Название продукта etcd и имена секций `etcd`/`etcd3` в конфигурации Patroni — разные вещи; старые примеры с API v2 нельзя переносить автоматически. Выбор DCS обязателен и по коду: `get_dcs()` завершает инициализацию ошибкой, если подходящий backend не найден. [Конфигурация Etcdv3](https://patroni.github.io/latest/yaml_configuration.html#etcdv3), [выбор backend](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/__init__.py#L113).

## 4. Возможные составы

В таблице **PG × N** — primary и одна или несколько физических standby, связанные штатной репликацией PostgreSQL. «Автоматическое переключение» означает предусмотренный механизм Patroni при выполнении условий конфигурации и доступности; оно не означает сохранения текущего клиентского соединения или нулевой потери данных.

| Вариант | Состав | Переключение primary | Клиентский доступ и назначение |
| --- | --- | --- | --- |
| **A** | Один PG | Переключаться не на кого | Прямое подключение; базовая линия сравнения |
| **B1 / B2** | Один PG + Odyssey **или** PgBouncer | Дополнительного механизма нет | Пулинг перед одиночной БД; позволяет отдельно увидеть влияние пулера |
| **C** | PG × N | Вручную либо другим управляющим решением | Прямое подключение; сама репликация не выбирает новый primary |
| **D1 / D2** | PG × N + Odyssey **или** PgBouncer | Как в C | Пулер добавляет слой доступа; назначение primary остаётся самостоятельной задачей |
| **E** | PG × N + Patroni + etcd | Patroni с координацией в etcd | Без пулера; клиент/драйвер либо отдельный механизм адресации находит primary |
| **F** | PG × N + Patroni + etcd + Odyssey | Как в E | Пул и выбор подходящего PG по настройкам Odyssey |
| **G** | PG × N + Patroni + etcd + PgBouncer | Как в E | Пул; маршрут к primary обеспечивается отдельно заданным механизмом |
| **H** | PG × N + Patroni + другой DCS; пулер необязателен | Patroni с выбранным DCS | Архитектурная альтернатива etcd, за пределами основной конфигурации задачи №2 |
| **I** | PG × N + Patroni + etcd + оба пулера | Как в E | Возможная композиция, например разные приложения используют разные пулеры; не обязательный состав |

Это классификация по ответственности компонентов, а не перечень испытанных развёртываний. Основания: [PG: failover](https://www.postgresql.org/docs/18/warm-standby-failover.html), [Patroni: схема запуска и клиентский endpoint](https://patroni.github.io/latest/README.html#running-and-configuring), [Odyssey: минимальная конфигурация с одним PG](https://pg-odyssey.tech/quick-start.html), [PgBouncer: назначение](https://www.pgbouncer.org/).

**Неполные сочетания:** PG + etcd без Patroni или другого управляющего ПО не получает автоматического failover просто от наличия etcd. PG + Patroni без какого-либо настроенного DCS не является полной конфигурацией автоматического управления Patroni. Один PG под Patroni с DCS может быть управляемой системой, но дополнительного PG для замены отказавшего сервера у неё нет.

**Оба пулера:** параллельное использование разными приложениями и последовательная цепочка — разные топологии. Для цепочки нужно отдельно объяснить функцию каждого уровня и проверить режимы пула, маршрутизацию, таймауты и состояние сессии. В задаче №2 такой необходимости пока не установлено; вариант I не является рекомендуемой базой.

## 5. Крупные архитектурные схемы

### 5.1. Один PostgreSQL с необязательным пулером: A / B

```mermaid
flowchart LR
    App["Приложение"] -->|"прямое подключение: A"| PG["Один PostgreSQL"]
    App -->|"вариант B"| Pool["Odyssey ИЛИ PgBouncer"]
    Pool -->|"SQL / PostgreSQL protocol"| PG
```

Стрелки показывают альтернативные пути. Пулер переиспользует соединения к той же единственной БД; его добавление не создаёт standby.

### 5.2. Patroni + etcd без пулера: E

```mermaid
flowchart TB
    App["Приложение / драйвер"] -->|"SQL к найденному primary"| PG1
    subgraph N1["PG-узел 1"]
        PG1["PostgreSQL primary"]
        P1["Patroni"]
        P1 -.->|"управление локальным PG"| PG1
    end
    subgraph N2["PG-узел 2"]
        PG2["PostgreSQL standby"]
        P2["Patroni"]
        P2 -.->|"управление локальным PG"| PG2
    end
    PG1 -->|"физический WAL"| PG2
    P1 <-.->|"ключи / состояние"| DCS["etcd: отдельный логический DCS-кластер"]
    P2 <-.->|"ключи / состояние"| DCS
    P1 <-.->|"REST: состояние / выборы"| P2
```

Сплошные линии — SQL или WAL; пунктир — управление. Patroni-агенты также обмениваются REST-запросами при оценке кандидатов; это не Raft-репликация WAL между агентами. Роли показаны до переключения. Способ обнаружения primary клиентом здесь должен быть выбран отдельно. DCS изображён одним блоком, но блок не означает один сервер. [Patroni: получение статуса других узлов](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1406).

Стрелка WAL показывает направление данных. Соединение инициирует standby: его `walreceiver` подключается к upstream PG, а `walsender` upstream-сервера передаёт поток. Приём/сохранение и replay различаются: `walreceiver` сохраняет WAL и будит recovery, воспроизведением занимается startup/recovery-процесс. [PG: подключение walreceiver](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L282), [сохранение и пробуждение recovery](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1071).

### 5.3. Клиентский слой перед управляемым PG-кластером: F / G

```mermaid
flowchart TB
    App["Приложение"] --> Pool["Odyssey ИЛИ PgBouncer"]
    Pool -->|"SQL: маршрут к primary должен быть настроен"| PG1["PostgreSQL primary"]
    PG1 -->|"физический WAL"| PG2["PostgreSQL standby"]
    P1["Patroni на узле primary"] -.->|"управление"| PG1
    P2["Patroni на узле standby"] -.->|"управление"| PG2
    P1 <-.->|"координация"| DCS["etcd: DCS-кластер"]
    P2 <-.->|"координация"| DCS
    P1 <-.->|"REST: состояние / выборы"| P2
```

Это общая схема состава. Она не подразумевает одинакового обнаружения primary у двух пулеров или их непосредственного подключения к etcd. Конкретные механизмы различаются (§6). Обязательного шестого компонента на схеме нет: внешний балансировщик может понадобиться выбранной реализации доступа, но не каждому варианту.

## 6. Кто находит primary и как получает к нему доступ

**Назначить primary → определить действующий primary → установить соединение — три разных действия.** Patroni решает первую задачу совместно с DCS; клиентский слой должен решить две остальные.

| Вариант доступа | Механизм | Граница возможностей |
| --- | --- | --- |
| **Прямой доступ без пулера** | Например, libpq перебирает несколько адресов и проверяет `target_session_attrs=read-write` при подключении | Поддержку и настройки конкретного драйвера проверяем отдельно. Установленное соединение привязано к одному серверу |
| **Odyssey** | Несколько hosts и TSA с фильтром роли; при attach проверяется кешируемый результат `pg_is_in_recovery()`, при несовпадении выбирается другой endpoint | Выбирает сервер по наблюдаемой recovery-роли PG; не выдаёт право быть primary и не заменяет координацию Patroni |
| **PgBouncer** | Пул подключается к заданному назначению; адрес primary можно поддерживать через обновление конфигурации, DNS или отдельный балансировщик | Нужен явно выбранный механизм обновления маршрута после смены primary |

Источники: [libpq: выбор сервера](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-CONNECT-TARGET-SESSION-ATTRS), [Odyssey: TSA](https://pg-odyssey.tech/features/tsa.html), [Odyssey: проверка роли](https://pg-odyssey.tech/configuration/listen.html#target_session_attrs), [PgBouncer: обновление назначения](https://www.pgbouncer.org/faq.html#how-to-failover).

**TSA Odyssey и libpq не тождественны.** В изученной Odyssey `read-write` сопоставляется с `pg_is_in_recovery() = false`; кеш обновляется с учётом `endpoints_status_poll_interval` (поле `endpoints_status_poll_interval_ms` в коде). Это не проверка `default_transaction_read_only`, SQL-привилегий или владения Patroni leader lock. Libpq для `read-write` учитывает read-only-состояние сессии, в том числе `default_transaction_read_only`. [Odyssey: обновление и проверка статуса](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1015), [libpq: проверка назначения](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-connect.c#L4381).

Обычный TSA не подразумевает автоматического разделения каждого `SELECT`/`INSERT`. **Однако в исследуемом снимке Odyssey есть отдельная опция `auto_route_ro_on_standby`:** при attach классификация запроса выбирает RW либо prefer-standby. Для неё требуется `query_parsing_mode=full`; session pooling запрещён для правила с включённой опцией. Это отдельный режим RC-ветки, а не универсальная гарантия для всех SQL и выпущенных версий Odyssey; в базовом сравнении F его не предполагаем. [Выбор TSA по запросу](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L965), [валидация parser mode](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/rules.c#L2158), [ограничение session pooling](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/rules.c#L2230).

**В PgBouncer 1.26.2 список hosts и `load_balance_hosts` подтверждены кодом.** `round-robin` продвигает счётчик при выборе адреса для новой попытки; `disable` сохраняет текущий host до ошибки установления backend-соединения, после которой следующая попытка выбирает следующий host. Повторы ограничиваются `server_login_retry`, поэтому это не обещание немедленного перебора всех адресов в одном вызове. Ранее оставленный вопрос о механизме перехода между hosts закрыт статически. [Выбор host](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1702), [ограничение повторов](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1898).

При этом `parse_database()` в этой версии не поддерживает `target_session_attrs`, а указанный путь подключения не проверяет recovery-роль. Доступный, но неподходящий для записи сервер может успешно принять соединение. Список `primary,standby` поэтому не заменяет механизм обнаружения primary. Это уточняет противоречивые формулировки multi-host в FAQ и справочнике, не приписывая PgBouncer свойства libpq. [Парсер параметров и отказ на неизвестном параметре](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/loader.c#L350), [справочник host](https://www.pgbouncer.org/config.html#host), [load_balance_hosts](https://www.pgbouncer.org/config.html#load_balance_hosts).

Возможен отдельный маршрутизатор, использующий Patroni REST API `/primary`; такой подход показан в upstream-примере HAProxy. **По коду `/primary` опирается на локальное HA-состояние `is_leader()` с TTL; это не новый запрос к кворуму etcd на каждый HTTP health check и не самостоятельная проверка готовности SQL к записи.** Ветка paused и продолжение лидерства в failsafe имеют отдельную семантику. Проверку «PG запущен» также нельзя подменять проверкой назначения. Это интеграция конкретного маршрутизатора, а не обязательное прямое взаимодействие пулера с Patroni. [Документированный контракт](https://patroni.github.io/latest/rest_api.html#health-check-endpoints), [обработчик API](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/api.py#L347), [локальный срок лидерства](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L318), [пример HAProxy](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/haproxy.cfg#L20).

## 7. Что согласует Raft и какие гарантии ещё нужно задать

**В варианте Patroni + etcd Raft согласует данные etcd. Физический WAL PostgreSQL передаётся между PG-узлами штатной потоковой репликацией. На приведённых схемах ни пулер, ни etcd не входят в её транспортный путь.** Лидер Raft внутри etcd и primary PostgreSQL — разные роли. В backend `etcd3` Patroni захватывает leader key условной записью с lease; etcd проводит изменения своего KV через Raft. Этот кворум не является подтверждением WAL-транзакции PG. [Patroni: захват ключа](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/etcd3.py#L935), [etcd: запись через Raft](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144), [режимы репликации Patroni](https://patroni.github.io/latest/replication_modes.html).

Наличие того же набора продуктов допускает разные гарантии: Patroni по умолчанию использует асинхронную репликацию; синхронные режимы меняют условия подтверждения COMMIT и допуска к promotion. Поэтому «автоматический failover» не равнозначен «все подтверждённые транзакции гарантированно сохраняются». Для исследования отдельно фиксируем `synchronous_commit`, `synchronous_standby_names`, `synchronous_mode`, `synchronous_mode_strict`, `synchronous_node_count` и правила выбора кандидата. В PG ожидание реплик — `SyncRepWaitForLSN()`, не ожидание ответа etcd. [Patroni: synchronous mode](https://patroni.github.io/latest/replication_modes.html#synchronous-mode), [PG: ожидание при commit](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1567).

Режим пула — ещё одна независимая ось. Session pooling и transaction pooling по-разному связывают клиент с PG-сессией; это влияет на совместимость приложения даже без failover. Выбор записи или чтения также требует явной политики: standby может отставать, а доступность чтения не означает свежесть относительно последнего COMMIT. [PgBouncer: совместимость режимов](https://www.pgbouncer.org/features.html#sql-feature-map-for-pooling-modes), [Odyssey: режимы пула](https://pg-odyssey.tech/features/pooling.html).

Сохранение соединения «клиент — пулер» само по себе не устанавливает сохранение backend-сессии, открытой транзакции или определённость потерянного ответа COMMIT. Эти свойства входят в дальнейшую проверку пользовательского пути, а не следуют из перечня компонентов.

Есть и конкретное статическое подтверждение границы: при read/write-ошибке прикреплённого backend Odyssey содержит путь закрытия клиента и backend; в PgBouncer отключение активного server socket разрывает связанного клиента через `unlink_server()`. Это не утверждение, что любой failover закрывает всех клиентов: клиент без привязки к повреждённому backend находится в другом состоянии. [Odyssey: обработка backend-ошибки](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L3557), [PgBouncer: разрыв связанного клиента](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1324).

## 8. Сколько узлов и где размещать компоненты

**Пять названий продуктов не означают пять серверов.** Различаем тип продукта, экземпляр процесса/сервиса, логический кластер и физический домен отказа.

- Для замены отказавшего PG нужна другая пригодная копия данных. Вариант с одним primary и одним standby допустим; Patroni работает рядом с каждым управляемым PG. Число PG-узлов не обязано совпадать с числом участников DCS. [Patroni: планирование узлов](https://patroni.github.io/latest/README.html#planning-the-number-of-postgresql-nodes).
- Один голосующий etcd-узел не переносит потерю этого узла; два требуют обоих; три сохраняют кворум при потере одного. Это устойчивость управляющего хранилища, а не число подтверждений WAL. [etcd: кворум и отказоустойчивость](https://etcd.io/docs/v3.6/faq/#what-is-failure-tolerance).
- Совмещение сервисов на машинах уменьшает число машин, но связывает их отказы и конкуренцию за ресурсы. Один пулер/endpoint также может прервать доступ к исправным PG. Размещение и резервирование клиентского слоя нужно указать отдельно.

Архитектурный пример для обсуждения: **2 PG + 2 Patroni + 3 etcd**, без пулера либо с выбранным пулером. Это числа экземпляров, а не готовая рекомендация по числу машин или гарантиям записи: они зависят от размещения, репликации, политики переключения и доступности клиентского endpoint.

Потеря DCS тоже влияет на клиентский опыт: при активном автоматическом управлении Patroni выполняет demotion, если не может поддерживать лидерство. **Demotion включает остановку PG и подготовку recovery, а не просто установку read-only-параметра работающей сессии.** При DCS-ошибке `failsafe_mode` допускает продолжение работы существующего primary, если все участники сохранённой failsafe-топологии подтвердили его через REST; это не большинство etcd и не выбор нового primary без DCS. Paused-режим рассматриваем отдельно. [Документация failsafe](https://patroni.github.io/latest/dcs_failsafe_mode.html), [обработка DCS-ошибки](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L2760), [остановка при demotion](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1904), [подтверждение всех участников](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1468).

## 9. Границы и следующий этап задачи №2

**Продолжение обзора:** [исследование пользовательского опыта](user-experience/README.ru.md) содержит полный реестр 15 непустых наборов рассматриваемых компонентов, 18 конкретизированных топологий и 36 классов сценариев. Отдельно представлены [сессии и режимы пула](user-experience/session-compatibility.ru.md), [покрытие и пробелы](user-experience/coverage-matrix.ru.md), [сравнение с одиночным PG](user-experience/comparison.ru.md). Это статические выводы по коду и контрактам, без запуска кластеров.

**Выполнено здесь:** разложение ответственности, зависимостей и вариантов состава; схемы SQL/WAL/управления; статически перепроверены механизмы выбора назначения, смены ролей, DCS и границы продолжения клиентской сессии. Таблица составов остаётся архитектурным выводом из функций компонентов, а не результатом испытаний всех сочетаний.

Для дальнейшего сравнения предлагаем фиксировать конфигурации поэтапно:

| Этап | Конфигурация | Что изолируем в сравнении |
| --- | --- | --- |
| **1. База** | A — одиночный PG без пулера | Исходное поведение приложения |
| **2. Управление HA** | E — PG × N + Patroni + etcd, без пулера | Влияние репликации, переключения и выбранного механизма обнаружения primary |
| **3. Клиентский слой** | F и G отдельно | Влияние Odyssey и PgBouncer при одинаковой конфигурации PG/Patroni/etcd |
| **4. Уточнения** | B1/B2, разные режимы пула и синхронности | При необходимости отделить влияние пула от распределённой системы и сравнить гарантии |

До сравнения фиксируем версии, топологию и домены отказа, параметры репликации, режимы пула, способ выбора primary и обновления маршрута. Далее по [постановке задачи](../tasks.ru.md#2-исследовать-пользовательский-путь-в-существующем-ha-стеке-postgresql) строим последовательности подключения, SQL/COMMIT, failover/switchover, восстановления сессий и обработки неопределённых исходов. Для администрирования фиксируем установку, bootstrap, обновления, диагностику и возврат узлов.

Итог задачи №2 — карта сценариев и таблица **«сценарий → одиночный PG → HA-конфигурация → действие приложения → требование к PGiraffe»**. Для подключения учитываем драйвер, TLS, аутентификацию и ожидание пула; для сессии — `SET`, prepared statements, временные таблицы, курсоры, `LISTEN/NOTIFY` и advisory locks; для отказов — SQLSTATE, таймауты, переподключение и безопасный повтор операции.

**Границы последующего исследования:** механизмы перечисленных сценариев разобраны в новом корпусе; точные задержки, transport errors, совместимость цепочек пулеров и все сочетания отказов не установлены статикой. Оставшиеся вопросы и необходимые основания для их закрытия перечислены в [матрице покрытия](user-experience/coverage-matrix.ru.md#открытые-вопросы-и-способ-закрытия). Этот обзор сам по себе их не закрывает.

Это исследование существующих систем для сравнения с PGiraffe. [Ограничение на штатную межузловую репликацию в собственной архитектуре](../../project-principles.ru.md#4-архитектурное-ограничение--собственная-репликация-через-raft) сохраняется.

## 10. Карта статической перепроверки

Перечислены прочитанные пути реализации и соответствующие upstream-проверки. Чтение теста подтверждает намерение и покрываемый сценарий; оно не означает, что тест выполнен нами.

| Проверяемый вывод | Исходный код закреплённой ревизии |
| --- | --- |
| WAL передаёт PG, принимает walreceiver, replay выполняет recovery | [WAL sender](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walsender.c#L3150), [WAL receiver](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1071), [PerformWalRecovery](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1686) |
| Синхронность PG определяется его механизмом ожидания WAL | [SyncRepWaitForLSN](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L148) |
| Patroni координирует promotion и перенастраивает PG на новый upstream | [enforce_primary_role](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324), [promote / pg_ctl](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/postgresql/__init__.py#L1392), [follow / recovery config](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/postgresql/__init__.py#L1302) |
| Возврат бывшего primary зависит от возможностей rewind/reinitialize | [выбор пути восстановления](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L693) |
| etcd реплицирует собственные запросы и применяет согласованные записи | [Put/Txn](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144), [Propose](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L739), [CommittedEntries](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/raft.go#L220), [applyEntryNormal](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/server.go#L1920) |
| Odyssey выбирает подходящий endpoint, а не назначает лидера | [TSA matching](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/tsa.c#L67), [attach и проверка endpoint](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L700) |
| Пул освобождает backend в зависимости от состояния транзакции и режима | [Odyssey: should_detach](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L1787), [PgBouncer: ReadyForQuery](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/server.c#L435), [освобождение backend](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/server.c#L888) |

Дополнительная сверка по upstream-тестам: [Patroni: DCS acquisition](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/tests/test_etcd3.py#L424), [failsafe topology](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/tests/test_ha.py#L749), [Odyssey: TSA regression configuration](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/test/pg_regress/conf/tsa#L1), [автомаршрутизация extended protocol](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/test/pg_regress/tests/listen_balancer/sql/listen_auto_route_ro_ext.sql#L1), [PgBouncer: host-list test](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/test/test_misc.py#L573).
