# orioledb/orioledb

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`a9c794eb2e9a9dad11af52807b7fead8d3dea14e`](https://github.com/orioledb/orioledb/tree/a9c794eb2e9a9dad11af52807b7fead8d3dea14e). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/orioledb--orioledb`. Исходники проекта не изменялись.

## Storage для репликации, Raft engine в checkout нет
README называет row-level WAL оптимизированным для будущей Raft replication. Это applicability/design claim, не реализованный протокол. [Формулировка](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/README.md#L32-L35). Source/build inspection нашёл row-level WAL/parallel recovery, но не Raft log/vote/term/current-term commit. Код использует PG logging primitives; undo/row-level representation — существенное отличие от heap WAL, не готовый consensus. [WAL](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/src/recovery/wal.c#L14-L64).

Установлена топология OrioleDB row-level logging через PG WAL/recovery, отдельный Raft log/metadata не найден. Q1–Q3/Q8/Q13–Q17: интересный undo/parallel-apply substrate, но snapshots/membership/fencing/retry/SQL ReadIndex требуют реальной consensus integration. Корректность native storage/SQL вне этой проверки.

README сверён с tracked source/build symbols; build/tests/services не запускались, рабочий пользовательский OrioleDB/Postgres не менялся. Это **storage-engine candidate**, не готовый Raft-for-PG. Далее: при появлении отдельной replication branch/repo закрепить и изучить её; не достраивать скрытый код из описания архитектуры.

## Доступность и лицензия

- `orioledb/orioledb`: публичные исходники; основание лицензии: [LICENSE-APACHE.txt (Apache-2.0)](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/LICENSE-APACHE.txt), [LICENSE-POSTGRESQL.txt (PostgreSQL-style)](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/LICENSE-POSTGRESQL.txt).
