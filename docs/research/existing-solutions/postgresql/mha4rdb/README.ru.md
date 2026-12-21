# turtacn/mha4rdb

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`db44683bb6e940b1b6733c92151480d00c4c743c`](https://github.com/turtacn/mha4rdb/tree/db44683bb6e940b1b6733c92151480d00c4c743c). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/turtacn--mha4rdb`. Исходники проекта не изменялись.

## Design repository с предположением внешнего engine
Unpinned candidate, HEAD разрешён 2026-12-17. Tracked tree содержит Markdown/diagrams/license, executable agent/adapter/Raft не найден. README предполагает встроенный/integrated Raft Vastbase и management API. Нарисованный `raft/` — proposed layout, не checked-in engine. [Предположение](https://github.com/turtacn/mha4rdb/blob/db44683bb6e940b1b6733c92151480d00c4c743c/README.md#L8-L27), [prerequisite](https://github.com/turtacn/mha4rdb/blob/db44683bb6e940b1b6733c92151480d00c4c743c/README.md#L44-L52).

Design context, не доступное PG consensus solution. Data/control payload/stable vote/commit/apply/fencing/membership/bootstrap/snapshot/client нельзя трассировать по diagrams. Private Vastbase internals не предполагаются. Bounded tree/design review, build/tests невозможны. Q1–Q20 не заданы доступной реализацией. Далее: получить/pin actual source/API при публикации.

## Доступность и лицензия

- `turtacn/mha4rdb`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/turtacn/mha4rdb/blob/db44683bb6e940b1b6733c92151480d00c4c743c/LICENSE).
