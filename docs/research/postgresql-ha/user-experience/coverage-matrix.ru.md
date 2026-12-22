# Матрица покрытия пользовательских сценариев

[English](coverage-matrix.md) · [Реестр](README.ru.md)

**648 пар = 18 топологий × 36 сценариев.** A — причинный вывод по механизмам при выбранных условиях; V/A — дополнительно выбранный режим/маршрут; A/O — установленная часть и открытая граница; O — неполное доказательство композиции; N — неприменимо с причиной в досье. Это статическое покрытие, не 648 выполненных тестов и не доказательство всех исходов.

## manual

| ID | [X0](pg-etcd-unconsumed/user-experience.ru.md) | [D1](pg-odyssey-manual/user-experience.ru.md) | [D2](pg-pgbouncer-manual/user-experience.ru.md) | [D3](pg-parallel-manual/user-experience.ru.md) | [D4](pg-odyssey-pgbouncer-manual/user-experience.ru.md) | [D5](pg-pgbouncer-odyssey-manual/user-experience.ru.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [U01](scenario-catalog.ru.md#u01) | A | A | A | A | A/O | A/O |
| [U02](scenario-catalog.ru.md#u02) | A | A | A | A | A | A |
| [U03](scenario-catalog.ru.md#u03) | N | A | A | A | A | A |
| [U04](scenario-catalog.ru.md#u04) | A | A | A | A | A | A |
| [U05](scenario-catalog.ru.md#u05) | A | A | A | A | A | A |
| [U06](scenario-catalog.ru.md#u06) | A | A | A | A | A | A |
| [U07](scenario-catalog.ru.md#u07) | A | A | A | A | A/O | A/O |
| [U08](scenario-catalog.ru.md#u08) | A | A | A | A | A/O | A/O |
| [U09](scenario-catalog.ru.md#u09) | A | A | A | A | A | A |
| [U10](scenario-catalog.ru.md#u10) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U11](scenario-catalog.ru.md#u11) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U12](scenario-catalog.ru.md#u12) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U13](scenario-catalog.ru.md#u13) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U14](scenario-catalog.ru.md#u14) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F01](scenario-catalog.ru.md#f01) | A | A | A | A | A | A |
| [F02](scenario-catalog.ru.md#f02) | A | A | A | A | A | A |
| [F03](scenario-catalog.ru.md#f03) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F04](scenario-catalog.ru.md#f04) | N | A | A | A | A | A |
| [F05](scenario-catalog.ru.md#f05) | N | A | A | A | A/O | A/O |
| [F06](scenario-catalog.ru.md#f06) | N | N | N | N | N | N |
| [F07](scenario-catalog.ru.md#f07) | A | N | N | N | N | N |
| [F08](scenario-catalog.ru.md#f08) | A | A | A | A | A | A |
| [F09](scenario-catalog.ru.md#f09) | N | A | A | A | A | A |
| [F10](scenario-catalog.ru.md#f10) | A | A | A | A | A | A |
| [F11](scenario-catalog.ru.md#f11) | N | N | N | N | N | N |
| [F12](scenario-catalog.ru.md#f12) | N | N | N | N | N | N |
| [F13](scenario-catalog.ru.md#f13) | A | A | A | A | A | A |
| [F14](scenario-catalog.ru.md#f14) | A | A | A | A | A | A |
| [F15](scenario-catalog.ru.md#f15) | A | A | A | A | A | A |
| [C01](scenario-catalog.ru.md#c01) | A | A | A | A | A | A |
| [C02](scenario-catalog.ru.md#c02) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C03](scenario-catalog.ru.md#c03) | A | A | A | A | A | A |
| [C04](scenario-catalog.ru.md#c04) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C05](scenario-catalog.ru.md#c05) | A | A | A | A | A | A |
| [X01](scenario-catalog.ru.md#x01) | N | N | N | N | N | N |
| [X02](scenario-catalog.ru.md#x02) | N | N | N | A | A/O | A/O |

## etcd

| ID | [E](patroni-etcd-direct/user-experience.ru.md) | [F](patroni-etcd-odyssey/user-experience.ru.md) | [G](patroni-etcd-pgbouncer/user-experience.ru.md) | [I1](patroni-etcd-parallel/user-experience.ru.md) | [I2](patroni-etcd-odyssey-pgbouncer/user-experience.ru.md) | [I3](patroni-etcd-pgbouncer-odyssey/user-experience.ru.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [U01](scenario-catalog.ru.md#u01) | A | A | A | A | A/O | A/O |
| [U02](scenario-catalog.ru.md#u02) | A | A | A | A | A | A |
| [U03](scenario-catalog.ru.md#u03) | N | A | A | A | A | A |
| [U04](scenario-catalog.ru.md#u04) | A | A | A | A | A | A |
| [U05](scenario-catalog.ru.md#u05) | A | A | A | A | A | A |
| [U06](scenario-catalog.ru.md#u06) | A | A | A | A | A | A |
| [U07](scenario-catalog.ru.md#u07) | A | A | A | A | A/O | A/O |
| [U08](scenario-catalog.ru.md#u08) | A | A | A | A | A/O | A/O |
| [U09](scenario-catalog.ru.md#u09) | A | A | A | A | A | A |
| [U10](scenario-catalog.ru.md#u10) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U11](scenario-catalog.ru.md#u11) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U12](scenario-catalog.ru.md#u12) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U13](scenario-catalog.ru.md#u13) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U14](scenario-catalog.ru.md#u14) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F01](scenario-catalog.ru.md#f01) | A | A | A | A | A | A |
| [F02](scenario-catalog.ru.md#f02) | A | A | A | A | A | A |
| [F03](scenario-catalog.ru.md#f03) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F04](scenario-catalog.ru.md#f04) | N | A | A | A | A | A |
| [F05](scenario-catalog.ru.md#f05) | N | A | A | A | A/O | A/O |
| [F06](scenario-catalog.ru.md#f06) | A | A | A | A | A | A |
| [F07](scenario-catalog.ru.md#f07) | A | A | A | A | A | A |
| [F08](scenario-catalog.ru.md#f08) | A | A | A | A | A | A |
| [F09](scenario-catalog.ru.md#f09) | N | A | A | A | A | A |
| [F10](scenario-catalog.ru.md#f10) | A | A | A | A | A | A |
| [F11](scenario-catalog.ru.md#f11) | A | A | A | A | A | A |
| [F12](scenario-catalog.ru.md#f12) | A | A | A | A | A | A |
| [F13](scenario-catalog.ru.md#f13) | A | A | A | A | A | A |
| [F14](scenario-catalog.ru.md#f14) | A | A | A | A | A | A |
| [F15](scenario-catalog.ru.md#f15) | A | A | A | A | A | A |
| [C01](scenario-catalog.ru.md#c01) | A | A | A | A | A | A |
| [C02](scenario-catalog.ru.md#c02) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C03](scenario-catalog.ru.md#c03) | A | A | A | A | A | A |
| [C04](scenario-catalog.ru.md#c04) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C05](scenario-catalog.ru.md#c05) | A | A | A | A | A | A |
| [X01](scenario-catalog.ru.md#x01) | O | O | O | O | O | O |
| [X02](scenario-catalog.ru.md#x02) | N | N | N | A | A/O | A/O |

## consul

| ID | [H0](patroni-consul-direct/user-experience.ru.md) | [H1](patroni-consul-odyssey/user-experience.ru.md) | [H2](patroni-consul-pgbouncer/user-experience.ru.md) | [H3](patroni-consul-parallel/user-experience.ru.md) | [H4](patroni-consul-odyssey-pgbouncer/user-experience.ru.md) | [H5](patroni-consul-pgbouncer-odyssey/user-experience.ru.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [U01](scenario-catalog.ru.md#u01) | A | A | A | A | A/O | A/O |
| [U02](scenario-catalog.ru.md#u02) | A | A | A | A | A | A |
| [U03](scenario-catalog.ru.md#u03) | N | A | A | A | A | A |
| [U04](scenario-catalog.ru.md#u04) | A | A | A | A | A | A |
| [U05](scenario-catalog.ru.md#u05) | A | A | A | A | A | A |
| [U06](scenario-catalog.ru.md#u06) | A | A | A | A | A | A |
| [U07](scenario-catalog.ru.md#u07) | A | A | A | A | A/O | A/O |
| [U08](scenario-catalog.ru.md#u08) | A | A | A | A | A/O | A/O |
| [U09](scenario-catalog.ru.md#u09) | A | A | A | A | A | A |
| [U10](scenario-catalog.ru.md#u10) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U11](scenario-catalog.ru.md#u11) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U12](scenario-catalog.ru.md#u12) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U13](scenario-catalog.ru.md#u13) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U14](scenario-catalog.ru.md#u14) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F01](scenario-catalog.ru.md#f01) | A | A | A | A | A | A |
| [F02](scenario-catalog.ru.md#f02) | A | A | A | A | A | A |
| [F03](scenario-catalog.ru.md#f03) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F04](scenario-catalog.ru.md#f04) | N | A | A | A | A | A |
| [F05](scenario-catalog.ru.md#f05) | N | A | A | A | A/O | A/O |
| [F06](scenario-catalog.ru.md#f06) | A | A | A | A | A | A |
| [F07](scenario-catalog.ru.md#f07) | A | A | A | A | A | A |
| [F08](scenario-catalog.ru.md#f08) | A | A | A | A | A | A |
| [F09](scenario-catalog.ru.md#f09) | N | A | A | A | A | A |
| [F10](scenario-catalog.ru.md#f10) | A | A | A | A | A | A |
| [F11](scenario-catalog.ru.md#f11) | A | A | A | A | A | A |
| [F12](scenario-catalog.ru.md#f12) | A | A | A | A | A | A |
| [F13](scenario-catalog.ru.md#f13) | A | A | A | A | A | A |
| [F14](scenario-catalog.ru.md#f14) | A | A | A | A | A | A |
| [F15](scenario-catalog.ru.md#f15) | A | A | A | A | A | A |
| [C01](scenario-catalog.ru.md#c01) | A | A | A | A | A | A |
| [C02](scenario-catalog.ru.md#c02) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C03](scenario-catalog.ru.md#c03) | A | A | A | A | A | A |
| [C04](scenario-catalog.ru.md#c04) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C05](scenario-catalog.ru.md#c05) | A | A | A | A | A | A |
| [X01](scenario-catalog.ru.md#x01) | O | O | O | O | O | O |
| [X02](scenario-catalog.ru.md#x02) | N | N | N | A | A/O | A/O |

## Смысл объединений

Наборы с etcd, не используемым ни приложением, ни controller, объединены только по SQL/role-поведению при одинаковых ресурсах. Косвенное влияние colocation не приравнено к нулю и не измерено. Четыре профиля с Patroni без настроенного DCS неполны; это не исключает другой backend в том же наборе имён компонентов. Встроенный Raft DCS отмечен deprecated и оставлен вне подробных досье; H добавляет конкретный Consul, меняя исходный набор. Два порядка serial и parallel нигде не объединены.

## Открытые вопросы и способ закрытия

| O | Вопрос | Что уже установлено | Что ещё необходимо |
| --- | --- | --- | --- |
| O1 | Serial interoperability | S/S временная affinity выводится из двух закреплений; ошибка inner имеет outer propagation | Полные трассы/upstream fixtures Cancel, startup/GUC, prepared invalidation и COPY для обеих пар; без них нет общего binary compatibility verdict |
| O2 | Полная session virtualization | Установлены tracked GUC, protocol-cache и backend-local resources | Все GUC/SET ROLE/savepoint/rollback и extension combinations; произвольные значения не объявлены поддержанными |
| O3 | RTO и точные transport errors | Установлены таймеры и источники сообщений, включая PG/пулер/libpq | Реальные задержки, ОС/TCP timers и driver mapping; из настроек не следует абсолютный bound |
| O4 | Все комбинированные отказы | Разделены authority, WAL durability и routing | Формальная или trace-based проверка выбранных interleavings; нет исчерпывающего глобального safety proof |
| O5 | Другие DCS/поставки | H привязан к Consul server и Patroni adapter | Deprecated Raft DCS, ZooKeeper, Kubernetes, managed services и готовые HAProxy/VIP-композиции требуют отдельного end-to-end разбора |
| O6 | Statement pooling Odyssey / pipeline | Режим P принимается parser; время detach видно в коде | Полный контракт блоков Tx/pipeline/error recovery; не выводим равенство PgBouncer из совпадения имени режима |

**Неизмеренные величины не замаскированы как завершённые проверки.** Для каждой N есть локальная причина. Для каждой V/A есть выбранное условие. Для каждой A/O сохраняется явная граница; наличие досье не означает production certification.
