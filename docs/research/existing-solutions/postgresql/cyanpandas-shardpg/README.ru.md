# CyanPandas/ShardPG

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3`](https://github.com/CyanPandas/ShardPG/tree/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/CyanPandas--ShardPG`. Исходники проекта не изменялись.

## Ранний PartWAL experiment, не текущий ShardPG consensus
Pinned tree содержит `pg-partdist-src`, packaged PG binaries, gitlinks Citus (`ad266a2c0a3c9bdab1426ed33d1bc2d9a7d74f45`), PostgreSQL (`e9067809ee722ed18152baed2191eaf92d770b29`). `pg-raft-src`/active Raft protocol не найден. У gitlinks нет tracked `.gitmodules` URL mapping, поэтому guessed upstream не подставлялись. Packaged binaries не исполнялись, `pg-install` исключён sparse checkout.

README/source описывают per-partition WAL headers/demux/write routing, **не реализованные elections/commit**. [Header interface](https://github.com/CyanPandas/ShardPG/blob/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3/pg-partdist-src/include/partition_wal_header.h#L1-L45), [extension wiring](https://github.com/CyanPandas/ShardPG/blob/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3/pg-partdist-src/src/pg_partdist.c#L1-L65). Это log-partitioning precursor, выводы RDL/membership [другого ShardPG repo](../shardpg/README.ru.md) к нему не относятся. Одинаковое имя не означает одинаковый код.

Q1–Q3/Q8/Q13–Q17: представление partition WAL; stable consensus, committed-prefix apply, promotion/repair, snapshot/membership/client не установлены. Bounded tree/build/PartWAL review без build/tests/services. Далее: получить явные remotes gitlinks, если там релевантные патчи; глубокий PartWAL-only audit отдельно.

## Доступность и лицензия

- `CyanPandas/ShardPG`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
