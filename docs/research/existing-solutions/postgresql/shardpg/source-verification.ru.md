# ShardPG / pg_partdist: статическая перепроверка

[English](source-verification.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

Шесть Analysis Questions и PGiraffe Q1–Q20 — разные списки. Q1–Q20 сохранены в architecture-analysis; они не являются обязательствами чужого продукта.

**Статусы:** К — установлено по коду; У — условно при предпосылках; Н — отсутствует в проверенном пути; О — недостаточно оснований. Статус относится к утверждению, не ко всему проекту.

| Вопрос / цепочка | Установленный ответ | Статус | Условия | Доказательства | Недостающее звено / граница |
| --- | --- | --- | --- | --- | --- |
| S01. RDL / ParWAL | Descriptor и hex-копия physical payload; identity-bound ingress; durable event до progress. | К/У | Стабильная identity; корректный ParWAL envelope | [Code][identity], [envelope][entry-encode], [append][entry-store] | Гонки replay/ingress между хранилищами при restart |
| S02. ACK / hardstate | Follower ACK следует matched-prefix journal/hardstate, не SQL apply. | К/У | Совпавший RPC prefix; успешные sync | [Code][follower] | Композиция с конкурентными владельцами journal |
| S03. Current term / quorum | Candidate должен быть current term; joint quorum считает оба набора. | К/У | Effective old/new membership; текущий term | [Code][current-term] | Сквозной data-group reconfiguration/admission |
| S04. SQL apply rollback | Callback защищает applied cursor; SQL ProcArray exit предшествует callback, idempotent recovery отдельно. | К/У | Standalone apply; ownership guard; native commit flush | [Code][apply], [native order][pg-callback-order] | Idempotent recovery после SQL effect до сохранения cursor |
| S05. Primary physical state | Replication error помечает divergence; отсутствие всех persistent rejected effects не доказано. | К/О | Ошибка replication затронутого managed relation | [Code][replicate] | Полное исправление всех persistent rejected effects |
| S06. 2PC / verdict | Verdict каждого шарда предшествует terminal status; незавершённая доставка остаётся pending. | К/У | Канонический verdict; доступность participant group | [Code][verdict] | Все прерванные GXACT/pending-outcome переходы |
| S07. Baseline / restart | Есть OPEN/END_SEEN/checkpoint/COMPLETE и receipt; полный all-fork crash proof отсутствует. | К/У | Maintenance lock; полный fileset; та же identity/incarnation | [Code][admission] | Все поддержанные forks/lifecycle paths при interrupted install |
| S08. Membership scope | Control-group admin support уже возможностей membership engine; ACTIVE не vote. | К/О | Административный API control group | [Code][membership-scope] | Оркестрация data groups; admission отдельно от vote |
| S09. Reads / isolation | Собственная TSO visibility; SERIALIZABLE запрещён; полная per-read authority композиция не доказана. | К/О | Активный TSO; поддержанный shard tuple format | [Code][access] | Композиция per-read authority, потери роли и snapshot |
| S10. Routing / session | Remote branch hook отклоняет write; механизма переноса сессии в этом пути нет. | К/Н | Локальная routing-hook ветвь; Citus routing отдельно | [Code][router] | Полная композиция Citus route/error/retry |
| S11. Layout / upgrades | Baseline+patches не доказывают все tablespaces, geometry, DDL и mixed versions. | О | Точные PG16/Citus baseline и перечисленные patches | [Code][patches] | Полный dispatch DDL/SLRU/relation lifecycle с patches и совместимость persisted formats |
| S12. Callback ordering / PREPARE | Registered batch подтверждает полный DATA/PREPARE prefix; callbacks инициируют этапы, не следуют за quorum. | К/У | First-shard registered branch; legacy отдельно | [Wrapper][prepare-wrapper] | Не все PREPARE имеют одинаковое число replication rounds |
| S13. Epoch / fresh authority | Capture требует committed local epoch; fresh group read quorum реализован. | К/У | Валидные identity/config/term; explicit barrier caller | [Epoch][capture-epoch], [read quorum][read-probe] | Полная arbitrary SQL snapshot/lock composition |
| S14. Decision absence | Сначала settle captured prefix, затем интерпретация отсутствующего outcome. | К/У | Сериализованный DTX path | [Settlement][decision-settle] | Все internal-driver recovery/concurrency переходы |
| S15. Mixed writes | Managed/unmanaged shard mix предупреждается; обычные таблицы вне touched-set диагностики. | К/О | Рассмотренный PREPARE path | [Scope][mixed-scope] | Общая атомарность произвольных native/shard SQL effects не установлена |
| S16. Unsupported native APIs | Bulk reset выключен; gated native maintenance/reference/logical paths имеют явные отказы. | К/Н | Указанные API и active gating; custom APIs отдельно | [Reset][reset-disabled], [maintenance][maintenance-guard], [reference][reference-guard], [logical][logical-guard] | Не обобщать на все специализированные maintenance/DDL paths |
| S17. Apply meaning | Data apply обновляет SQL progress/DTX projection, не выполняет heap redo. | К | Dedicated autocommit apply path | [Dispatcher][projection-dispatch], [data][projection-data], [setter][projection-setter] | Physical replay/checkpoint/admission cursor проверяется отдельно |
| S18. Divergence persistence | Marker требует fsync, temp/rename/dirsync; SQL ABORT его не отменяет. | К/У | Marker writer успешно завершился; storage contract | [Caller][divergence-marker], [sync][divergence-sync] | Окно после physical change до установки marker; полнота repair отдельно |
| S19. Query service gate | Plan guard проверяет local role/readiness/service term; это не fresh quorum на каждый SELECT. | К/У | Managed shard; warm readiness-qualified path; без overrides | [Caller][query-access-caller], [gate][local-service-gate], [role][local-role-state], [service][service-check] | Все paths/Citus plans, concurrent role loss и SQL snapshot/lock composition |
| S20. Baseline / utility scope | Baseline блокирует relation; native utility guard имеет отдельную replica ветвь. | К/У | Указанный baseline/utility entry path; role predicates | [Lock][baseline-lock-scope], [role branch][replica-utility] | Полный online-transfer и relation-lifecycle proof не следует из maintenance API |

## Предпосылки и цепочки доказательства

Проверяются именно закреплённые версии и указанные режимы. Требуются корректная identity/configuration, исключённые режимы без sync для strict claim и storage, соблюдающий write/sync/rename contract. Условия ACK, публикации, ошибки и restart привязаны к отдельным путям, не к имени метода. Полные цепочки и настройки: [commit-barrier-analysis](commit-barrier-analysis.ru.md). Компоненты: [project-overview](project-overview.ru.md); процессы/потоки: [architecture-overview](architecture-overview.ru.md).

## Что усиливает текущий разбор

Уточнён текущий путь control apply: исторический комментарий о cursor, опередившем SQL rollback, не заменяет проверку `ctrl_apply_finish`. Текущий callback flush-ит native commit WAL до публикации cursor; ACK follower отдельно не ждёт SQL apply. См. [подробную цепочку](commit-barrier-analysis.ru.md) и [реестр](source-verification.ru.md). [Callback][apply], [ACK][follower].

## Границы и сохранённые результаты

Открытые пункты в таблице не закрыты наличием схемы или количеством строк Q1–Q20. Нужны указанные конкретные cross-store, concurrency, identity, publication или lifecycle доказательства. Численные latency/throughput/RTO не выводятся из исходников. Старые tests/logs не изменялись и не перезапускались; Figure 8 не отмечена выполненной. Отсутствие runtime observation не превращает работающий механизм в отсутствующий.

## Закреплённые зависимости

PG baseline — `postgres/postgres@e9067809ee722ed18152baed2191eaf92d770b29` (16.14); Citus gitlink — `ad266a2c0a3c9bdab1426ed33d1bc2d9a7d74f45`. Обе полные source-копии получены отдельно в research-cache; оригинальные пустые gitlinks не заполнялись. PG baseline читается вместе с поставляемыми patches, не выдаётся за собранный fork. SHA архивов и origin URLs сохранены рядом с отдельными копиями. [Declared baseline][dependency-base].

## Источники и протокол

Pinned source: [xinrongpeng14-web/shardpg](https://github.com/xinrongpeng14-web/shardpg/tree/4f4e5453497d6eed1a7fa5944cda488f1e6429fa). Raft.pdf используется для сравнения обязанностей (§5–§8), не для переименования другого протокола в Raft. Source inventory закреплён в общем [manifest](../source-manifest.json).
Baseline PG16.14 и Citus получены отдельно по gitlink commits; оригинальные пустые gitlinks не менялись. Патчи прочитаны как часть продукта; native baseline не выдаётся за уже собранный patched fork.


## Независимый аудит: что изменилось

Исправлена последовательность callbacks на схемах; выделен batched PREPARE. Подтверждены data-group epoch, свежий group read quorum и settlement captured DTX prefix. Ослаблено прочтение post-COMMIT callback как первой публикации SQL; уточнён mixed-write scope. Досье пригодно для выбора и сравнения механизмов. Полная SQL/RDL/ParWAL recovery composition остаётся отдельной обязанностью.

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[current-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16035
[follower]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20580
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868
[router]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/router/write_router.c#L119-L179
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[dependency-base]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88

[prepare-wrapper]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L167-L188

[capture-epoch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L7280-L7345

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[decision-settle]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32256-L32298

[mixed-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L354-L372

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

[maintenance-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2679-L2755

[reference-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L259-L274

[logical-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L551-L573

[reset-disabled]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32001-L32013

[projection-dispatch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12785-L12840

[projection-data]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3002-L3072

[projection-setter]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/raft_boundary.c#L3145-L3182

Повторная проверка проследила file protocol divergence marker и автоматический query service gate; baseline lock и role-specific utility scope вынесены также в UX/admin. [Подробности](commit-barrier-analysis.ru.md).

[divergence-marker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4925-L4975

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930

[query-access-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L473-L498

[local-service-gate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L795-L870

[local-role-state]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31203-L31260

[service-check]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31367-L31383

[service-publish]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L17713-L17735

[role-hook-wiring]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1103-L1118

[replica-utility]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2582-L2668
