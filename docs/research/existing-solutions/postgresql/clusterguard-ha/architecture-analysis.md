# dgudgh/ClusterGuard-HA: deep architecture trace

English | [Русский](architecture-analysis.ru.md)

2026-12-18; pinned commit [`0151614b86c69ba4af2605a7ebb3fb25d121251c`](https://github.com/dgudgh/ClusterGuard-HA/tree/0151614b86c69ba4af2605a7ebb3fb25d121251c). Source trace and explicitly named checks; conclusions are bounded below.

## Authority topology and concrete contracts

HashiCorp Raft 1.7.3 replicates serialized control-state images, not PostgreSQL rows or WAL. Controller quorum, active writer ownership lease and PG data history are separate states. The constructed runtime uses Bolt for log/stable state and file snapshots. A PG action is a fallible external effect after control authorization; it is not the controller FSM's SQL execution. [persistent construction](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L937-L1041)

```text
control-state mutation -> Raft/Bolt -> replicatedFSM -> repository state
ownership read -> VerifyLeader + Barrier + term recheck + VerifyLeader
PG operation -> bound topology/identity evidence -> fence/verify -> authorize
             -> promote/readiness -> activate writes -> endpoint -> repair
```

| State | Durable boundary | Recovery/consumer |
| --- | --- | --- |
| Raft log/term/vote/configuration | HashiCorp stable/log store; actual adapters passed to NewRaft | Library replays with its recovered membership, not static peer list. |
| Control FSM image | Apply validates, updates machine, then records accepted image; Snapshot copies that image | Restore bounds bytes, validates and calls restore-specific API when available. |
| Ownership and workflow progress | Control repository plus step-completion/lease interfaces | Retry checks completed operations and re-verifies external reality. |
| SQL data/role | Independent PG WAL, PGDATA, native stop/promote/rewind | Native persistence is not included in controller snapshots. |

`ApplyReplicatedState` returning an ordinary error does not replace the FSM snapshot image. A distinguished committed-with-warning outcome is preserved, rather than turning a durable commit warning into an abort. Snapshot Persist checks copy and sink.Close; Restore is an application restore, not PGDATA installation. [FSM/snapshot](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L407-L485)

## Reads, elections and storage adapter boundary

Mutation authority requires current Raft leader plus VerifyLeader. Authorization reads additionally capture term, wait Barrier, recheck role/term, verify quorum again and recheck term. This is necessary because quorum contact alone says nothing about applied inherited control entries. It protects signed ownership information; an ordinary SQL snapshot is not replaced/refreshed by this barrier. [authority/read](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L1130-L1167)

The exact HashiCorp dependency's contract persists term/vote and matching log before positive protocol responses; our source audit is of integration and selected dependency contracts, not a proof of every library interleaving. The pinned project also performs **its own startup log repair before NewRaft**, which deserves separate scrutiny: it backs up an outlier/torn suffix only with validated retained/snapshot evidence; contiguous corrupt histories without sufficient evidence are rejected. This is application recovery policy on top of the library, not the generic Raft right to erase any suffix. [tail repair](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L621-L719); [persistent construction](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L937-L1041)

## Planned versus automatic PG transitions

Planned switchover authorizes transition, fences source writes, captures final WAL, stops source and checks IsStopped, waits target replay, then promotes and activates/redirects. Stop failure rechecks reality; before promotion rollback can restart/reopen source under the transition contract. Once promotion may have happened, errors become indeterminate rather than claiming rollback. [planned switchover](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L542-L620); [orchestration test schedules](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations_test.go#L1510-L1607)

Automatic failover also has an actual fence-before-promote path, filling the earlier dossier's gap. It revalidates bound target identity/upstream/timeline/replay evidence, invokes `failoverSafety.Fence`, persists step completion, invokes Verify and requires `old_primary_fenced=pass`, then authorizes and promotes. Retried operations inspect completed steps and real target role; a completed promotion with failed endpoint reconciliation is not repeated blindly. [automatic failover execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L704-L812); [target evidence](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations.go#L363-L440)

The fence provider has two distinct assumptions. It can obtain a signed restricted-agent isolation response or external fence/status confirmation. Alternatively configured agent-quorum mode commits a transition lease and waits stale authorizations out; Verify may then infer isolation from expired authorization plus a live majority lease even if the old agent is unreachable. That latter mode relies on agents enforcing expiry, clock/time bounds and fail-closed isolation; it is not an observed power-off or an unconditional asynchronous guarantee. [fence dispatch](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/coordination/failover_safety.go#L211-L283); [fence verification](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/coordination/failover_safety.go#L305-L329)

Candidate `replay_lsn >= last observed primary current_lsn` and matching bound history are concrete eligibility checks. **A last observation is not automatically the last acknowledged commit.** Data-loss guarantees still require the deployment's native sync settings and evidence freshness/intersection; controller membership alone cannot supply them. Session overrides/cancellation and a local restart can change native guarantees. Normal primary MVCC waits before ProcArray removal when required; no Raft gate is inserted into physical standby redo.

## Membership, bootstrap and crash windows

Controller membership reads live library configuration. Expansion validates final odd size ≥3, serially AddVoter and rolls back prior additions on error; retirement rejects current leader, serially RemoveServer and validates final odd size. Intermediate library changes remain separate entries: a failed RPC may have an unknown membership outcome and local rollback is not an atomic multi-node transaction. HashiCorp's membership protocol must be evaluated under its own version, not assumed identical to paper §6. [controller membership](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L1342-L1468)

Controller snapshot admission is not PG data admission. Rejoin explicitly distinguishes rewind and full basebackup; failure of both after switchover leaves indeterminate recovery, not a false restored state. Interruptions between fence/progress persistence, promotion/progress, endpoint transfer and repair are reconciled via recorded steps and external checks, but a full crash campaign across those interfaces was not run. [orchestration test schedules](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations_test.go#L1510-L1607); [automatic failover execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L704-L812)

## Checks, properties and applicability

New targeted author tests cover three startup-tail repair schedules, rejected-FSM snapshot handling, controller membership expansion and PG source-loss/switchover/rollback/rewind fallback schedules. Exact results are in [recovery/membership log](clusterguard-recovery-membership.log) and [PG orchestration log](clusterguard-pg-orchestration.log). The latter uses SQL/node-controller doubles; it does not start PostgreSQL. Actual loopback Raft nodes in the membership test are distinct from an SQL failover experiment. The previous authorization-read check remains separately recorded in README.

Figure 2/§5.4 log safety is delegated through real library adapters; §7 control snapshot contents are explicit; §8 control authorization reads have a real barrier; native SQL safety additionally needs a data/fence proof. **Q4/Q9:** separate durable control stores and snapshots. **Q11/Q13/Q15:** explicit rewind/basebackup recovery with indeterminate failures. **Q16/Q17:** stock PG commit/read semantics remain native. **Q18/Q19:** no new SQL publication-prefix or standby-lock protocol. **Q20:** control election does not certify inherited PG WAL by itself. Q1–Q3/Q5–Q8/Q10 concern a native-WAL Raft representation this project does not implement.

This completes the selected normal/error/restart architecture trace, not all workflow, storage corruption, clock pause or production SQL behavior. No reliability ranking is inferred.


## Individual Q1–Q20 dispositions

The table states applicability to PGiraffe's native-WAL design; evidence and qualifications are in the traces above.

| Question | Mechanism / boundary |
| --- | --- |
| Q1 | No consensus changes to native WAL headers; the agreed object is control metadata. |
| Q2 | Control log indexes are separate from native record-end LSN; no shared position mapping. |
| Q3 | Control election terms are not PostgreSQL timelines; no unified branch identity follows. |
| Q4 | Real HashiCorp/Bolt stable/log storage plus durable control workflow; PGDATA is independent. |
| Q5 | Control-command entry boundaries, not one native WAL record per entry. |
| Q6 | No native term-start WAL record. Control leader authority must be assessed separately. |
| Q7 | No RM_RAFT_ID/native consensus WAL resource manager on the traced path. |
| Q8 | No native term-to-WAL-position map or rebuild procedure for such a map. |
| Q9 | Validated control-state snapshot/restore and bounded startup tail repair; native PG checkpoint/voter certificate is separate. |
| Q10 | A control entry identity does not prove a PostgreSQL WAL prefix or timeline ancestry. |
| Q11 | Planned source stop verification and automatic fence/verify precede promote; rejoin explicitly uses rewind/basebackup. Agent-quorum fencing depends on expiry enforcement. |
| Q12 | No measured bound on native speculative WAL/pages or checkpoint divergence cost. |
| Q13 | Rewind with basebackup fallback exists; indeterminate failures are explicit, but no cost crossover was measured. |
| Q14 | Native PG can persist speculative changes; no page-persistence exclusion mechanism is added. |
| Q15 | Controller snapshot is not PG bootstrap; native rewind/basebackup and target identity/history/replay checks form a separate admission workflow. |
| Q16 | Native PG COMMIT/MVCC and SyncRep remain settings-dependent; no data-Raft commit gate. |
| Q17 | VerifyLeader/Barrier/term rechecks protect control authorization reads; they do not refresh a PG snapshot or bound SQL replay. |
| Q18 | No SQL publication-gap/complete-prefix fresh-read mechanism is added. |
| Q19 | No protocol resolves a SQL ReadIndex wait blocked by its own standby lock. |
| Q20 | Library commits inherited control prefix; last-observed PG WAL/replay evidence needs sync/freshness assumptions and is not automatically last acknowledged history. |
