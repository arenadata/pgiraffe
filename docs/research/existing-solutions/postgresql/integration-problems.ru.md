# Корневые проблемы интеграции консенсуса с PostgreSQL

[English](integration-problems.md) | Русский

**Содержательная перепроверка 2026-12-18:** [оценка глубины и исправления](architecture-recheck.ru.md), [по всем 58 досье](architecture-recheck-matrix.ru.md). Корпус полезен для сравнения конкретных путей; полный lifecycle и весь доступный source равномерно не закрыты.

2026-12-18. Сводка [закреплённого реестра исходников](source-manifest.json), 39 пар углублённых досье и 19 проверок исключений/доступности. Это архитектурное сравнение, не сертификат safety и не исчерпывающий каталог интернета. Ссылки на проекты ведут к реальным цепочкам вызовов, immutable source ranges, ограничениям конфигурации и открытым вопросам. [Checkpoint](research-progress.ru.md), [независимые перепроверки](independent-review.ru.md), [закрытые реализации](closed-implementation-boundaries.ru.md).

Основа — предоставленная [расширенная статья Raft](../../../../raft.pdf), Figure 2/3 и §§5–8, не RFC. Её свойства относятся к согласуемому объекту. Neon и PolarDB X-Paxos — Paxos-подобные аналоги; у Multigres собственный протокол полномочий. Само отличие от Figure 2 не опровергает эти протоколы.

## 1. Сначала выбрать авторитетную историю, затем формат журнала

**Граница.** Raft упорядочивает entries; PostgreSQL генерирует физический WAL при исполнении транзакций. Entry может содержать bytes, LSN descriptor, transaction verdict или control command. Равные числовые позиции не означают равную физическую историю. Election term, timeline, идентичность узла и incarnation кластера — разные координаты.

**Контракт.** Положительный match удостоверяет тот же полный префикс той же группы/incarnation. Сертификат на bytes требует устойчивого наличия этих bytes. Snapshot/compaction должны сохранять идентичность границы, достаточную для восстановления этого утверждения.

**Реальные механизмы.** [dirac](dirac-pg-raft/architecture-analysis.ru.md) упорядочивает диапазоны WAL bytes в ledger и материализует committed WAL. [ShardPG](shardpg/architecture-analysis.ru.md) связывает per-group RDL descriptors с PartWAL ingress evidence, идентичностями и baseline receipts. [PolarDB](polardb-x-paxos/architecture-analysis.ru.md) проверяет term/LSN/timeline и flushed physical WAL относительно consensus-position log. [Neon](neon-safekeepers/architecture-analysis.ru.md) хранит raw WAL и term history на acceptors, не исполняющих SQL. Это разные контракты хранения, а не варианты одного record/entry.

**Цена и сравнение.** Payload ledger добавляет хранение/materialization I/O; descriptors не дублируют payload, но создают зависимость устойчивости двух хранилищ; native WAL требует восстановления term/history boundaries после recycling и смены timeline. Q1–Q10 PGiraffe остаются проектными гипотезами. Сравнить одинаковую нагрузку с complete-record, byte-range и descriptor entries; падать на границе record/segment, после payload flush до metadata и при promotion без history. Проверять восстановленную идентичность, не только равные LSN.

## 2. Устойчивость library ACK определяется адаптером

**Граница.** Сетевой код, изменение памяти, storage callback и stable storage — разные эффекты. Figure 2 требует сохранения соответствующих term/vote/log до ответа. Write/close сами по себе не обеспечивают stable storage при обычном filesystem contract.

**Механизмы и разрывы.** У dirac есть устойчивый term file, но ledger sync зависит от настроек и по умолчанию выключен. Neon flush-ит WAL, сохраняет voting state и выполняет startup syncfs до обслуживания. ShardPG явно синхронизирует RDL events/hard state. В [pgbattery](pgbattery/architecture-analysis.ru.md) и [pg-agent](pg-agent-rs/architecture-analysis.ru.md) прослежены OpenRaft→redb transaction/callback. Напротив, [PolarDB metadata](polardb-x-paxos/architecture-analysis.ru.md) записывает/закрывает term/vote file без fsync; обнаруженная ошибка write вызывает abort — это не утверждение об игнорировании ошибки записи. [Geryon](geryon/architecture-analysis.ru.md) теряет term/vote после reopen; harness реального package воспроизводит повторную выдачу голоса в том же term. [Shahrah](shahrah/architecture-analysis.ru.md) сохраняет файлы без durable-sync contract и сбрасывает состояние при ошибке чтения.

Вывод о зависимости [Patroni](patroni-raft/architecture-analysis.ru.md) относится именно к разрешённой нижней версии PySyncObj **0.3.8**, не ко всем установленным/актуальным зависимостям Patroni. Локальный restart harness воспроизводит там повторный голос; версию конкретной поставки нужно устанавливать отдельно.

**Сравнение для PGiraffe.** Проверить failed write/sync, crash после rename до directory sync, corrupt startup и замену PGDATA при rejoin. Сохранять локальную voting identity вне разрушительного восстановления данных либо переносить её явно. Не подтверждать неопределённую persistence. Process restart не доказывает power-loss durability; стоимость sync нужно измерять, а не незаметно отключать.

## 3. Match, commit, apply и успешный эффект — разные обещания

**Граница.** Полный локальный хвост follower может содержать entries, отсутствующие в запросе лидера. Очередь доставки не равна применённой state machine. Figure 2 и §5.4.2 требуют matched-prefix ACK, current-term direct commitment и последовательного apply всего committed prefix, включая унаследованные entries.

**Доказательства.** dirac создаёт current-term empty ledger entry; ShardPG проверяет term конкретной candidate entry. У Neon собственный election/term-start protocol. У [PgFacade](pgfacade/architecture-analysis.ru.md) по коду установлены разрывы conflict replacement и skipped-prefix apply; выполнена независимая перепроверка. У Geryon воспроизведены persistent suffix replacement/reopen и unchecked-tail. Вывод о [Quan](quan-postgres-db/architecture-analysis.ru.md) сужен: короткий лидер может получить завышенный match и затем panic при suffix slicing; прежний oversized-heartbeat commit пример не объявляется достижимым от native sender. Искусственный receiver harness [dreamoutbox](dreamoutbox-pg-raft/architecture-analysis.ru.md) также не доказывает native-sender SQL-loss schedule.

**Сравнение для PGiraffe.** Удостоверять matched endpoint запроса. Применять все entries до committed N по порядку, даже если только current-term entry прямо устанавливает N. Проверить inherited old-term suffix, empty heartbeat при лишнем follower tail, apply failure/queue saturation, crash между effect/progress и потерянный storage callback. [Эксперимент etcd Ready](pgelephant-pgraft/architecture-analysis.ru.md) показал: без Advance доставка останавливается, повтор того же Ready автоматически не происходит. Комментарий об error retry не заменяет lifecycle библиотеки.

## 4. Связать независимые устойчивые состояния без выдуманной атомарности

**Граница.** Log, FSM, SQL WAL, applied cursor, result cache и внешний control effect могут фиксироваться независимо. Два журнала сами по себе не опасны; опасно необработанное crash window между ними.

**Контракт.** После restart либо восстановить terminal effect вместе с progress/result, либо безопасно повторить его по durable intent. Неопределённый commit требует reconciliation, а не трактовки как точно отсутствующего. Cursor не может удостоверять неуспешный effect.

**Подходы.** Optional SQL storage [pg_broker](pg-broker/architecture-analysis.ru.md) связывает broker effect/progress одной native SQL transaction и применяет owner/cancellation fence; runtime/snapshot wiring неполно. [Multigres](multigres/architecture-analysis.ru.md) сохраняет proposal/decision отдельными PG transactions, удерживает точное unfinished proposal и заново подтверждает его под нужной synchronous policy. [DB Branch](db-branch/architecture-analysis.ru.md) перепроверяет реальные data receipts до публикации replica metadata. У [seraphico pg-ha](seraphico-pg-ha/architecture-analysis.ru.md) state/progress files устанавливаются отдельно; межфайловое restart reconciliation остаётся границей. [VALKV](valkv-pgcluster/architecture-analysis.ru.md) сочетает durable log/vote с memory FSM/snapshot: восстановление compacted state после полного restart показанными методами не обеспечено.

**Сравнение для PGiraffe.** Для каждого durable effect составить crash matrix и назначить authoritative recovery source. Сравнить одну transactional effect/progress store с явной цепочкой durable intent→effect→receipt reconciliation. Падать на каждой стрелке, включая uncertain result, а не только clean replay. Control-plane snapshot сам по себе не исправляет отдельную SQL-базу.

## 5. Разделить speculative pages, local COMMIT, публикацию и reply

**Граница.** В native-WAL/HA путях SQL может менять buffers до соответствующего quorum agreement; command-before-execution архитектуры могут иметь обратный порядок. WAL rule ограничивает persistence data pages, не любые изменения памяти. Native synchronous COMMIT штатно ждёт до ProcArray removal: свежая snapshot на primary не видит автоматически каждую locally committed transaction во время SyncRep wait.

[Эксперимент PostgreSQL 17.6](experiments/native-syncrep-boundaries.ru.md) различил три случая: пока A ждёт невыполнимую ANY2 policy, новая сессия A строки не видит, а replayed standby B уже видит; cancellation ожидания открывает local commit; kill A во время следующего wait и restart его PGDATA открывает local transaction без B. Это process-crash/native-PG experiment, не Raft failover и не power loss.

**Контракт.** Отдельно выбрать сохранность acknowledged history, единственность writable authority и linearizable visibility только выбранного префикса. Native SyncRep может поддерживать первое внутри доказанного HA-протокола; он не реализует третье универсально через cancel/recovery/standby replay.

**Механизмы и цена.** Committed-WAL feed позволяет ограничить follower replay (dirac); core flush/publication hook — задержать normal local path (PolarDB); speculative execution требует отдельного publication/repair contract. Rewind/rebuild исправляет отвергнутую физическую историю, но стоит времени/I/O и не отменяет уже возвращённые наблюдения. Q14/Q16–Q19 должны охватить dependent writes, DDL, sequences, locks и существующие transaction snapshots; ReadIndex не стирает эти эффекты.

**Сравнение для PGiraffe.** Повторить native probe с consensus loss, speculative checkpoint, cancellation/settings override, prepared commit и restart с выбранной committed boundary. Сравнить replay gate со speculative replay+publication filtering. Проверять и возвращённые reads, и dependent writes, а не только pages/числовой cursor.

## 6. Связать election eligibility с держателями acknowledged WAL

**Граница.** Control voters могут быть witnesses либо PG-узлами без свежих данных. Control majority и data ACK set не обязаны пересекаться. «Максимальный reachable LSN» значим только внутри совместимой истории и eligibility rule, сохраняющей нужные acknowledgments.

**Реальные механизмы.** [Patroni](patroni-raft/architecture-analysis.ru.md) имеет quorum-transition resolver и catch-up условия до ослабления old ACK requirements. В synchronous mode при fixed membership pgbattery соединяет полный voter-derived sync list, election intersection и WAL vote checks; deliberate async fallback имеет RPO>0, а already-writable fast path требует отдельного ongoing-authority обоснования. seraphico pg-ha явно проходит pending sync-set configuration, reload/readback и catch-up. pg-agent замораживает walreceiver и сравнивает стабильные reachable positions: это решает движение позиций, но не доказывает ANY1 data/control intersection при произвольной большой топологии. ClusterGuard использует **последний измеренный** primary LSN; это не автоматически LSN последнего подтверждённого commit.

**Сравнение для PGiraffe.** Формализовать valid write sets W и election/admission sets E, включая witnesses; доказать, что E не разрешает кандидата без истории, требуемой W. Проверить минимальную disjoint-set топологию, недоступных freshest holders и несовместимые timelines. Нет сертификата — ждать. Недоступность здесь осознанная цена гарантии; не требовать большинства всех data nodes, если доказан другой достаточный протокол.

## 7. Удостоверить inherited suffix без зависимости по кругу с promotion

**Граница.** Новому control leader может понадобиться PG promotion для записи WAL; сам promotion способен replay/publish ещё не удостоверенный suffix. §5.4.2 запрещает фиксировать old entries только подсчётом копий. Локальный term-start record этого не устраняет.

**Механизмы.** Независимо записываемый ledger dirac допускает current-term empty entry до PG promotion; Neon отделяет acceptor election/certification от SQL execution. У ShardPG собственные group markers/verdicts. Native-WAL-only вариант должен объяснить append/quorum certification новой эпохи при fenced PG либо доказать иной safe recovery boundary. [dreamoutbox](dreamoutbox-pg-raft/architecture-analysis.ru.md) сначала фиксирует control PRIMARY command: это сертификат control decision, не всего native-WAL suffix.

**Сравнение для PGiraffe.** Для Q6/Q20: old leader оставил uncommitted suffix; successor унаследовал его; пытается первую new-term entry; quorum исчезает; successor падает/restart. На каждом шаге записать log authority и SQL visibility. Сравнить independent certification metadata с fenced promotion/core recovery changes; оценивать extra store вместе с устранённой circular dependency.

## 8. Менять control membership, ACK policy и data eligibility согласованно

**Граница.** Новый voter, synchronous standby и promotion candidate меняют разные множества. Joint consensus §6 — один безопасный протокол; serialized membership библиотеки имеет собственный контракт. Простая замена peer list не доказывает ни то, ни другое.

**Механизмы.** ShardPG разделяет joint control-group configuration и data-group activation. ClusterGuard использует реальные HashiCorp AddVoter/RemoveServer, проверяет final topology и откатывает прежние успешные additions при последующей ошибке; это последовательность, не атомарная multi-node change. Multigres использует durable promises и outgoing/Both/incoming policies, отвергая неподдержанные одновременные cohort+N changes; восстанавливает точное pending proposal. Resolver Patroni связывает data ACK с electoral constraints; исторический [Metatroni](metatroni/architecture-analysis.ru.md) не получает автоматически все новые guards upstream.

**Сравнение для PGiraffe.** Явные transition state, survivor eligibility и restart reconciliation. Проверить удаление недоступного member/current leader, ACK-set replacement, quorum reduction, async degradation и crash между GUC reload и committed policy. Catch-up до eligibility, hold-down в неопределённой фазе. Дополнительные ожидания и ограничения формы change — содержательная цена safety/availability.

## 9. Snapshot требует данных, границы и install protocol

**Граница.** Control snapshot обоснованно может не содержать user data: его FSM — metadata. Тогда он не заменяет PG backup. Compaction data log без восстанавливаемого data state лишает возможности воспроизвести выбранный префикс.

**Механизмы.** Bootstrap Neon acceptor подготавливает проверенные WAL/control state, синхронизирует files/directories и публикует complete generation; compute/pageserver lifecycle отдельный. dirac проверяет/материализует ledger snapshot, но physical PGDATA restore имеет отдельную persistence boundary. В ShardPG прослежены FULL/FPI/CLOG/MVCC/END producer, durable OPEN/END_SEEN/COMPLETE replay, checkpoint, staged import и baseline receipt до hard-state/ACTIVE admission. Это source paths, не полные fault-tested installations. KV handoff/snapshot pgElephant и memory-only FSM VALKV показывают, почему имени snapshot method недостаточно.

**Сравнение для PGiraffe.** Связать data identity, lastIncludedIndex/term/configuration, PG checkpoint/basebackup/WAL range и incarnation. Stage→validate→sync→publish; удерживать donor WAL до подтверждённого usable baseline. Проверить crash в середине copy/chunks, до checkpoint, после receipt до admission. Независимо сохранять local vote. Измерять donor I/O/retention и restore time отдельно от election latency (Q9/Q11–Q15).

## 10. Принудительно обеспечивать authority на PostgreSQL, включая ошибки и старые сессии

**Граница.** Lease/control decision — metadata; writable PG process и клиенты — внешние участники. Default read-only GUC не отзывает надёжно все существующие transactions/privileged/direct access. Paused host способен пережить controller timeout, если enforcement assumptions это не покрывают.

**Механизмы.** [ClusterGuard](clusterguard-ha/architecture-analysis.ru.md) действительно выполняет automatic fence→verify→authorize→promote. Agent-quorum inference может заменять недоступный old agent доказательством истёкшей authorization, поэтому своевременное agent enforcement остаётся предположением. pgbattery имеет gateway, попытку backend eviction и hold-down paths; неуспешная termination не доказывает отзыв существующих сессий. Producer/agent watchdog VALKV зависит от timeout/delay и stop-error handling; promotion PG предшествует committed SetPrimary. [PgVisor](pgvisor/architecture-analysis.ru.md) реально использует HTTP elections, не self-fence-ится при потере quorum в leader branch и может выставить fenced при failed stop. Mock Gorgona воспроизводит fenced flag при ошибке subprocess. Всё относится к точным pins/configurations.

**Сравнение для PGiraffe.** Stop/fence — проверяемый effect с deadline и неуспешным outcome, не присваивание bool. Покрыть existing sessions/direct clients/superuser overrides, process/whole-host pause, failed stop, controller restart и old-primary return. Сравнить external fencing, enforced SQL admission и local watchdog с явными clock/scheduler assumptions. Отложенная остановка не доказывает уже состоявшуюся.

## 11. Rejoin исправляет physical state; truncation — только log

**Граница.** Acceptor, не replay-ивший отвергнутый WAL, может удалить его хвост. PG node мог сохранить pages, commit status и checkpoint state из этого suffix. Удаление bytes не отменяет эффекты. Committed SQL transaction не отменяется обычным ROLLBACK.

**Механизмы.** Offline pg_rewind/rebuild — native repair family в HA-проектах; важны prerequisites и ошибки. ClusterGuard прослеживает rewind failure→reclone и both-fail. dirac отделяет needs_backup от election/serving, но persistence copy должна соответствовать снятию флага. Resync PgVisor игнорирует failed stop перед очисткой PGDATA: это не проверенный safe install. Source WAL/history retention и independent voting state определяют возможность repair.

**Сравнение для PGiraffe.** Выбор fenced rewind/rebuild Q11 требует crash-safe completion/readiness, не только запуска утилиты. Проверить speculative checkpoint, missing archive/history, failed rewind/clone, restart при замене и повторный promotion. Измерять весь verified repair с copy/sync/replay (Q12/Q13), не только время утилиты. Admission control уменьшает divergence cost, но не заменяет safety argument.

## 12. Reads, сохранение соединения и неизвестный исход транзакции требуют разных контрактов

**Граница.** Authority check §8 защищает читаемую replicated FSM. Он не обновляет старую SQL snapshot, не скрывает speculative replay, не переносит TCP/session state и не разрешает потерянный COMMIT reply.

**Механизмы.** VerifyLeader→Barrier→term/role→VerifyLeader ClusterGuard защищает control reads. SQL нужны certified history position, apply/publication wait и подходящая snapshot. pgbattery переносит eligible idle sessions, но возвращает unknown in-flight outcome (08006), не повторяя их вслепую. PgVisor повторяет leader-routed write при потере upstream response до отправки клиенту response bytes: committed autocommit write может выполниться дважды. Это независимо проверенный source schedule, не выполненный PG duplicate-write test.

Дедупликация статьи требует stable client/request identity, retained result и atomic effect/progress, включая snapshot/retention. Общий SQL exactly-once не установлен по наличию routing, UPSERT, reconnect или control Raft. [ProtectDB](protectdb/architecture-analysis.ru.md) предусматривает apply ledger, но необходимые implementation files отсутствуют в pinned tree. У [Orochi](orochi-db/architecture-analysis.ru.md) разорваны worker/backend/RPC state и найдены fail-open transaction decision paths; имена API не доказывают end-to-end 2PC.

Указать, что является линеаризуемым объектом: statement или целая SQL transaction. Осознанная REPEATABLE READ snapshot сама по себе не нарушение, если транзакция пересекается во времени с последующими writes; свежесть каждого statement — дополнительный isolation contract.

**Сравнение для PGiraffe.** Отдельно определить acknowledged-history durability, session behavior и retry semantics. Терять связь до/после durable effect и до/после reply; разрешать исход через application transaction key/outcome service либо явно возвращать unknown. Для reads проверить superseded leader, lagging follower, old snapshot, dependent write и standby lock conflict. Указать external/nontransactional effects, которые нельзя атомарно дедуплицировать.

## Сравнивать архитектуры на одинаковых сценариях

| Архитектура | Естественная точка сертификата | Стык с native PG и дополнительные обязательства | Различающий отказ |
|---|---|---|---|
| WAL-payload ledger | Durable matching ledger prefix | WAL interception/materialization; page repair/publication отдельно | Speculative checkpoint, затем rejected suffix |
| WAL + consensus descriptors | Matching descriptor **и** durable named bytes | Core/native flush coupling, metadata recovery и retained identity | Descriptor выжил, bytes/metadata certificate — нет |
| SQL command до execution | Committed command | Determinism, routing всех effects, atomic SQL effect/progress, complete data snapshot | Crash после SQL effect до durable progress/result |
| Transaction decision log + prepared PG | Committed verdict над durable participants | 2PC recovery, participant identity, visibility gate | Lost decision reply и restart prepared participant |
| Control log + native synchronous WAL | Native ACK плюс доказанные eligibility/fencing | Sync-set transitions, data quorum intersection, admission/rejoin | Latest ACK holders недоступны, control quorum жив |
| PG-backed Raft adapter | Local SQL commit удовлетворяет storage callback | Ещё нужны network engine/FSM/install; это не репликация всей PG | Commit-unknown callback, duplicate apply, effect/progress split |

Это не рейтинг и не перечень доказанно безопасных продуктов. Сравнивать acknowledged writes/fresh reads, недоступных holders, current-term certification, membership, bootstrap и repair при одинаковых гарантиях. Нельзя выдавать разницу weaker async/stronger durable modes за разницу эффективности реализации.

## Достигнутые доказательства и следующие decision gates

Все 39 выбранных deep candidates получили разбор, но полнота actual wiring/storage/error/restart chains неравномерна; 20 строк Q сами по себе её не устанавливают. [Матрица](deep-coverage.ru.md) фиксирует границы по проектам; missing code, inactive paths и private engines отмечены явно. Реальные тесты отделены от distributed PG claims в [журнале проверок](deep-tests.ru.md). Full patched-PG fault runs, power-loss durability, все custom-protocol proofs и каждая host-pause/member transition остаются неполными. Конкретные следующие эксперименты сохранены, а не объявлены safe.

Для PGiraffe сначала зафиксировать обещанные write/read/client contracts, затем сравнить шесть вариантов на одинаковых отказах. Q1–Q10 описывают candidate representation, не установленный дизайн. Native SyncRep/MVCC — полезный механизм с определёнными escape paths; независимый consensus ledger — полезный механизм со своей materialization/repair cost. Следующий прототип должен исполняемо проверять целый recovery/publication contract, а не только happy-path RPC diagram.
