# dgudgh/ClusterGuard-HA: глубокий архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; pinned commit [`0151614b86c69ba4af2605a7ebb3fb25d121251c`](https://github.com/dgudgh/ClusterGuard-HA/tree/0151614b86c69ba4af2605a7ebb3fb25d121251c). Разбор исходников и явно указанные проверки; границы выводов заданы ниже.

## Полномочия и реальные контракты

HashiCorp Raft 1.7.3 согласует сериализованные control-state images, не строки/WAL PostgreSQL. Controller quorum, lease активного writer и PG data history — отдельные состояния. Runtime реально получает Bolt log/stable store и file snapshots. Действие PG — внешний эффект после authorization, не исполнение SQL внутри controller FSM. [persistent construction](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L937-L1041)

```text
control mutation -> Raft/Bolt -> replicatedFSM -> repository state
ownership read -> VerifyLeader + Barrier + term recheck + VerifyLeader
PG operation -> привязанные topology/identity evidence -> fence/verify
             -> authorize -> promote/readiness -> writes -> endpoint -> repair
```

| Состояние | Устойчивая граница | Восстановление/потребитель |
| --- | --- | --- |
| Raft log/term/vote/configuration | Stable/log store HashiCorp, реально передан NewRaft | Library восстанавливает membership; не используется один static peer list. |
| Control FSM image | Apply проверяет/меняет machine, затем сохраняет принятый image; Snapshot копирует его | Restore ограничивает bytes, валидирует и использует специальный restore API при наличии. |
| Ownership/workflow progress | Control repository и step-completion/lease interfaces | Retry проверяет завершённые шаги и внешнюю реальность. |
| SQL data/role | Отдельные PG WAL/PGDATA, native stop/promote/rewind | В controller snapshot данные PG не входят. |

Обычная ошибка `ApplyReplicatedState` не заменяет FSM snapshot image. Специальный committed-with-warning outcome сохраняется: предупреждение об уже durable commit не превращается в abort. Snapshot Persist проверяет copy/sink.Close; Restore устанавливает control state, не PGDATA. [FSM/snapshot](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L407-L485)

## Чтения и граница библиотеки

Mutation authority требует текущую роль leader и VerifyLeader. Authorization read дополнительно фиксирует term, ждёт Barrier, перепроверяет role/term, ещё раз quorum и term. Quorum contact сам не доказывает применение inherited control entries. Барьер защищает подписываемые ownership сведения; обычный SQL snapshot он не заменяет. [authority/read](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L1130-L1167)

Контракт точной HashiCorp dependency сохраняет term/vote и matching log до положительного protocol response. Проверены интеграция и выбранные контракты, не все interleavings библиотеки. Важно отдельное **startup log repair до NewRaft**: сохраняется backup, outlier/torn suffix удаляется только с проверенными retained/snapshot evidence; contiguous corrupt history без нужного основания отвергается. Это собственная recovery policy поверх Raft, не право удалить произвольный suffix. [tail repair](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L621-L719); [persistent construction](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L937-L1041)

## Planned и automatic PG transitions

Planned switchover: authorization, запрет source writes, фиксация final WAL, stop source и IsStopped, ожидание target replay, promote, открытие writes и endpoint. Ошибка stop проверяет фактическое состояние. До promotion возможен rollback с restart/reopen source; после возможного promotion ошибки становятся indeterminate, а не ложным rollback. [planned switchover](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L542-L620); [orchestration test schedules](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations_test.go#L1510-L1607)

Для automatic failover тоже установлен реальный fence-before-promote path — пробел прежнего досье закрыт. Повторно проверяются identity/upstream/timeline/replay target; вызывается `failoverSafety.Fence`, сохраняется шаг, Verify должен вернуть `old_primary_fenced=pass`; затем authorization/promote. Retry сверяет recorded steps и реальную роль. Завершённый promotion с неудачным endpoint reconciliation не повторяется вслепую. [automatic failover execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L704-L812); [target evidence](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations.go#L363-L440)

Fence provider имеет разные предположения. Возможен подписанный restricted-agent isolation response либо external fence/status. В agent-quorum mode фиксируется transition lease и ожидается истечение старых authorizations; Verify может вывести isolation из expiry и действующего majority lease даже при недоступности старого agent. Последний режим зависит от исполнения expiry агентами, clock/time bounds и fail-closed isolation: это не наблюдавшееся выключение питания и не безусловная асинхронная гарантия. [fence dispatch](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/coordination/failover_safety.go#L211-L283); [fence verification](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/coordination/failover_safety.go#L305-L329)

Проверки `replay_lsn >= last observed primary current_lsn` и привязанной истории конкретны. **Последнее наблюдение не равно автоматически последнему acknowledged commit.** Сохранность данных требует native sync settings, свежести evidence и пересечения с holders. Controller membership этого не даёт. Session override/cancellation и restart меняют native contract. Обычный primary MVCC ждёт до ProcArray removal при требуемом sync wait; в standby redo новый Raft gate не вставлен.

## Membership, bootstrap и crash windows

Controller membership читается из live library configuration. Expansion проверяет final odd size ≥3, последовательно делает AddVoter и откатывает уже добавленных при ошибке; retirement запрещает удаление текущего leader и делает RemoveServer по одному. Изменения — разные log entries, не атомарная multi-node transaction; ошибочный RPC может иметь неизвестный outcome. Протокол HashiCorp нужно оценивать по точной версии, не приписывать ему автоматически joint consensus статьи. [controller membership](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L1342-L1468)

Controller snapshot admission не означает готовность PGDATA. Rejoin различает rewind и full basebackup; отказ обоих оставляет indeterminate recovery. Fence/progress, promote/progress, endpoint и repair связаны recorded steps и проверками внешнего состояния; полный crash campaign между всеми интерфейсами не выполнен. [orchestration test schedules](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations_test.go#L1510-L1607); [automatic failover execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L704-L812)

## Проверки и применимость

Новые targeted author tests проверяют три startup-tail repair schedules, snapshot при отклонённом FSM state, expansion controller membership и PG source-loss/switchover/rollback/rewind fallback. Результаты: [recovery/membership](clusterguard-recovery-membership.log), [PG orchestration](clusterguard-pg-orchestration.log). Вторая группа использует SQL/node-controller doubles, PostgreSQL не запускает. Loopback Raft nodes membership test не равны SQL failover experiment. Прежняя authorization-read проверка отдельно указана в README.

Figure 2/§5.4 log safety проходят через реальные library adapters; §7 описывает control snapshot; §8 имеет настоящий control authorization barrier. SQL safety дополнительно требует data/fence proof. **Q4/Q9:** отдельные durable control stores/snapshots. **Q11/Q13/Q15:** явные rewind/basebackup и indeterminate failures. **Q16/Q17:** native PG commit/read semantics. **Q18/Q19:** нового SQL publication-prefix/standby-lock protocol нет. **Q20:** control election сама не удостоверяет inherited PG WAL. Q1–Q3/Q5–Q8/Q10 про native-WAL representation здесь неприменимы.

Завершена выбранная связная normal/error/restart трассировка, не полный аудит всех workflow, corruption, clock pause и production SQL behavior. Рейтинг надёжности из этого не выводится.


## Ответы на отдельные вопросы Q1–Q20

Таблица уточняет применимость к native-WAL проекту PGiraffe; доказательства и ограничения приведены выше.

| Вопрос | Механизм / граница |
| --- | --- |
| Q1 | Consensus не меняет native WAL headers; объект согласования — control metadata. |
| Q2 | Control log indexes отдельны от native record-end LSN; общего position mapping нет. |
| Q3 | Control terms не PostgreSQL timelines; единая branch identity из них не следует. |
| Q4 | Реальные HashiCorp/Bolt stable/log и durable control workflow; PGDATA отдельно. |
| Q5 | Entry соответствует control command, не одному native WAL record. |
| Q6 | Native term-start WAL record нет; control leader authority проверяется отдельно. |
| Q7 | RM_RAFT_ID/native consensus WAL resource manager в проверенном пути нет. |
| Q8 | Native term-to-WAL-position map и его rebuild procedure нет. |
| Q9 | Validated control snapshot/restore и bounded startup tail repair; native PG checkpoint/voter certificate отдельно. |
| Q10 | Control entry identity не доказывает PG WAL prefix или timeline ancestry. |
| Q11 | Planned stop verification и automatic fence/verify предшествуют promote; rejoin использует rewind/basebackup. Agent-quorum fence зависит от expiry enforcement. |
| Q12 | Измеренной границы native speculative WAL/pages/checkpoint divergence нет. |
| Q13 | Rewind с basebackup fallback есть; indeterminate failures явны, crossover стоимости не измерен. |
| Q14 | Native PG может сохранять speculative changes; page-persistence exclusion не добавлен. |
| Q15 | Controller snapshot не PG bootstrap; rewind/basebackup и target identity/history/replay checks — отдельный admission workflow. |
| Q16 | Native PG COMMIT/MVCC/SyncRep зависят от settings; data-Raft commit gate нет. |
| Q17 | VerifyLeader/Barrier/term rechecks защищают control authorization reads, но не обновляют PG snapshot и не ограничивают SQL replay. |
| Q18 | SQL publication-gap/complete-prefix fresh-read mechanism не добавлен. |
| Q19 | Протокола SQL ReadIndex wait, заблокированного собственным standby lock, нет. |
| Q20 | Library commit относится к inherited control prefix; last-observed PG WAL/replay требует sync/freshness assumptions и не автоматически last acknowledged history. |
