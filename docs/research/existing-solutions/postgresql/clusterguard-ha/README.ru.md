# dgudgh/ClusterGuard-HA

[English](README.md) | Русский

**Углубление 2026-12-18:** automatic failover тоже реально проходит fence→verify→authorize→promote. Agent-quorum inference требует своевременного local enforcement; data floor — последний sampled primary LSN, не последний client ACK. Прошли пять control/recovery/membership и пять mocked PG-orchestration tests; настоящий PG failover не запускался. [Доказательства](architecture-analysis.ru.md).

**Подробный разбор:** [архитектура, отказы и восстановление](architecture-analysis.ru.md).

**Основание:** разбор исходников, 2026-12-17; [`0151614b86c69ba4af2605a7ebb3fb25d121251c`](https://github.com/dgudgh/ClusterGuard-HA/tree/0151614b86c69ba4af2605a7ebb3fb25d121251c). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dgudgh--ClusterGuard-HA`. Исходники проекта не изменялись.

## Архитектура
Go multi-engine HA control plane с agents/gateway ownership. HashiCorp Raft + Bolt/file snapshots передают сериализованный **control-state image** через `ValidateReplicatedState/ApplyReplicatedState`. SQL/PG WAL остаются native. [Storage construction](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L937-L1023), [FSM](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L417-L434). Snapshot control plane не является physical PG snapshot, voters не равны sync-WAL participants.

## Полномочия/read и реальные PG effects
Mutation authority требует `VerifyLeader`. Authorization read дополнительно ждёт FSM `Barrier`, перепроверяет term/leadership и quorum: лидерство и применение унаследованных control entries явно различаются. [Read guard](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L1130-L1167). Это защищает ownership decision, не SQL MVCC snapshot.

Planned switchover: revalidate, authorize, fence source writes, capture final WAL, stop source, verify stopped, wait replay, promote, activate writes, transfer endpoint. Execution действительно проверяет `IsStopped`, ждёт replay и лишь затем вызывает Promote; partial mutations получают indeterminate outcome. [Plan](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations.go#L318-L335), [execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L566-L620). Failover недоступного source имеет другой plan, гарантию planned switchover переносить на него нельзя. SQL visibility/sync ACK остаются PG, data commit/apply gate Raft нет. Node-sync rewind/basebackup отделён от controller snapshot.

## Выполненная проверка/ограничения
Прочитаны construction/FSM, authority, provenance кандидатов, switchover plan/execution. **Запущен upstream** `go test ./internal/consensus -run '^TestAuthorizationReadWaitsForRealRaftFSMAndCallerDeadline$' -count=1 -timeout=40s`: PASS, 1.855 с, Go 1.22.2. Три loopback Raft nodes в temporary dirs, задержка FSM apply, проверка deadline/read без majority. PG/Docker/user services не запускались. Это проверка control authorization barrier, не SQL failover/data safety. Log сохранён в досье и внешнем run cache.

Q4/Q8–Q10/Q13–Q17: полезны stop/replay/open ordering и §8-разделение control ReadIndex. Q1–Q3/Q19 остаются SQL integration. Углублены automatic failover fencing, partial-plan outcomes, tail repair, membership и fallback rejoin. Далее: полный PG/host-pause/last-ACK eligibility proof, все snapshot/restart interleavings и client outcomes. Library internals отдельно не аудированы.

## Доступность и лицензия

- `dgudgh/ClusterGuard-HA`: публичные исходники; основание лицензии: [LICENSE (AGPL-3.0)](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/LICENSE).
