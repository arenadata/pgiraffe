# db-branch/db-branch

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`227b2b86c4fc4cd9f28e847ee77679545afd8fe5`](https://github.com/db-branch/db-branch/tree/227b2b86c4fc4cd9f28e847ee77679545afd8fe5). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/db-branch--db-branch`. No upstream files changed.

## Scope: consensus on a database-management catalog
Go service uses HashiCorp Raft for bases, branches, node placement, operation records, modules and credentials. It is not a Raft-replicated PostgreSQL transaction stream. SQL databases are managed artifacts behind a separate engine adapter. [State/command schema](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L22-L106). Persistent mode creates Bolt log/stable storage and file snapshots; explicit in-memory mode also exists. The adapters are actually passed into `raft.NewRaft`. [Construction](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L107-L138).

Metadata write -> `ApplyAt` leader/forwarder -> `raft.Apply` -> FSM -> optional `OnApply` orchestration notification. The follower's committed index returned by forwarding and its own applied position are deliberately separate. [Write path](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go#L299-L343), [FSM callback](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L684-L700). Snapshot serializes the catalog and restores it; not PostgreSQL pages. [Snapshot](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1376-L1387), [restore](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go#L1419-L1435). Deep review traced exact HashiCorp1.8.0/Bolt2.4.2 persistence callbacks; it does not claim a full library audit.

## Data/recovery/client boundary
The cluster's base replication loop concerns **base snapshots**, distinct from Raft catalog replication. There is no index-to-LSN mapping or SQL commit hook on the traced path. PostgreSQL WAL, checkpoints and MVCC stay inside the managed PG engines. A catalog command committing does not prove that the local filesystem/runtime side effect has completed; The deep trace distinguishes dropped `OnApply` notifications from actual base-snapshot reconciliation: received snapshots are re-enumerated before AddReplica; real transfer crash tests remain unrun. A Raft snapshot does not recreate a missing base image or install its WAL.

This is not a promised HA replicated PG primary, so lack of SQL replay gating/primary fencing is a scope boundary. Raft membership registers control servers, not PG synchronous replicas. API/proxy routing is not §8 client-command deduplication for SQL, and control barriers are not linearizable SQL reads. Q4/Q8–Q10/Q13–Q17: useful catalog-versus-data and committed-versus-materialized separation; Q1–Q3/Q19 do not follow from its consensus engine.

Deep review traced receive→re-enumerate→properties→AddReplica and restart reconciliation. Five focused author tests passed for catalog reopen/error outcome and full/rebuild/failure replication; replication uses doubles, and no PG/ZFS service or crash cluster ran. Remaining: real physical-transfer crash/admission and complete membership/storage failure campaigns. No claim of a full product safety audit.

## Source/license boundary

- `db-branch/db-branch`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/LICENSE).


The December18 deep pass ran five focused author tests: catalog reopen/error outcome and replication full/rebuild/failure. All passed; mock/non-PG limits are recorded in the architecture analysis.
