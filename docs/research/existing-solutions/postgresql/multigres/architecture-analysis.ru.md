# multigres/multigres: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `9d4119805b83ca98ad7128441293a1366c312ce9`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Собственный протокол, не vanilla Raft

Multiorch набирает участников и выбирает rules; multipooler хранит durable promises вне PGDATA и proposals/decisions внутри PG. Rule number состоит из coordinator term и leader subterm, не Raft index WAL record. SQL/WAL остаётся native PG. Figure 2 нельзя механически применять к этому протоколу. [1](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/rule_transition.go#L21-L98)

`UpdateRule` сериализуется action lock и drain прежних rule writes до смены GUC. `BuildPolicyTransition` поддерживает одинаковые policy families, nested cohort при fixed N либо изменение N в том же cohort. Both использует меньший cohort или больший N, поэтому ACK удовлетворяет обоим rules. Одновременная смена cohort+N и nonnested replacement отвергаются. Это ограниченный membership API. `skipOutgoingQuorum` — отдельный режим с safety обязанностью caller. [2](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/durability.go#L208-L255)[3](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)

Сначала устанавливается Both; promotion делает это ещё в recovery и затем вызывает promotion hook. Proposal transaction пишет undecided current_rule/history. Её synchronous commit даёт quorum evidence; отдельная CAS transaction решает именно этот proposal и меняет history. Потом ставится Incoming. Timeout может оставить locally committed undecided proposal; `maybeFinalizeStuckProposal` сохраняет точные leader/cohort/policy и требует свежего sync confirmation. `confirmProposalQuorum` делает no-op write под нужной policy, не доверяя одному observation. Both сознательно сохраняется до decision, иногда продлевая ожидание outgoing members. [3](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)[4](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L1437-L1525)

`SetPolicy` требует lock/drain, меняет synchronous_commit/names, reload и кэширует только успех; кэш предполагает единственного GUC writer. Clear проверяет recovery и запрещает очистку на primary: demotion helper не должен освобождать primary commits. Session overrides/direct clients отдельны от gateway serving. PRIMARY/SERVING публикуется только после rule update, хотя private promotion уже мог состояться. [5](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/sync_standby_manager.go#L230-L320)[6](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/rpc_consensus.go#L628-L678)

## Устойчивые состояния и crash windows

| Состояние | Durability / recovery |
|---|---|
| Revocation и recruit LSN floor | один promise file: temp→file Sync→rename→directory Sync; memory после save |
| Proposal/decision и history | PG transactions/WAL; два отдельных commits; обнаружение unfinished proposal |
| Effective GUC и auto.conf | отдельные writes/reload; reconciliation по rule; sole-writer cache assumption |
| PGDATA/history | rewind/basebackup/replay; promise file вне data repair |

Directory-sync error возвращается несмотря на возможную видимость нового файла. Между proposal ACK и decision требуется сохранить/найти proposal, не заменить посторонним rule. После decision и до Incoming остаётся более строгая Both policy. Это reconciliation, не общий барьер MVCC/replay произвольного SQL до certified prefix. Lost COMMIT reply означает unknown outcome; общей durable SQL dedup не установлено. [3](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)[7](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/tools/fileutil/atomic.go#L24-L105)

Normal/error/retry paths прослежены. Полные recruitment/data-holder proof, direct-client fence при pause и bootstrap частичны. Результат isolated policy tests записан во внешнем checkpoint; distributed PG failover/power-loss tests не запускались.

## Границы PG и протокола

Проверенный rule-store использует native PG SQL/WAL transactions и перенастраивает sync; multipooler flow содержит promotion/optional pg_rewind. Все buffer/checkpoint/recovery/bootstrap реализации этим trace не аудируются. Собственный rule protocol не подразумевает отдельный per-record Raft hook. Обычный sync COMMIT primary ждёт до ProcArray removal; page changes/local commit status, visibility, follower replay и reply различаются. Cancellation/settings/restart требуют отдельного разбора. См. [native boundary](../pg-integration-boundaries.ru.md). Metadata barrier не обновляет старый transaction snapshot.

| Обязанность собственного протокола → механизм | Статус |
|---|---|
| Durable authority promises | Revocation/recruit LSN floor atomic вне PGDATA до memory publication; не Raft vote/log adapter |
| Поддерживаемые rule transitions | Both удовлетворяет outgoing/incoming до proposal; Incoming после decision; остальные изменения отвергаются |
| Proposal/decision recovery | Отдельные PG transactions/CAS; undecided proposal сохраняет contents и требует sync confirmation |
| Promotion/serving | Policy до promotion; PRIMARY/SERVING после rule update; direct-client fence отдельно |
| Bootstrap/promises | PG rewind/basebackup отдельно от сохранности promises; Raft InstallSnapshot не подразумевается |
| Reads/retries (аналогия §8) | Rule authority не общий SQL fresh-snapshot barrier/durable dedup |

## Ответы Q1–Q20

| Q | Граница этой архитектуры |
|---|---|
| Q1 | Native WAL headers сохранены; metadata отдельно |
| Q2 | Control progress не complete-record end LSN |
| Q3 | Rule number coordinator term/leader subterm отдельно от PG timeline |
| Q4 | Durable control state плюс PG WAL/data, trace выше |
| Q5 | Граница control command/rule, не WAL record |
| Q6 | Native term-start publication certificate не установлен |
| Q7 | RM_RAFT_ID в проверенном path отсутствует |
| Q8 | Native term-to-WAL map не установлен |
| Q9 | Promise file и PG rule/history transactions; consensus snapshot recovery path не установлен |
| Q10 | Physical prefix — history/eligibility, не equal control index |
| Q11 | Offline rewind/rebuild/external rejoin; truncation control недостаточна |
| Q12 | Измеренного divergence/admission bound нет |
| Q13 | Benchmark rewind/rebuild не выполнялся |
| Q14 | Native PG может сохранять speculative pages; prevention не установлено |
| Q15 | Physical clone/rewind должен сохранять external promises; не Raft snapshot install |
| Q16 | Sync wait даёт normal primary ordering, не универсальный certificate |
| Q17 | Rule authority и sync-confirmed writes сами не обновляют existing SQL snapshots |
| Q18 | Нового publication-gap механизма не установлено |
| Q19 | Native standby conflicts; own-lock ReadIndex решение не установлено |
| Q20 | Proposal/decision writes удостоверяют WAL prefix под policy собственного протокола; это не native Raft term-start record |

Статусы оценивают доказательства, не сертифицируют продукт. Пометка «частично» в основном разделе сохраняется; отсутствие вне назначения проекта не дефект.

## Закреплённые источники

1. [`go/common/consensus/rule_transition.go:21–98`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/rule_transition.go#L21-L98)
2. [`go/common/consensus/durability.go:208–255`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/durability.go#L208-L255)
3. [`go/services/multipooler/internal/manager/consensus/rule_store.go:900–1080`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)
4. [`go/services/multipooler/internal/manager/consensus/rule_store.go:1437–1525`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L1437-L1525)
5. [`go/services/multipooler/internal/manager/consensus/sync_standby_manager.go:230–320`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/sync_standby_manager.go#L230-L320)
6. [`go/services/multipooler/internal/manager/rpc_consensus.go:628–678`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/rpc_consensus.go#L628-L678)
7. [`go/tools/fileutil/atomic.go:24–105`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/tools/fileutil/atomic.go#L24-L105)
