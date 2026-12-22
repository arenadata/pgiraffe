# ShardPG / pg_partdist: Пользовательский опыт

[English](user-experience.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## Пользовательский путь

Приложение использует PG protocol и вход Citus/конкретного PG, выполняет SQL над зарегистрированными shard relations. Group leader и PG primary — разные понятия; нельзя обещать один глобальный writable адрес только на основании group-0 elections. Routing hook вызывается из ExecutorStart, но его remote branch возвращает ошибку, а Citus plans могут обходить эту проверку и обслуживаться Citus. Наличие функции RouteWriteRequest не означает прозрачную пересылку. [Caller][router-caller], [ветви][router].

## Видимость и совместимость

Шардовые tuple XID не являются native XID. При TSO действует timestamp snapshot; strict mode отказывает без timestamp, SERIALIZABLE запрещён. Это необходимо включать в оценку «как один PG»: протокол SQL совместим не со всеми обычными isolation/locking expectations. [Gate][access], [MVCC][mvcc], [kernel visibility][visibility-patch]. PREPARE требует собственного participant/verdict lifecycle. [Prepared][prepared], [verdict][verdict].

## Переключение и повтор

Изменение group leadership не переносит backend, temp objects или открытую transaction. Если SQL COMMIT reply потерян, один connection error не устанавливает исход. Идентификаторы внутренних операций/admission не являются универсальным client-request dedup/result API. В проверенных routing/transaction paths такого общего механизма не установлено. Конкретные драйверы и ошибки не запускались.

Read guards и TSO не равны доказательству per-request ReadIndex для любого SQL или direct access; точный контракт зависит от режима и freshness control projections. Полная authority/snapshot/lock композиция остаётся открытой. [Apply ordering][apply], [read gate][access].

## Для PGiraffe

Плюсы: group-specific fail-closed writes, отдельный terminal verdict и техническая возможность ремонта shard baseline. Цена: специальная schema registration, TSO, Citus, различающиеся SQL semantics и ручной выбор/настройка входа. Продуктовый контракт сложнее одиночного PG; перед заимствованием нужен явный supported-SQL scope.


## Границы доступного SQL contract

Group-level fresh quorum barrier реализован, но его public wrapper — административный standalone API; это не обещание автоматического ReadIndex для любого SELECT. Internal DTX command/outcome identity не является универсальным SQL retry API. PREPARE предупреждает о mixed managed/unmanaged shard writes, а ordinary unmanaged tables может не обнаружить: их атомарность нельзя выводить из шардового verdict. [Read API][read-api], [DTX caller][command-quorum], [scope][mixed-scope].

## Установленные ограничения native SQL

Для gated shard-marked relations utility guard отклоняет обычные VACUUM, CLUSTER, CREATE INDEX и REINDEX; ANALYZE в этой ветви отдельно разрешён. Это ограничения данного native SQL entry path, а не утверждение об отсутствии всех специальных maintenance APIs. В managed-cluster planner path runtime writes в Citus reference tables отклоняются. При active shard gating штатное logical-replication подключение также отвергается: native-XID grouping не является шардовым transaction contract. Это конкретные отличия от «одного обычного PostgreSQL», а не просто неизвестная совместимость. [Utility caller][utility-caller], [maintenance][maintenance-guard], [reference caller][reference-caller], [reference guard][reference-guard], [logical guard][logical-guard], [hook registration][auth-install].

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[mvcc]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L524-L595
[prepared]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L427-L460
[router]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/router/write_router.c#L119-L179
[router-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L356-L407
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385
[visibility-patch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0006-shard-visibility-hooks.patch#L1-L94

[mixed-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L354-L372

[read-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26529-L26554

[command-quorum]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L38505-L38543

[maintenance-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2679-L2755

[utility-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L583-L590

[reference-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L259-L274

[reference-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L326-L349

[logical-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L551-L573

[auth-install]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L1108-L1118

**Автоматический query gate и fresh quorum barrier — разные пути.** `ShardGuardCheckPlan` вызывает `ShardReplicaAccessGate` для relation из plan rtable; pure SELECT сначала может подождать reconciliation ingress. На рассматриваемом managed-shard пути `ShardLeaderGate` через rendezvous callbacks проверяет local role/readiness и `service_ready_term == current term`. В прогретом пути это чтение локального состояния под locks, а не новый `group_read_barrier_probe` с сетевым quorum для каждого SELECT. Service term публикуется после успешной promotion/catch-up проверки. Cold restoration, overrides и прочие SQL paths имеют отдельные условия. Это конкретный local service gate; не следует подменять им ReadIndex или полное доказательство snapshot/lock semantics. [Query caller][query-access-caller], [gate][local-service-gate], [role state][local-role-state], [service getter][service-check], [publication][service-publish], [wiring][role-hook-wiring].

**Цена baseline для доступности:** обычный `ShardBaselineEmitEx` требует независимый statement без ранее назначенного top XID и берёт `AccessExclusiveLock`; lock удерживается до конца вызывающей транзакции, включая запись END. Это приостанавливает обычные чтения и записи relation. Внутренний repair имеет узкое исключение для проверки transaction block, но не отменяет проверку assigned XID. Поэтому этот механизм нельзя описывать как online copy без остановки доступа. [Admission/locking][baseline-lock-scope].

**Native utility restrictions зависят от роли.** До проверки shard-marked whitelist вызывается отдельный replica-shell guard. Он проверяет mapping/dirty-promoted state и отдельно обрабатывает whole-database VACUUM/ANALYZE. Ветка replica guard намеренно не блокирует CREATE INDEX/REINDEX: они могут участвовать в локальном восстановлении schema/fileset перед replay. Это не отменяет запретов последующей marked-relation ветви и не удостоверяет произвольный SQL на follower. [Replica-specific branch][replica-utility].

[query-access-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L473-L498

[local-service-gate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L795-L870

[local-role-state]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31203-L31260

[service-check]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31367-L31383

[service-publish]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L17713-L17735

[role-hook-wiring]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1103-L1118

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930

[replica-utility]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2582-L2668
