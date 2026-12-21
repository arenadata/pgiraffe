# dgudgh/ClusterGuard-HA

English | [Русский](README.ru.md)

**Deep update 2026-12-18:** automatic failover also traces actual fence→verify→authorize→promote. Agent-quorum inference assumes timely local enforcement; the data floor is the last sampled primary LSN, not the last client ACK. Five control/recovery/membership and five mocked PG-orchestration tests passed; no real PG failover. [Evidence](architecture-analysis.md).

**Deep analysis:** [architecture, failures and recovery](architecture-analysis.md).

**Basis:** source review, 2026-12-17; [`0151614b86c69ba4af2605a7ebb3fb25d121251c`](https://github.com/dgudgh/ClusterGuard-HA/tree/0151614b86c69ba4af2605a7ebb3fb25d121251c). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dgudgh--ClusterGuard-HA`. No upstream files changed.

## Architecture
Go multi-engine HA control plane with agents/gateway ownership. HashiCorp Raft + Bolt/file snapshots replicate a serialized **control-state image** through `ValidateReplicatedState/ApplyReplicatedState`; SQL and PG WAL stay native. [Storage construction](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L937-L1023), [FSM](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L417-L434). Thus a control snapshot is not a physical PG snapshot, and voter membership is not the synchronous-WAL participant set.

## Authority/read and real PG effects
Mutation authority requires `VerifyLeader`. Authorization reads additionally wait for FSM `Barrier`, recheck leadership and term, then verify quorum again: being leader and having applied inherited control entries are explicitly distinct. [Actual read guard](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go#L1130-L1167). This protects ownership decisions, not arbitrary SQL MVCC snapshots.

The planned PG switchover records: revalidate, authorize, fence source writes, capture final WAL, stop source, verify stopped, wait target replay, promote, activate writes, transfer endpoint. Importantly, the execution implementation really checks `IsStopped`, waits replay and only then calls Promote; it records indeterminate outcomes after partial mutations. [Plan](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/operations.go#L318-L335), [execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go#L566-L620). Failover after an already unreachable source has a different plan and must not inherit the planned-switchover guarantee automatically. Native SQL visibility/sync acknowledgements remain PG's; Raft is not a data commit/apply gate. Rewind/basebackup node-sync is separate from controller snapshot installation.

## Executed check and limits
Read construction/FSM, authority, PG candidate provenance and switchover plan/execution. **Executed upstream** `go test ./internal/consensus -run '^TestAuthorizationReadWaitsForRealRaftFSMAndCallerDeadline$' -count=1 -timeout=40s`: PASS, 1.855 s, Go 1.22.2. It creates three loopback Raft nodes in temporary directories, delays FSM apply, checks read deadline and loss of majority. No PG, Docker or user services started. This validates the tested authorization barrier, not SQL failover/data safety. Log is retained in the dossier and external run cache.

Q4/Q8–Q10/Q13–Q17: useful enforceable stop/replay/open ordering and §8-style control ReadIndex distinction. Q1–Q3/Q19 remain SQL integration problems. Automatic-failover fencing, partial-plan outcomes, tail repair, membership and fallback rejoin were deepened. Remaining: full PG/host-pause/last-ACK eligibility proof, all snapshot/restart interleavings and client outcomes. Library protocol internals were not independently audited.

## Source/license boundary

- `dgudgh/ClusterGuard-HA`: public source; license evidence: [LICENSE (AGPL-3.0)](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/LICENSE).
