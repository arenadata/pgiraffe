# xinrongpeng14-web/shardpg: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Прицельный source review; полный lifecycle-аудит не завершён.

## Область и authority

Эксперимент PG16/Citus с несколькими группами. Control consensus group 0 и physical histories data groups — разные authority. RDL event log хранит descriptors и ingress evidence с cluster/group/generation/node/local incarnation; native pg_wal, ParWAL bytes, relation files, shard transaction status и SQL projections — отдельные durable states. Ingress evidence не Raft entry и не продвигает commit само по себе. Патчи PG и optional native prepared-finish hook меняют контракт; stock PG с extension не эквивалентен.

Исходники: [pg-raft-src/include/raft_durable_log.h:1–114](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L114).

## Устойчивость physical bytes и descriptors

RDL write_event пишет header и payload, затем fdatasync до публикации event offset; неопределённая запись может poison journal. Commit — отдельный durable event. Hardstate использует temp/sync/rename/directory-sync. Follower commit ограничен entries, сопоставленными этим request, не чужим local tip; freshness — term затем index, commit требует current term. Это устанавливает выбранные границы Figure 2. Но не доказывает identical history у каждого physical bytes/descriptor consumer при всех ingress races: полный concurrency audit ещё открыт.

Исходники: [pg-raft-src/src/raft_durable_log.c:1730–1798](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798), [pg-raft-src/src/raft_consensus.c:4162–4225](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4162-L4225), [pg-raft-src/src/raft_consensus.c:15976–16031](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16031), [pg-raft-src/src/raft_consensus.c:20529–20558](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20558).

## Native callbacks и prepared outcome

PartWALXactCallback PRE_COMMIT посылает fileset/freeze updates, затем PartWALFlush(...,true). PRE_PREPARE вызывает PartDistDtxPrePrepare: DATA/PREPARE prefix должен достичь quorum до native EndPrepare; committed marker запрещён, поскольку rollback возможен. Utility interception захватывает gid перед PREPARE и вызывает PartDistDtxOnFinishPrepared перед COMMIT/ROLLBACK PREPARED. Ветки coordinator-driven shardpg_fc_ используют canonical timestamp/decision без нового local timestamp. Matching kernels проверяют после блокировки original GXACT; старые kernels отказывают до utility. dtx_pending_apply_verdict сначала реплицирует verdict в quorum каждого shard или проверяет moved branch replay, затем вызывает ShardXidDecisionWrite для terminal status. Failed delivery возвращает false и сохраняет pending state. Native prepared state, coordinator decision и shard visibility — три разные стадии.

Исходники: [pg-partdist-src/src/pg_partdist.c:173–241](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L173-L241), [pg-partdist-src/src/pg_partdist.c:590–615](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L590-L615), [pg-partdist-src/src/dtx/dtx_participant.c:427–460](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L427-L460), [pg-partdist-src/src/dtx_pending.c:1332–1385](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385).

## Projection, restart и состав

Control SQL projection использует term fence. Текущий `ctrl_apply_finish` после SQL COMMIT flush-ит `XactLastCommitEnd`, затем под guard владельца продвигает shared `last_applied`; abort/prepare не продвигают его. Early-cursor rollback comment в `raft_apply.c` исторический, это не текущий порядок публикации. Post-commit errors fence-ят группу; idempotent restart между SQL effects, RDL и hardstate остаётся отдельной доказательной обязанностью. Membership module разделяет appended/effective и committed configuration, требует old и new majorities; admin capability устанавливает change control group, не автоматический physical admission произвольной data group. RDL snapshot не равен relation-files baseline. Дополнения ниже устанавливают source ordering maintenance-baseline/replay/resumable admission. Physical transport/fork coverage, concurrent errors и integration fault tests остаются неполными; ACTIVE admission не выдаёт vote.

Исходники: [pg-raft-src/src/raft_apply.c:328–458](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_apply.c#L328-L458), [pg-raft-src/src/raft_membership.c:291–308](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L291-L308), [pg-raft-src/src/raft_membership.c:545–585](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585), [pg-raft-src/src/raft_consensus.c:1820–1838](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838).

## Владение состоянием и восстановление

| Состояние и владелец | Устойчивость |допустимая регрессия | Recovery / snapshot |
| --- | --- | --- | --- |
| Hardstate; group owner | Temp/sync/rename/dirsync | Term/vote каждой группы | Group reload; identity fences |
| RDL; journal owner | Event fdatasync; poison при uncertain error | Entries, ingress, commit различны | Scan с identity без blind cursor reuse |
| ParWAL/physical/shard clog | Отдельная persistence physical и verdict | DATA/PREPARE до terminal verdict | Pending decision retry; staged baseline source path разобран ниже, runtime install не испытан |
| SQL projection/applied cursor | SQL COMMIT + native WAL flush до cursor | Abort не продвигает; post-commit error fence | Повтор после эффекта до сохранённого cursor требует idempotent recovery |

## Состояние и crash windows

Владелец и устойчивость разделены: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state и PGDATA не являются одной атомарной записью. Потеря volatile cursors допустима только при восстановлении из авторитетной истории. Таблица ниже фиксирует границы установленных выводов.

| Требование → путь | Persistence/error/restart → статус |
| --- | --- |
| Durable RDL → event fsync |module tests успешны; PG integration частично |
| Prepared verdict → shard quorum → clog |source ordering установлен; GXACT restart частично |
| SQL projection → last_applied |Post-commit flush/cursor guard; полная restart composition не доказана |
| Physical baseline → membership |OPEN/END/checkpoint/admission source ordering разобран ниже; transport/fork/concurrency/runtime не закрыты |

## Ответы Q1–Q20

| Q | Механизм или граница |
| --- | --- |
| Q1 | Native WAL и partition stream |
| Q2 | RDL index и physical PLSN отдельно |
| Q3 | Term и generation/incarnation |
| Q4 | Hardstate/RDL/ParWAL/SQL projections |
| Q5 | Descriptors, ingress и txn markers различны |
| Q6 | Current-term commit + data-group identity-bound OP_NOOP; capture требует committed epoch. |
| Q7 | Патченные WAL/buffer hooks; dedicated native consensus rmgr в этом разборе не установлен. |
| Q8 | RDL term/index reconstruction отдельно от native WAL-position term map. |
| Q9 | Snapshot не physical baseline |
| Q10 | Commit cap по matched request |
| Q11 | Ingress/repair fences; полный repair неполон |
| Q12 | Capture проверяет last-commit+pending_ingress < capacity-2; это не bound native WAL/PGDATA divergence или времени repair. |
| Q13 | Стоимость repair не измерена |
| Q14 | Custom partition storage; persistence proof частичен |
| Q15 | Maintenance baseline/admission receipt установлены; transport/fault tests частично |
| Q16 | Shard verdict gates отдельно от native MVCC |
| Q17 | Fresh group quorum read barrier реализован; arbitrary SQL snapshot/lock composition не доказана. |
| Q18 | Applied cursor после callback flush; SQL ProcArray exit раньше callback — это разные publication points. |
| Q19 | Read/lock interactions не завершены |
| Q20 | Epoch barrier + settlement всего captured decision prefix; это отдельный RDL, не native-WAL-only design. |

## Проверки и незавершённое

Выполнено повторно: `test_raft_durable_log.py`, 2 tests passed (2026-12-18), isolated C module; не PG integration, не power loss. Остальные результаты прежнего прохода см. README. Полный PG16/Citus build, physical baseline install, data-group admission и concurrent prepared recovery не выполнены. Последующие source-only дополнения ниже прослеживают baseline producer/replay/admission ordering.

[Краткое досье и ранее проверенные источники](README.ru.md).

## Physical learner admission имеет durable proof path

data_learner_baseline_read проверяет fixed file size, regular/single-link/no-symlink identity, две checksum, system/node/cluster/group/generation/incarnation, invitation index/term/request, baseline index/PLSN bounds и покрытие baseline end импортированными commit/PLSN. Он sync-ит proof file/datadir и повторно проверяет named inode. Creation пишет exclusive nonce temp, sync, rename и sync datadir; interrupted temps сохраняются, но не становятся authority. Admission требует ACTIVE replica, anchored local history и baseline catalog match. Catalog inspection берёт ConditionalLockRelationOid(AccessShareLock), возвращая EAGAIN вместо инверсии lock order с baseline emitter. Он сверяет durable checkpoint>=import_plsn, fileset mappings и baseline_durable=true с recovered catalog. Learner admission поэтому не сводится к numeric catch-up, но proof checks сами не устанавливают весь physical import writer/restart path. Data groups используют membership protocol state, а raft_membership_change_supported разрешает admin changes только control group 0.

[pg-raft-src/src/raft_consensus.c:3705–3795](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3795), [pg-raft-src/src/raft_consensus.c:3798–3920](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3798-L3920), [pg-raft-src/src/raft_consensus.c:1820–1838](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838).

## Producer baseline, replay и возобновление admission

Producer baseline — maintenance protocol, не online fuzzy snapshot. shard_baseline_emit → ShardBaselineEmitEx отвергает statement с assigned XID/prior writes, берёт AccessExclusiveLock (bounded acquisition 30s), стабилизирует heap/index/TOAST fileset и регистрирует файлы до capture FPI. Он drain-ит ранний captured WAL до FULL, устанавливает native WAL ordering, посылает targeted FULL/CTRL, drain, chunked full-page images, ещё drain, экспортирует allocator/vacuum/CLOG shard и SHARD_MVCC identity, затем matching END только при неизменном capture-loss epoch. Ошибка сохраняет divergence/incomplete state; один END не очищает source divergence marker. Targeted FULL обрезает только целевой replica; остальные сохраняют страницы.

На replay FULL пишет durable OPEN до truncation, END пишет END_SEEN вместо COMPLETE. Replay checkpoint flush-ит buffers relations, smgrimmedsync-ит существующие forks, EnhancedClogSync-ит decisions, сохраняет allocator/reclamation metadata и XID-map/cursor checkpoint (strict file sync → rename → directory sync). Лишь затем ReplayBaselineFinalizeIfDurable пишет COMPLETE и снимает pending. Restart использует checkpoint at/after baseline, иначе начинает с base-1 для обработки FULL; сохранённый OPEN/END_SEEN блокирует incomplete copies. Это конкретный порядок pages/status/cursor/publication, а не только marker с именем snapshot.

Learner import остаётся never-voted STAGING: проверяются authenticated origin и точный retained prefix; RDP import сохраняет minimum reader capability/origin, entries, commit и config checkpoint без выдачи physical/replay progress. Physical inventory проверяется независимо. Admission требует matching committed FULL/END, replay_catchup до import_plsn, catalog/baseline proof, затем durable admission receipt до history/seen/hardstate и ACTIVE publication. Resume сверяет тот же receipt и frozen prefix вместо импорта иной history после crash. Durable hardstate/log восстанавливаются до открытия live group slot. Return явно содержит voting_granted_by_this_operation=false и source_cleanup_allowed=false. ACTIVE local admission поэтому не voter change и не разрешение удалять donor. Точное покрытие physical transport/redo, concurrent errors и всех поддерживаемых relation forks ещё требует integration tests; трасса не удостоверяет весь data-group protocol.

[pg-partdist-src/src/wal/shard_fileset.c:844–920](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920), [pg-partdist-src/src/wal/shard_fileset.c:980–1125](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L980-L1125), [pg-partdist-src/src/replay/replay_worker.c:2233–2278](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L2233-L2278), [pg-partdist-src/src/replay/shard_replay.c:2200–2245](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L2200-L2245), [pg-partdist-src/src/replay/shard_replay.c:2620–2643](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L2620-L2643), [pg-partdist-src/src/replay/shard_replay.c:3310–3441](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L3310-L3441), [pg-partdist-src/src/replay/replay_checkpoint.c:220–278](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_checkpoint.c#L220-L278), [pg-raft-src/src/raft_consensus.c:28155–28210](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28155-L28210), [pg-raft-src/src/raft_consensus.c:28345–28545](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545), [pg-raft-src/src/raft_data_prefix.c:159–204](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_data_prefix.c#L159-L204).

<a id="static-2026-12-22"></a>

## Статическое углубление 2026-12-22

Уточнён текущий путь control apply: исторический комментарий о cursor, опередившем SQL rollback, не заменяет проверку `ctrl_apply_finish`. Текущий callback flush-ит native commit WAL до публикации cursor; ACK follower отдельно не ждёт SQL apply. См. [подробную цепочку](commit-barrier-analysis.ru.md) и [реестр](source-verification.ru.md). [Callback][apply], [ACK][follower].

[Six-question brief](analysis-brief.ru.md) · [Components](project-overview.ru.md) · [Diagrams](architecture-overview.ru.md) · [Commit/recovery chains](commit-barrier-analysis.ru.md) · [Source register](source-verification.ru.md) · [UX](user-experience.ru.md) · [Administration](admin-experience.ru.md) · [PGiraffe takeaways](design-takeaways.ru.md).


Уточнение granularity: ParWAL entry в RDL содержит descriptor и hex-копию physical payload; ingress evidence — отдельный event. [Encoder][entry-encode], [append][entry-store], [полная цепочка](commit-barrier-analysis.ru.md).

## Результат независимой перепроверки

Разделены ordinary COMMIT и registered/legacy PREPARE; схема больше не помещает quorum до callback. Проверены data-group epoch admission, fresh group read quorum и DTX captured-prefix settlement. Native ProcArray exit и applied-cursor callback — разные границы. Mixed managed/unmanaged writes не имеют доказанной общей атомарности. [Подробности](commit-barrier-analysis.ru.md), [batch][prepare-wrapper], [epoch][capture-epoch], [read quorum][read-probe], [SQL publication][pg-callback-order].

[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[follower]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20580

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[prepare-wrapper]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L167-L188

[capture-epoch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L7280-L7345

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

**Divergence marker имеет собственную persistence-цепочку.** `ShardMarkDiverged` сериализует запись с storage/conflict-replay переходами. Writer требует `fsync=on`, пишет exclusive temporary file, синхронизирует файл, делает durable rename и directory sync. Поэтому успешно установленный marker не откатывается вместе с SQL ABORT. Он записывается уже после замеченной ошибки replication: это не общий pre-modification intent и не доказательство, что любой crash после изменения страницы обязательно оставит marker. Marker также не исправляет сами страницы. [Caller/locks][divergence-marker], [file protocol][divergence-sync].

**Автоматический query gate и fresh quorum barrier — разные пути.** `ShardGuardCheckPlan` вызывает `ShardReplicaAccessGate` для relation из plan rtable; pure SELECT сначала может подождать reconciliation ingress. На рассматриваемом managed-shard пути `ShardLeaderGate` через rendezvous callbacks проверяет local role/readiness и `service_ready_term == current term`. В прогретом пути это чтение локального состояния под locks, а не новый `group_read_barrier_probe` с сетевым quorum для каждого SELECT. Service term публикуется после успешной promotion/catch-up проверки. Cold restoration, overrides и прочие SQL paths имеют отдельные условия. Это конкретный local service gate; не следует подменять им ReadIndex или полное доказательство snapshot/lock semantics. [Query caller][query-access-caller], [gate][local-service-gate], [role state][local-role-state], [service getter][service-check], [publication][service-publish], [wiring][role-hook-wiring].

[divergence-marker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4925-L4975

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[query-access-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L473-L498

[local-service-gate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L795-L870

[local-role-state]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31203-L31260

[service-check]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31367-L31383

[service-publish]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L17713-L17735

[role-hook-wiring]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1103-L1118
