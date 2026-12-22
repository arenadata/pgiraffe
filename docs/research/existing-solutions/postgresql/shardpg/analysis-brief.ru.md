# ShardPG / pg_partdist: бриф по шести вопросам

[English](analysis-brief.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

**ShardPG — патченный PG16/Citus с C-расширениями `pg_raft` и `pg_partdist`, где control group и группы данных согласуют разные состояния.** Data group связывает записи partition WAL с устойчивым RDL; последующий replay и shard-MVCC имеют собственные границы. Это не готовая замена репликации всего экземпляра PostgreSQL.

## 1. Как согласованы log и WAL?

ParWAL хранит физическую историю шарда; RDL — descriptor и физический payload в hex, а также отдельные ingress/commit events. Replay и shard visibility продвигаются отдельно. [Механизм][identity], [flush][flush].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 2. Клиент при failover

Роли меняются по группам, не для всего PG. Citus и metadata задают маршрутизацию; локальный routing hook может отклонить remote write вместо пересылки. Перенос SQL-сессии и общая дедупликация запросов не установлены. [Caller][router-caller], [remote branch][router].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 3. Начальное состояние

Нужна maintenance physical baseline, затем replay/checkpoint и identity-bound receipt. RDL snapshot сам по себе не является копией relations. [Baseline][baseline], [admission][admission].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 4. Смена состава

Есть effective/committed конфигурации и обе majorities; admin support ограничен control group. Learner ACTIVE и получение vote — разные переходы. [Machine][effective], [scope][membership-scope].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 5. Кто реплицирует

Data-group path использует ParWAL и собственный Raft через SQL/libpq RPC. Native PG streaming всего инстанса не описывает эту схему; native COMMIT/PREPARE и local WAL переиспользуются. [Wiring][hook], [transport][proto].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 6. Объект журнала

Согласуются group operations: ParWAL entries несут descriptor и физические bytes в hex, control entries — управляющие metadata. Ingress evidence — отдельный local event; entry не равна SQL statement или native WAL record. [Types/contract][identity], [writer][rdl], [payload envelope][entry-encode].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).


[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[effective]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585
[flush]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2533-L2607
[hook]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1220-L1255
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[proto]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15430-L15542
[rdl]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798
[router]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/router/write_router.c#L119-L179
[router-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L356-L407

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
