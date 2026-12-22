# Пользовательский опыт PostgreSQL-кластеров: реестр конфигураций

[English](README.md) · [Реестр](README.ru.md)

**Задача №2, статическое исследование на 2026-12-22.** Рассматриваем PG-узлов >1 и хотя бы один внешний компонент из Patroni, etcd, Odyssey, PgBouncer. Ниже исчерпаны 15 непустых наборов этих четырёх компонентов; порядок пулеров, способ управления и режимы конкретизированы отдельно. Это полнота заданного пространства наборов, не всех сетевых топологий, DCS-продуктов, параметров или возможных отказов.

**Главный результат:** единый адрес подключения, выбор primary, PG-сессия, открытая Tx и определённость COMMIT — независимые свойства. Автоматический role failover не обеспечивает остальные свойства автоматически. Недостатки оценены для заданных профилей; тезис «все HA-стеки неудобны» не принят как факт.

## Как читать корпус

- [Архитектурный обзор](../architecture-overview.ru.md) · [Задача №2](../../tasks.ru.md)
- [Настройки и ошибки](settings.ru.md) · [База сравнения: одиночный PG](baseline.ru.md)
- [36 сценариев: девять полей](scenario-catalog.ru.md) · [Совместимость сессии](session-compatibility.ru.md)
- [Матрица покрытия](coverage-matrix.ru.md) · [Сравнение и требования PGiraffe](comparison.ru.md)
- [Клиентские боли по критичности](user-pain-points.ru.md) — 17 проблем, условия проявления, матрица применимости и требования к PGiraffe.
- [Источники и ревизии](sources.ru.md) · [Реестр источников JSON](source-manifest.json) · [Покрытие JSON](coverage.json)

Каждое досье содержит все 36 ID, локальную последовательность и наблюдение, действия приложения, свойства прозрачности, плюсы/минусы и пробелы. Полное определение сценария читается как девять полей общего каталога + параметры и локальные уточнения досье. Это намеренная нормализация, чтобы неизменная семантика PG не копировалась в 18 документов разными словами.

## Все наборы компонентов

| Mask | Внешние компоненты (PG ×3 во всех строках) | Статус и недостающая функция | Досье / обоснованное объединение |
| --- | --- | --- | --- |
| 0001 | Patroni | Без настроенного DCS этот профиль неполон: get_dcs завершает запуск ошибкой. Сам набор не запрещён: возможен встроенный Raft DCS (deprecated) или другой выбранный backend. | Дополнение Consul меняет состав: [H0](patroni-consul-direct/user-experience.ru.md) |
| 0010 | etcd | PG работает, но HA-controller отсутствует; DCS не используется. | [X0](pg-etcd-unconsumed/user-experience.ru.md) |
| 0011 | Patroni + etcd | Patroni+etcd выполняет автоматическое управление; routing задан отдельно. | [E](patroni-etcd-direct/user-experience.ru.md) |
| 0100 | Odyssey | SQL-доступ возможен; роль меняет оператор, а не пулер. | [D1](pg-odyssey-manual/user-experience.ru.md) |
| 0101 | Patroni + Odyssey | Без настроенного DCS этот профиль неполон: get_dcs завершает запуск ошибкой. Сам набор не запрещён: возможен встроенный Raft DCS (deprecated) или другой выбранный backend. | Дополнение Consul меняет состав: [H1](patroni-consul-odyssey/user-experience.ru.md) |
| 0110 | etcd + Odyssey | Без потребителя etcd не назначает primary; управление ручное. | [D1](pg-odyssey-manual/user-experience.ru.md); эквивалентность только при неиспользуемом DCS, неизменных ресурсах и client settings. |
| 0111 | Patroni + etcd + Odyssey | Patroni+etcd выполняет автоматическое управление; routing задан отдельно. | [F](patroni-etcd-odyssey/user-experience.ru.md) |
| 1000 | PgBouncer | SQL-доступ возможен; роль меняет оператор, а не пулер. | [D2](pg-pgbouncer-manual/user-experience.ru.md) |
| 1001 | Patroni + PgBouncer | Без настроенного DCS этот профиль неполон: get_dcs завершает запуск ошибкой. Сам набор не запрещён: возможен встроенный Raft DCS (deprecated) или другой выбранный backend. | Дополнение Consul меняет состав: [H2](patroni-consul-pgbouncer/user-experience.ru.md) |
| 1010 | etcd + PgBouncer | Без потребителя etcd не назначает primary; управление ручное. | [D2](pg-pgbouncer-manual/user-experience.ru.md); эквивалентность только при неиспользуемом DCS, неизменных ресурсах и client settings. |
| 1011 | Patroni + etcd + PgBouncer | Patroni+etcd выполняет автоматическое управление; routing задан отдельно. | [G](patroni-etcd-pgbouncer/user-experience.ru.md) |
| 1100 | Odyssey + PgBouncer | SQL-доступ возможен; роль меняет оператор, а не пулер. | [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md) |
| 1101 | Patroni + Odyssey + PgBouncer | Без настроенного DCS этот профиль неполон: get_dcs завершает запуск ошибкой. Сам набор не запрещён: возможен встроенный Raft DCS (deprecated) или другой выбранный backend. | Дополнение Consul меняет состав: [H3](patroni-consul-parallel/user-experience.ru.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md) |
| 1110 | etcd + Odyssey + PgBouncer | Без потребителя etcd не назначает primary; управление ручное. | [D3](pg-parallel-manual/user-experience.ru.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md); эквивалентность только при неиспользуемом DCS, неизменных ресурсах и client settings. |
| 1111 | Patroni + etcd + Odyssey + PgBouncer | Patroni+etcd выполняет автоматическое управление; routing задан отдельно. | [I1](patroni-etcd-parallel/user-experience.ru.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md) |

Четыре строки без выбранного DCS описывают неполные профили, а не архитектурную невозможность PG+Patroni без etcd. Встроенный Raft DCS доступен, но помечен deprecated; здесь подробный альтернативный профиль H выбран через Consul, а Raft DCS не исследован как отдельный end-to-end стек (O5). Основание ошибки запуска без какого-либо настроенного backend — PAT-DCS; эквивалентность неиспользуемого etcd — вывод A из отсутствия управляющего потребителя, а не измерение общего хоста. Неиспользуемый etcd не удалён из реестра: X0 показывает именно такую модель. Чистый PG ×N без внешнего компонента не проходит фильтр, но используется для объяснения X0; одиночный PG — только baseline.

[PAT-DCS](sources.ru.md#pat-dcs) [PAT-RAFT-DCS](sources.ru.md#pat-raft-dcs) [PAT-RAFT-STATUS](sources.ru.md#pat-raft-status) [ETCD-KV](sources.ru.md#etcd-kv)

## Конкретизированные топологии

| ID | Модель | Кто меняет роль | Кто находит primary / обновляет маршрут | Автоматика и полнота |
| --- | --- | --- | --- | --- |
| X0 | [X0: PG + etcd (без потребителя DCS) — прямой доступ](pg-etcd-unconsumed/user-experience.ru.md) | Оператор | libpq → текущий PG; список pg1,pg2,pg3 и read-write selector. | Роль — ручная. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. |
| D1 | [D1: PG — Odyssey](pg-odyssey-manual/user-experience.ru.md) | Оператор | libpq → od-rw → PG; Odyssey TSA выбирает endpoint с recovery=false. | Роль — ручная. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. |
| D2 | [D2: PG — PgBouncer](pg-pgbouncer-manual/user-experience.ru.md) | Оператор | libpq → pb-rw → единственный текущий PG host. После смены primary host обновляет оператор (маршрут M). | Роль — ручная. B-маршрут M требует ручного update; это явно выбранная минимальная модель, не все deployments. |
| D3 | [D3: PG — Odyssey и PgBouncer параллельно](pg-parallel-manual/user-experience.ru.md) | Оператор | Клиенты группы O: libpq → od-rw → PG через TSA. Группы B: libpq → pb-rw → PG через маршрут M. Между группами нет автоматической миграции. | Роль — ручная. B-маршрут M требует ручного update; это явно выбранная минимальная модель, не все deployments. |
| D4 | [D4: PG — Odyssey → PgBouncer → PG](pg-odyssey-pgbouncer-manual/user-experience.ru.md) | Оператор | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. | Роль — ручная. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. Композиция A, interoperability остаётся O. |
| D5 | [D5: PG — PgBouncer → Odyssey → PG](pg-pgbouncer-odyssey-manual/user-experience.ru.md) | Оператор | libpq → pb-entry → od-rw → PG. PgBouncer фиксирован на Odyssey; смену конечного PG выполняет TSA внутреннего Odyssey. | Роль — ручная. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. Композиция A, interoperability остаётся O. |
| E | [E: PG + Patroni + etcd — прямой доступ](patroni-etcd-direct/user-experience.ru.md) | Patroni / etcd | libpq → текущий PG; список pg1,pg2,pg3 и read-write selector. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. |
| F | [F: PG + Patroni + etcd — Odyssey](patroni-etcd-odyssey/user-experience.ru.md) | Patroni / etcd | libpq → od-rw → PG; Odyssey TSA выбирает endpoint с recovery=false. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. |
| G | [G: PG + Patroni + etcd — PgBouncer](patroni-etcd-pgbouncer/user-experience.ru.md) | Patroni / etcd | libpq → pb-rw → единственный текущий PG host. После смены primary host обновляет оператор (маршрут M). | Роль — Patroni. B-маршрут M требует ручного update; это явно выбранная минимальная модель, не все deployments. |
| I1 | [I1: PG + Patroni + etcd — Odyssey и PgBouncer параллельно](patroni-etcd-parallel/user-experience.ru.md) | Patroni / etcd | Клиенты группы O: libpq → od-rw → PG через TSA. Группы B: libpq → pb-rw → PG через маршрут M. Между группами нет автоматической миграции. | Роль — Patroni. B-маршрут M требует ручного update; это явно выбранная минимальная модель, не все deployments. |
| I2 | [I2: PG + Patroni + etcd — Odyssey → PgBouncer → PG](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md) | Patroni / etcd | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. Композиция A, interoperability остаётся O. |
| I3 | [I3: PG + Patroni + etcd — PgBouncer → Odyssey → PG](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md) | Patroni / etcd | libpq → pb-entry → od-rw → PG. PgBouncer фиксирован на Odyssey; смену конечного PG выполняет TSA внутреннего Odyssey. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. Композиция A, interoperability остаётся O. |
| H0 | [H0: PG + Patroni + Consul — прямой доступ](patroni-consul-direct/user-experience.ru.md) | Patroni / Consul | libpq → текущий PG; список pg1,pg2,pg3 и read-write selector. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. |
| H1 | [H1: PG + Patroni + Consul — Odyssey](patroni-consul-odyssey/user-experience.ru.md) | Patroni / Consul | libpq → od-rw → PG; Odyssey TSA выбирает endpoint с recovery=false. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. |
| H2 | [H2: PG + Patroni + Consul — PgBouncer](patroni-consul-pgbouncer/user-experience.ru.md) | Patroni / Consul | libpq → pb-rw → единственный текущий PG host. После смены primary host обновляет оператор (маршрут M). | Роль — Patroni. B-маршрут M требует ручного update; это явно выбранная минимальная модель, не все deployments. |
| H3 | [H3: PG + Patroni + Consul — Odyssey и PgBouncer параллельно](patroni-consul-parallel/user-experience.ru.md) | Patroni / Consul | Клиенты группы O: libpq → od-rw → PG через TSA. Группы B: libpq → pb-rw → PG через маршрут M. Между группами нет автоматической миграции. | Роль — Patroni. B-маршрут M требует ручного update; это явно выбранная минимальная модель, не все deployments. |
| H4 | [H4: PG + Patroni + Consul — Odyssey → PgBouncer → PG](patroni-consul-odyssey-pgbouncer/user-experience.ru.md) | Patroni / Consul | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. Композиция A, interoperability остаётся O. |
| H5 | [H5: PG + Patroni + Consul — PgBouncer → Odyssey → PG](patroni-consul-pgbouncer-odyssey/user-experience.ru.md) | Patroni / Consul | libpq → pb-entry → od-rw → PG. PgBouncer фиксирован на Odyssey; смену конечного PG выполняет TSA внутреннего Odyssey. | Роль — Patroni. После допустимого promotion новые привязки выбираются driver/TSA; frontend HA не добавлена. Композиция A, interoperability остаётся O. |

H конкретизирован через Consul 1.22.0 с API v1 и адаптером Patroni 5.0.0. Это не утверждение равенства всех отказов Consul/etcd и не исследование ZooKeeper/Kubernetes: H0–H5 — выбранная реализация альтернативного DCS. Parallel и два порядка serial имеют отдельные досье во всех трёх control-группах.

## Что не следует из исследования

Это не рейтинг продуктов по скорости и не рекомендация развёртывания цепочки. Не исследована runtime-совместимость выбранных бинарных сборок. Возможность протокольной композиции отмечена A/O, а не выдана за поставляемое решение. Все O сохранены в coverage и comparison. Из исследования не следует ни универсальная сохранность ACK при ASYNC, ни прозрачность Tx failover, ни невозможность автоматизации PgBouncer дополнительным controller. Кластеры и upstream-тесты не запускались.
