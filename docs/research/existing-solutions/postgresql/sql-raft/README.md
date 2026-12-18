# euforia/sql-raft

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`bb4ab091b98eaccbfa1677107f1822a6062183ae`](https://github.com/euforia/sql-raft/tree/bb4ab091b98eaccbfa1677107f1822a6062183ae). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/euforia--sql-raft`. No upstream files changed.

## Historical HA experiment
Go wrapper builds old HashiCorp Raft with Bolt stable/log store, file snapshots and JSONPeers. Its FSM only prints log entries; snapshot writes `{}`, restore is a no-op. **User SQL/WAL are not the FSM.** [Construction](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L95-L113), [FSM](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/fsm.go#L13-L82).

Actual behavior follows Raft role observations: the state manager starts, reassigns, demotes or promotes a PG resource. Demotion stops PG then starts following a leader; promotion invokes native `pg_ctl` command. Followers run basebackup only when PG_VERSION is missing, then write recovery.conf. [Role dispatch](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/state.go#L166-L210), [follower init](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L160-L201), [demote/promote](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L283-L310). Raft peer admission uses `AddPeer`/leader forwarding, separate from successful PG data catch-up. [Join](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L180-L198).

Architecture: election/control log + stock PG WAL. Native SQL execution/MVCC, streaming and client commit remain PG's; no quorum-certified WAL prefix, data freshness vote or SQL apply barrier appears in the traced role observer. Existing divergent PGDATA is not repaired merely by rewriting recovery.conf; rewind/rebuild is a missing operational contract. Default leader observation alone does not establish failover without acknowledged-data loss. No SQL ReadIndex or client deduplication/session migration established.

Focused source review, no build/deployment/author tests; old unpinned dependency API and privileged resource commands were not executed. Q4/Q8–Q10/Q13–Q17: useful small illustration of **Raft role event versus PG lifecycle**, not a safety reference. Next: pin dependencies, enforce data admission/fencing, implement divergent-tail repair and test partial transition/restart. Q1–Q3/Q19 remain outside its implementation.

## Source/license boundary

- `euforia/sql-raft`: public source; license evidence: no root license file identified; permission/terms not established.
