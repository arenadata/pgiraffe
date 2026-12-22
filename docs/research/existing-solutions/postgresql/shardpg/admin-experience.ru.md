# ShardPG / pg_partdist: Развёртывание и администрирование

[English](admin-experience.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## Поставка и настройка

Нужны согласованные PG16 baseline + patches, Citus с его patches, C extensions `pg_partdist`/`pg_raft` и вспомогательные identity/history utilities. Makefiles устанавливают существенно больше одного модуля; размер процессов не равен размеру операционной поставки. Классы 3+4 требуют сопровождать PG/Citus ABI, native WAL и форматы identity. [Build][build], [Raft build][raft-build], [patch set][patches].

`pg_raft_initdb` принимает node ID, cluster UUID, genesis voters, создаёт только новый PGDATA и отказывает в adoption существующего. Initdb/init-history не дают membership. Node IDs и incarnation нельзя копировать произвольным `cp`; shared cluster identity и local replica identity различны. [CLI][init], [identity][identity].

Missing history/hardstate не разрешают runtime заново инициализировать прошлую identity: generic first-bootstrap authorization здесь безусловно возвращает false. Это не запрет controlled fresh init: `pg_raft_initdb` создаёт историю только нового PGDATA, а learner STAGING имеет отдельный допуск. Не подменять rejoin удалением файлов. [Runtime guard](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4520-L4552).

## Bootstrap и эксплуатация

Настроить preload, node/group metadata, адреса SQL RPC и TSO; затем зарегистрировать/создать shard relations и выполнить предусмотренный baseline/admission. Это описание source stages, не проверенный deployment runbook. Обычная копия PGDATA не доказывает admitted data-group state. [Wiring][hook], [baseline][baseline], [proof][proof].

Диагностировать отдельно journal head/commit, apply, PLSN/checkpoint, pending verdict, identity, divergence и effective membership. Backpressure ring — самостоятельный механизм, не численно установленный предел стоимости ремонта. [Queue][queue], [verdict][verdict], [effective state][effective].

## Изменения, repair и обновления

Control membership machine не означает готовую команду online изменения любого data group. Physical baseline — maintenance protocol с locks и дополнительным I/O; ACTIVE не означает vote. Сбой после DATA требует сохранить divergence/pending evidence и пройти reconciliation; удаление файла не является repair procedure. [Scope][membership-scope], [admission][admission], [error][replicate].

Major PG/Citus upgrade, смешанные версии WAL/patches, все tablespaces/forks и безопасный перенос существующей БД не доказаны как единая процедура. Точная стоимость baseline, donor load, latency и RTO не измерялась. Предыдущие module-test logs сохранены; новых запусков нет.


## Недоступная операция lifecycle

`pg_raft_group_reset` в этой ревизии безусловно возвращает FEATURE_NOT_SUPPORTED до изменения групп или файлов: bulk reset выключен. Это установленное отсутствие поддержанной операции в данном API, а не просто непроверенная инструкция администратора. Сохранение identity/history и штатные scoped admission/recovery остаются отдельными путями. [Disabled API](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32001-L32013).

## Установленные ограничения native SQL

Для gated shard-marked relations utility guard отклоняет обычные VACUUM, CLUSTER, CREATE INDEX и REINDEX; ANALYZE в этой ветви отдельно разрешён. Это ограничения данного native SQL entry path, а не утверждение об отсутствии всех специальных maintenance APIs. В managed-cluster planner path runtime writes в Citus reference tables отклоняются. При active shard gating штатное logical-replication подключение также отвергается: native-XID grouping не является шардовым transaction contract. Это конкретные отличия от «одного обычного PostgreSQL», а не просто неизвестная совместимость. [Utility caller][utility-caller], [maintenance][maintenance-guard], [reference caller][reference-caller], [reference guard][reference-guard], [logical guard][logical-guard], [hook registration][auth-install].

[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/Makefile#L1-L76
[effective]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585
[hook]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1220-L1255
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[init]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/tools/pg_raft_initdb#L1-L72
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[proof]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3920
[queue]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1868-L1956
[raft-build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/Makefile#L1-L70
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385

[maintenance-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2679-L2755

[utility-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L583-L590

[reference-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L259-L274

[reference-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L326-L349

[logical-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L551-L573

[auth-install]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L1108-L1118

**Цена baseline для доступности:** обычный `ShardBaselineEmitEx` требует независимый statement без ранее назначенного top XID и берёт `AccessExclusiveLock`; lock удерживается до конца вызывающей транзакции, включая запись END. Это приостанавливает обычные чтения и записи relation. Внутренний repair имеет узкое исключение для проверки transaction block, но не отменяет проверку assigned XID. Поэтому этот механизм нельзя описывать как online copy без остановки доступа. [Admission/locking][baseline-lock-scope].

**Divergence marker имеет собственную persistence-цепочку.** `ShardMarkDiverged` сериализует запись с storage/conflict-replay переходами. Writer требует `fsync=on`, пишет exclusive temporary file, синхронизирует файл, делает durable rename и directory sync. Поэтому успешно установленный marker не откатывается вместе с SQL ABORT. Он записывается уже после замеченной ошибки replication: это не общий pre-modification intent и не доказательство, что любой crash после изменения страницы обязательно оставит marker. Marker также не исправляет сами страницы. [Caller/locks][divergence-marker], [file protocol][divergence-sync].

**Native utility restrictions зависят от роли.** До проверки shard-marked whitelist вызывается отдельный replica-shell guard. Он проверяет mapping/dirty-promoted state и отдельно обрабатывает whole-database VACUUM/ANALYZE. Ветка replica guard намеренно не блокирует CREATE INDEX/REINDEX: они могут участвовать в локальном восстановлении schema/fileset перед replay. Это не отменяет запретов последующей marked-relation ветви и не удостоверяет произвольный SQL на follower. [Replica-specific branch][replica-utility].

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930

[divergence-marker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4925-L4975

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[replica-utility]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2582-L2668
