# Одиночный PostgreSQL: база сравнения пользовательского опыта

[English](baseline.md) · [Реестр](README.ru.md)

**Цель baseline — не идеальный сервер без отказов.** Сравниваем с PG 18.7 и libpq 18.7: один endpoint, native backend на клиентскую сессию, local synchronous_commit=on, без standby, DCS и пулера. Приложение само вызывает PQreset/new connect и обрабатывает SQLSTATE/transport error; session state и открытая Tx после разрыва не мигрируют. Backup/PITR и внешняя замена машины не считаются встроенным failover этой базы.

[PG-CONNECT](sources.ru.md#pg-connect) [PG-RESET](sources.ru.md#pg-reset) [PG-COMMIT](sources.ru.md#pg-commit) [PG-RESULT](sources.ru.md#pg-result)

| ID | Статус | Поведение single PG |
| --- | --- | --- |
| [U01](scenario-catalog.ru.md#u01) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U02](scenario-catalog.ru.md#u02) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U03](scenario-catalog.ru.md#u03) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [U04](scenario-catalog.ru.md#u04) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U05](scenario-catalog.ru.md#u05) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U06](scenario-catalog.ru.md#u06) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U07](scenario-catalog.ru.md#u07) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U08](scenario-catalog.ru.md#u08) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U09](scenario-catalog.ru.md#u09) | K/A | Native исполнение PG на одном закреплённом backend, без посредника: результат и действие приложения соответствуют каталогу. Ошибки, Tx boundaries, cancel и timeouts не исчезают. |
| [U10](scenario-catalog.ru.md#u10) | K/A | Состояние принадлежит постоянной PG-сессии. Оно сохраняется до завершения своего срока/сессии; после нового подключения не переносится. Установленные PG ограничения сохраняются. |
| [U11](scenario-catalog.ru.md#u11) | K/A | Состояние принадлежит постоянной PG-сессии. Оно сохраняется до завершения своего срока/сессии; после нового подключения не переносится. Установленные PG ограничения сохраняются. |
| [U12](scenario-catalog.ru.md#u12) | K/A | Состояние принадлежит постоянной PG-сессии. Оно сохраняется до завершения своего срока/сессии; после нового подключения не переносится. Установленные PG ограничения сохраняются. |
| [U13](scenario-catalog.ru.md#u13) | K/A | Состояние принадлежит постоянной PG-сессии. Оно сохраняется до завершения своего срока/сессии; после нового подключения не переносится. Установленные PG ограничения сохраняются. |
| [U14](scenario-catalog.ru.md#u14) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F01](scenario-catalog.ru.md#f01) | A | Сервер недоступен до восстановления/замены; другой копии для promotion нет. Сессии потеряны, local recovery восстанавливает устойчивый WAL-префикс; sent COMMIT outcome проверяется отдельно. |
| [F02](scenario-catalog.ru.md#f02) | A | В baseline это maintenance/restart, не смена primary. PG stop закрывает сессии, новый connect создаёт новые; сохранение backend state не предполагается. |
| [F03](scenario-catalog.ru.md#f03) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F04](scenario-catalog.ru.md#f04) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F05](scenario-catalog.ru.md#f05) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F06](scenario-catalog.ru.md#f06) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F07](scenario-catalog.ru.md#f07) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F08](scenario-catalog.ru.md#f08) | K/A | Потерянный ответ COMMIT может оставить outcome неизвестным. PQreset создаёт новую session, не повторяет бизнес-операцию и не восстанавливает все старые ресурсы. |
| [F09](scenario-catalog.ru.md#f09) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F10](scenario-catalog.ru.md#f10) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F11](scenario-catalog.ru.md#f11) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F12](scenario-catalog.ru.md#f12) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [F13](scenario-catalog.ru.md#f13) | A | Может устареть DNS единственного сервера; нет выбора между primary/standby и нет proxy backend cache. Уже открытый socket не следует DNS. |
| [F14](scenario-catalog.ru.md#f14) | A | Локальный restart/recovery продолжает собственную устойчивую историю PG. Нет другого primary и процедуры переподключения divergent former primary. |
| [F15](scenario-catalog.ru.md#f15) | A | PG сам ограничивает backends, память и locks. Внешней очереди 20-соединений нет; max_connections может вызвать 53300. |
| [C01](scenario-catalog.ru.md#c01) | K/A | Потерянный ответ COMMIT может оставить outcome неизвестным. PQreset создаёт новую session, не повторяет бизнес-операцию и не восстанавливает все старые ресурсы. |
| [C02](scenario-catalog.ru.md#c02) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [C03](scenario-catalog.ru.md#c03) | K/A | Потерянный ответ COMMIT может оставить outcome неизвестным. PQreset создаёт новую session, не повторяет бизнес-операцию и не восстанавливает все старые ресурсы. |
| [C04](scenario-catalog.ru.md#c04) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [C05](scenario-catalog.ru.md#c05) | K/A | Потерянный ответ COMMIT может оставить outcome неизвестным. PQreset создаёт новую session, не повторяет бизнес-операцию и не восстанавливает все старые ресурсы. |
| [X01](scenario-catalog.ru.md#x01) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |
| [X02](scenario-catalog.ru.md#x02) | N | Отсутствует соответствующий pool/replica/controller/DCS/sync-ACK слой. Лимиты самого PG, потеря сети и локальный commit не исключаются. |

**Действие приложения после failure:** определить причину и доступность, создать новую сессию, восстановить необходимые параметры/ресурсы и разрешить неопределённые исходы writes до повторов. Для запросов, завершённых SQL ERROR, обычная PG transaction/error-семантика отличается от потерянного ответа. Этот контракт остаётся исходной точкой всех сравнений; кластер улучшает доступность другой копии, но может добавить routing/session/consistency обязанности.

[Сессионные возможности и режимы пула](session-compatibility.ru.md) · [Ошибки и COMMIT окна](settings.ru.md)
