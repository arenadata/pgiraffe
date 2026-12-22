# ShardPG / pg_partdist: Барьер консенсуса, PostgreSQL и восстановление

[English](commit-barrier-analysis.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

<a id="mechanism"></a>
## 1. Механизм: согласовать physical prefix и отдельно разрешить видимость

**Здесь нет одного flush-барьера над всем `pg_wal`.** WAL capture формирует ParWAL по шардовым relations. PRE_COMMIT сначала передаёт DATA, затем отдельный COMMIT marker; PRE_PREPARE передаёт DATA/PREPARE без COMMITTED marker. Consensus группы удостоверяет prefix, а shard status/visibility определяют смысл транзакции. [Callbacks][capture], [flush ordering][flush], [prepared][prepared].

```text
SQL / patched WAL insert → pending capture
  PRE_COMMIT: local DATA flush → DATA quorum → COMMIT marker → marker quorum
  PRE_PREPARE (registered batch): local DATA → PREPARE records → whole-prefix quorum
  PRE_PREPARE (legacy): DATA flush/quorum → PREPARE prefix flush/quorum
native COMMIT/PREPARE and shard terminal verdict remain distinct stages
```

Порядок native COMMIT дополнен `pre_record_commit_hook` после всех PRE_COMMIT callbacks, чтобы решение координатора не обгоняло PREPARE участников. Это конкретное изменение ядра; callbacks LIFO сами по себе такой порядок не выражают. [Call site patch][pre-record].

**PREPARE имеет разные пути.** `PartDistDtxPrePrepare` сначала выполняет capture/driver registration и выбирает batch только для зарегистрированной first-shard branch. В этом режиме `PartWALFlushPrepareData` делает local drain без отдельного quorum, затем Finish добавляет PREPARE pair и подтверждает весь prefix. Legacy path сохраняет предыдущие отдельные replication calls. Поэтому нельзя рисовать DATA-quorum до входа в callback или считать два quorum round trips обязательными для любого PREPARE. [Wrapper][prepare-wrapper], [local drain][prepare-drain], [prefix confirmation][prepare-prefix].

## 2. Координаты и владельцы

| Состояние | Координата и владелец | Граница вывода |
| --- | --- | --- |
| Native WAL | origin LSN/TLI, PostgreSQL | Не равен PLSN/Raft index |
| ParWAL | partition PLSN, physical writer | Устойчивые bytes ещё не означают committed transaction |
| RDL | group index/term, journal owner | Entries, ingress и commit events различны |
| Consensus apply | Group cursor и SQL projection, включая DTX decisions | Не равен RDL persistence или physical heap replay |
| Visibility | shard XID, terminal verdict, timestamps | Не выводится из native CLOG для shard tuples |

Ingress identity включает cluster/group/generation/node/incarnation. Pending ingress — устойчивый след незаконченной координации хранилищ, не дополнительный голос или commit. Follower ingress записывает descriptor и PLSN атомарным journal event; caller обязан независимо доказать physical bytes. [Формат и обязанности][identity].

**Consensus apply не означает physical replay.** `group_apply_pending_inner` для data group вызывает `data_apply_advance`: тот через SPI обновляет `follower_partition_map.applied_part_lsn` и регистрирует DTX decisions. Setter выполняет SQL INSERT/UPDATE, а не redo страниц. Shared `last_applied` завершается transaction callback; физический replay имеет собственную позицию и checks при admission/promotion. Название `applied_part_lsn` не заменяет доказательство replay. [Dispatcher][projection-dispatch], [data projection][projection-data], [setter][projection-setter].

## 3. Сохранение и ACK

`write_event` проверяет ownership, пишет header/payload, вызывает `fdatasync`, затем публикует offset/sequence. Неопределённая ошибка poison-ит handle; последующий вызов не превращает её в успех. Hardstate пишет временный файл, синхронизирует его, rename-ит и sync-ит datadir. [Event writer][rdl], [hardstate][hardstate].

Follower ограничивает commit последним entry, совпадение которого доказано этим RPC, затем сохраняет hardstate; ACK не ждёт SQL apply. Leader вычисляет membership-aware candidate и проверяет current term. Joint membership требует большинства обоих наборов. Эти guards подтверждены локально; полное доказательство всех transport/concurrency переходов не выполнено. [Follower][follower], [leader][current-term], [quorums][membership].

## 4. Native transaction и физические страницы

PRE_COMMIT не отменяет предшествующее выполнение SQL и изменение страниц. Ошибка replication abort-ит SQL, но физическое truncate не обязано откатываться. `PartWALReplicateTouched` сохраняет нетранзакционный divergence marker, когда physical modification могла уже состояться; отсутствие установленного hook также fail-closed. Это детекция/repair requirement, не доказательство отсутствия физических изменений. [Failure path][replicate].

Replica pages несут origin LSN: patched FlushBuffer может пропускать native `XLogFlush` для управляемых relations. Защитой должен быть durable ParWAL и проверенный replay/admission, а не несуществующий local PG LSN. [Buffer patch][buffer-patch]. Поэтому привычную формулу native WAL-before-data нельзя без проверки переносить на этот storage.

Shard visibility использует свой status и `commit_ts < start_ts`; при активном TSO snapshot транзакции остаётся фиксированным независимо от запрошенного PG isolation level. SERIALIZABLE для таких tuples отклоняется. Это изменение пользовательского контракта, а не просто репликация физических страниц. [MVCC][mvcc], [gate][access]. Полный охват всех SLRU, bulk, unlogged/temp и external tablespaces не установлен: патчи и relation lifecycle требуют отдельного доказательства; свойства обычного PG16 не заменяют его.

## 5. 2PC и публикация control apply

`dtx_pending_apply_verdict` сначала подтверждает verdict в quorum каждого затронутого шарда либо проверяет replay перемещённой ветви. Только потом публикуется terminal shard status. Сбой сохраняет pending outcome. Native GXACT и shard verdict связаны через scoped prepared-finish hooks; прежний локальный timestamp не подменяет решение координатора. [Verdict][verdict], [finish prepared][prepared].

**Уточнение прежнего разбора:** комментарий `raft_apply.c` описывает исторический rollback SQL projection после раннего shared cursor. Текущий `ctrl_apply_finish` публикует cursor после SQL COMMIT и `XLogFlush(XactLastCommitEnd)`; abort/prepare не продвигают его. Ошибка после COMMIT fence-ит группу и оставляет повторное применение задачей recovery. API apply не разрешает произвольный transaction block. Нельзя считать старый комментарий описанием всех текущих путей. [Callback][apply], [API][apply-api], [исторический комментарий][old-comment]. Это улучшенная цепочка публикации, а не полный formal proof атомарности SQL/RDL/hardstate.

## 6. Аналог Figure 8 и restart

Старая entry может сохраниться в RDL без commit; current-term guard не позволяет объявить её окончательной только по числу копий. Удаление такого suffix требует согласовать физическую историю ParWAL и fencing; native SQL ROLLBACK не ремонтирует произвольные relation pages. `control_term_barrier` также содержит data-group ветвь с identity-bound epoch `OP_NOOP`; managed capture проверяет наличие такого committed epoch текущего term. Это конкретный local-admission guard, а не только аналогия с control group. [Epoch creation][data-term], [capture guard][capture-epoch]. [Current term][current-term], [control barrier][control-term], [physical failure][replicate]. Это условный разбор переходов по коду, без воспроизведения Figure 8.

## 7. Baseline, checkpoint и admission

Maintenance baseline удерживает relation lock, фиксирует fileset и выдаёт FULL/FPI/CLOG/MVCC/END. FULL требует durable OPEN до разрушительной записи; END даёт END_SEEN. COMPLETE допустим после buffer/fork/status/cursor checkpoint. Receipt связывает identity, invitation и диапазон import с baseline; она сохраняется до hardstate/ACTIVE. ACTIVE не означает автоматически voter и не разрешает очистить donor. [Producer][baseline], [end][baseline-end], [replay][replay], [checkpoint][checkpoint], [proof][proof], [admission][admission].

Повторный restart должен опираться на эти durable stages, а не только на SQL metadata или численно догнавший PLSN. Полнота всех forks/DDL и согласованность каждого interrupted install остаются условными. Состав data-group admin API ограничен отдельно от наличия membership engine. [Scope][membership-scope].


**Содержимое RDL:** `raft_journal_encode` сериализует operation, descriptor payload и `hex`. Для `RAFT_OP_PARWAL` обязательны валидный descriptor и hex-байты соответствующего размера; весь envelope передаётся в `rdl_append`/`rdl_append_follower_ingress`. Поэтому RDL содержит копию физических ParWAL bytes в hex, а не только указатель на другой файл. Control entries могут не иметь `hex`; отдельное ingress evidence не становится дополнительной Raft entry. [Кодирование][entry-encode], [сохранение][entry-store].

## Уточнение control apply: cursor и видимость SQL различны

`ctrl_apply_finish` защищает публикацию applied cursor, а не откладывает само SQL execution до callback. В PG16 baseline `ProcArrayEndTransaction` предшествует XACT_EVENT_COMMIT callback. При `synchronous_commit=off` дополнительные native WAL flush и advancement cursor происходят после этого выхода из ProcArray; нельзя обещать, что все SQL effects впервые становятся наблюдаемыми только после callback flush. Ownership/commit-index guards и fencing подтверждены; единая atomic publication SQL/RDL/hardstate из них не следует. [Native order][pg-callback-order], [callback][apply].

## Свежая authority и разрешение отсутствующего решения

В коде реализован ReadIndex-style `group_read_barrier_probe`: current-term barrier → sampled committed floor/configuration → новые heartbeat RPC этого вызова → old/new voter majorities → повторная проверка term/config/floor. Cached match indexes не заменяют эти replies. Public SQL wrapper требует superuser и standalone autocommit. Это реализованный group-level механизм; автоматический линейризуемый контракт любого SELECT и его TSO snapshot/locks из него не следует. [Probe][read-probe], [public API][read-api].

DTX command path использует свежий quorum, затем сериализует запрос и повторно проверяет evidence. `dtx_settle_captured_prefix` дополнительно согласует весь уже captured prefix прежде, чем отсутствие решения можно трактовать как ABORT или выбрать COMMIT: once-per-term no-op недостаточен для более позднего pending decision. Такой internal request/outcome protocol не равен общей дедупликации произвольного SQL. [Decision settlement][decision-settle], [command caller][command-quorum].

## Область mixed writes

PREPARE path предупреждает о смешении managed и unmanaged shard relations, но не делает их атомарными по одному verdict. Обычные таблицы вне touched set эта диагностика вообще не охватывает. Поэтому гарантии managed branches не распространяются на произвольную смесь SQL effects, native metadata и шардовых данных. [Executable warning and scope][mixed-scope].

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[apply-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L21340-L21365
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[baseline-end]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L980-L1125
[buffer-patch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0002-flushbuffer-lsn-exempt-hook.patch#L1-L65
[capture]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L173-L241
[checkpoint]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_checkpoint.c#L220-L278
[control-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26332-L26450
[current-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16035
[flush]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2533-L2607
[follower]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20580
[hardstate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4162-L4237
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[membership]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L291-L310
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[mvcc]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L524-L595
[old-comment]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_apply.c#L328-L458
[pre-record]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0004-pre-record-commit-hook.patch#L24-L84
[prepared]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L427-L460
[proof]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3920
[rdl]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798
[replay]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L3310-L3441
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[prepare-wrapper]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L167-L188

[prepare-prefix]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L335-L382

[prepare-drain]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2119-L2143

[mixed-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L354-L372

[capture-epoch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L7280-L7345

[data-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26332-L26414

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[read-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26529-L26554

[decision-settle]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32256-L32298

[command-quorum]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L38505-L38543

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

[projection-dispatch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12785-L12840

[projection-data]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3002-L3072

[projection-setter]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/raft_boundary.c#L3145-L3182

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
