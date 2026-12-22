# Сессии и режимы пулов: точная граница совместимости

[English](session-compatibility.md) · [Реестр](README.ru.md)

**S — session; T — transaction; P — statement.** Ниже сравнивается живое соединение, без смены primary. После потери PG backend ни одна колонка не обещает переноса сессии. Таблица применяется ко всем досье; конкретные цепочки и endpoints задают дополнительные условия. Статус: K для механизмов, A для вывода о пользовательском контракте.

<a id="set-local"></a>

## SET-LOCAL: SET LOCAL / SET TRANSACTION в одной явной транзакции

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Один backend удерживается до конца Tx; настройки заканчиваются в PG на commit/rollback. | То же при корректной T-привязке; после ошибки сначала rollback. | То же; session-independent код предпочтительнее. |

[PG-ERROR](sources.ru.md#pg-error) [OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="guc"></a>

## GUC: SET/RESET отслеживаемых GUC

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Настройки живут в PG-сессии до reset/disconnect. | maintain_params/deploy восстанавливает известные значения; не весь backend state. Учитывать ParameterStatus конечного PG. | VarCache хранит reported GUC. В PG18 search_path и default_transaction_read_only поддержаны; blanket «SET никогда» неверен. |

[OD-GUC](sources.ru.md#od-guc) [OD-VARS](sources.ru.md#od-vars) [PB-GUC](sources.ru.md#pb-guc)

<a id="role"></a>

## ROLE: Неотслеживаемые GUC / SET ROLE

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Работают в закреплённой сессии с правами PG. | Не обещаем полную виртуализацию: enum ROLE сам по себе не доказывает получение/восстановление всех SET ROLE; задавать нужный контекст в Tx или использовать S. | Не входит автоматически в reported/tracked множество; session state может попасть другому клиенту. Использовать S либо явный Tx-контекст. |

[OD-VARS](sources.ru.md#od-vars) [OD-GUC](sources.ru.md#od-guc) [PB-GUC](sources.ru.md#pb-guc)

<a id="prep-proto"></a>

## PREP-PROTO: Протокольные named Parse/Bind

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Native prepared object принадлежит backend; при потере сессии создать заново. | T с pool_reserve_prepared_statement=yes: кеш/переименование и подготовка на нужном backend; DDL и invalidation требуют отдельных проверок. | T с max_prepared_statements=200: виртуализация имён и re-prepare. Это не перенос выполняющегося запроса. |

[OD-PREP](sources.ru.md#od-prep) [PB-PREP](sources.ru.md#pb-prep)

<a id="prep-sql"></a>

## PREP-SQL: SQL PREPARE / EXECUTE

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Доступны до окончания PG-сессии. | Произвольные SQL names остаются native PG; отдельный virtual EXECUTE служебных names не доказывает поддержку между Tx. В одной Tx — один backend. | Protocol-cache не виртуализирует произвольный SQL PREPARE между Tx; в пределах одной Tx backend удержан. |

[OD-PREP-SQL](sources.ru.md#od-prep-sql) [PB-PREP](sources.ru.md#pb-prep) [OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="temp-tx"></a>

## TEMP-TX: TEMP ON COMMIT DROP

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| PG-таблица с указанной длительностью. | Создать, использовать и удалить на commit в одной Tx; зависимость от следующей Tx не нужна. | То же; нельзя вынести создание и использование в разные autocommit. |

[OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="temp-session"></a>

## TEMP-SESSION: TEMP PRESERVE/DELETE ROWS между Tx

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Сохраняются в том же backend; после reconnect исчезают. | T не гарантирует тот же backend в следующей Tx; отсутствует общий перенос temp state. | Та же граница: переиспользование backend другим клиентом не равно миграции temp tables. |

[OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="cursor"></a>

## CURSOR: Курсор WITHOUT HOLD

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Используется в открытой Tx; commit/rollback завершает portal. | T удерживает backend в Tx; долгий cursor удерживает ресурс пула. | То же; timeout/connection loss не продолжают FETCH на другом backend. |

[PG-CURSOR](sources.ru.md#pg-cursor) [OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="cursor-hold"></a>

## CURSOR-HOLD: Курсор WITH HOLD

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Живёт после commit в той же сессии; не переносится при failover. | T может отпустить backend после commit; portal не восстанавливается на следующем. | То же ограничение; использовать S или изменить приложение. |

[PG-CURSOR](sources.ru.md#pg-cursor) [OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="listen"></a>

## LISTEN: LISTEN / UNLISTEN

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Регистрация в PG-сессии; после reconnect повторить и перечитать durable state. | Базовый T с pin=no не даёт устойчивой listen-сессии. Опция pin_on_listen может удержать backend, уменьшая multiplexing; failover и пропущенные события она не устраняет. | T не даёт session affinity для LISTEN; отдельная S-сессия предпочтительна. |

[PG-LISTEN](sources.ru.md#pg-listen) [OD-LISTEN](sources.ru.md#od-listen) [PB-POOL](sources.ru.md#pb-pool)

<a id="notify"></a>

## NOTIFY: NOTIFY

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Доставка после commit действующим listener-сессиям той же БД/узла; не журнал восстановления клиента. | Отправить из Tx можно; наличие пула не гарантирует получение клиентом после failover. | То же. Для надёжного потребителя нужен durable журнал приложения. |

[PG-LISTEN](sources.ru.md#pg-listen)

<a id="lock-tx"></a>

## LOCK-TX: Transaction advisory lock

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Освобождается с окончанием Tx; потеря backend завершает владение. | T не меняет контракт при закреплении backend до commit/rollback. | То же; lock не является устойчивым доказательством завершения бизнес-операции. |

[PG-LOCK](sources.ru.md#pg-lock) [OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="lock-session"></a>

## LOCK-SESSION: Session advisory lock

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Владение связано с backend-сессией, не переживает reconnect. | T опасен для session ownership: следующий backend может быть другим, предыдущий — занят другим клиентом. | То же; последующий unlock не обязан попасть владельцу. |

[PG-LOCK](sources.ru.md#pg-lock) [OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

<a id="copy"></a>

## COPY: COPY / поток результатов

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Запрос и Tx привязаны к соединению; неполный поток не равен успешной загрузке. | Backend удерживается до завершения protocol exchange; автоматического resume после failover нет. | COPY/outstanding requests препятствуют преждевременному release; нельзя считать частичные результаты финальным успехом. |

[OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool) [PG-RESULT](sources.ru.md#pg-result)

<a id="backend-local"></a>

## BACKEND-LOCAL: pg_backend_pid / currval / lastval

| Прямой PG или S с закреплённым конечным backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Наблюдают состояние одной PG-сессии; после нового подключения её идентичность меняется. | T может менять backend между Tx; session-local наблюдения не являются идентичностью логического клиента. | Та же граница; sequence gaps после rollback — отдельное штатное свойство PG, а не дефект пулера. |

[OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool)

## Последовательные пулеры

| Внешний / внутренний | Контракт для приложения |
| --- | --- |
| S / S | Цепочка сохраняет конечную backend-affinity на время клиентской сессии при фиксированном маршруте; reset/auth/cancel требуют корректной конфигурации обоих звеньев |
| S / T | Внешний S фиксирует только соединение ко второму пулеру. Внутренний T всё равно меняет конечный PG backend после Tx |
| T / S | Внутренний S фиксирует backend за соединением внешнего пулера, а не за конечным пользователем. Пользователи внешнего T могут делить эту сессию |
| T / T | Tx закрепляется по обоим звеньям; session state не становится переносимым. Prepared/GUC нужно передать и корректно обработать на обоих звеньях; полная композиционная совместимость не доказана |
| Любое звено P | Явные многооператорные Tx не входят в выбранный контракт. PgBouncer явно отвергает transaction blocks; Odyssey принимает режим P в конфигурации, но полное равенство его ограничений PgBouncer статически не установлено |

S/P, T/P, P/S, P/T и P/P явно наследуют ограничение строки «любое P»; не объявляем их поддержанными многотранзакционными приложениями. Два T не дают двойной гарантии session compatibility. В O→B проверка TSA внешнего Odyssey относится к конечному PG только если внутренний B сохраняет это назначение: поэтому базовый inner B — локальный fixed-host S. Замена его на произвольно балансирующий T требует нового анализа.

[OD-DETACH](sources.ru.md#od-detach) [PB-POOL](sources.ru.md#pb-pool) [OD-TSA](sources.ru.md#od-tsa) [OD-PREP](sources.ru.md#od-prep) [PB-PREP](sources.ru.md#pb-prep)

## Что не закрыто статикой

O: полная матрица extended-protocol pipeline и COPY для всех пар S/T/P; все разновидности SET ROLE, GUC rollback и prepared invalidation; перенос startup/Cancel metadata через две разные реализации пулера; полный контракт экспериментальной pin_on_listen. Это отдельные границы: наличие кода или одного upstream-теста не доказывает совместимость любых двух версий. Для основных S/S и S/T правил выше вывод A основан на времени удержания backend, а не на выполненном interoperability-тесте.
