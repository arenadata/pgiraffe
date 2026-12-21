# pgElephant/pgControlPlane: architecture analysis

Source `d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7`, review 2026-12-18.

## Executable matrix changes the conclusion

There are two actually wired source trees. Root main.go imports the top-level reconciler, file-backed prototype store and handlers; it starts StartReconciler. Its HTTP promotion client calls `/v1/commands/promote`; agent/agent.go only logs that request and returns 200. It is an ACK stub, not a native promotion. Makefile `build` and Dockerfile select a different tree: cmd/server constructs internal/reconciler with a PG catalog and internal/agent.Coordinator. cmd/agent registers `/api/v1/commands` and its promote handler really executes pg_ctl promote. The older README's prototype selection is not the selected image behavior. [1](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/Makefile#L33-L44)[2](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/server/main.go#L79-L94)[3](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/agent/main.go#L242-L310)

However the selected internal/reconciler does not compile at the pinned revision: recordEvent declares unused query and type-asserts concrete *cluster.Manager as though it were an interface. Executed Go1.26.2 targeted test in an external source copy reproduced those compiler errors (lines354/359). Initial readonly attempt stopped at missing go.sum entries; allowing dependency resolution only in the copy reached compilation. The prototype reconciler author unit test passed independently. No production service was started. [4](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)

## Trace of implemented intent, without claiming a runnable server

The internal loop lists catalog clusters, bounds concurrent reconciles with a semaphore, computes status and chooses an up replica by priority+health−lag/resource penalty. This is not a WAL-prefix or synchronous-ACK eligibility check. On unhealthy primary it changes the OLD catalog role to replica; it does not call SendDemoteCommand in that path. It then invokes promoteNode. SafePromote waits for HTTP200 before changing the new catalog role; the async branch publishes the role while a goroutine performs promotion. HTTP retry only checks status, not durable result identity. [4](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)[5](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/agent/coordinator.go#L245-L319)

The selected agent waits for pg_ctl promote to return and reports failure, but executeDemote returns nil without action. Thus even wiring SendDemoteCommand elsewhere would not establish physical fencing through this implementation. The prototype endpoint is a different stub; do not confuse the two agents. [3](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/agent/main.go#L242-L310)

## State and recovery

| State | Owner and boundary |
|---|---|
| Cluster/node roles, agent registration | ordinary PG management catalog; SQL update independent of node PG effect |
| Prototype backup jobs | separate local file store in root executable |
| Managed PGDATA/WAL | external database nodes, native promote/replay |
| HTTP command attempt/result | retries and volatile response; no atomic effect/result ledger established |

Crash after catalog demotion before remote promotion leaves metadata changed without stopping the old primary. Crash after successful remote promotion before catalog update leaves an unrecorded role transition; a fresh loop uses catalog/status, not a durable promotion transaction. No controller leader lease or consensus fence was established in either reconciler. Generated pgraft GUC text in orchestrator is logged, not applied. No linked internal Raft engine, joint membership, snapshot install or SQL visibility certificate was established. [4](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)[6](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/orchestrator/orchestrator.go#L228-L265)

This completes the executable/stub boundary and failing build trace. A running consensus/failover claim cannot be established from this pinned tree. External pgraft engine behavior is outside this management module; native data repair and session unknown outcomes remain separate, not implemented by catalog durability.

## PostgreSQL and management boundary

The selected agent implements native pg_ctl promote, while demote is a no-op; root/prototype promotion is only an HTTP ACK stub. The selected internal server fails compilation at this pin. Management catalog SQL durability is not a replicated controller log, exclusive leader lease or PG data certificate. Native WAL/SyncRep/MVCC semantics are relevant only when configured by an actual managed PG deployment; the generic [native trace](../pg-integration-boundaries.md) is not evidence this controller implements those gates.

| Actual obligation | Evidence boundary |
|---|---|
| Controller exclusivity | No implemented internal consensus/leader lease established |
| Durable metadata | Ordinary PG catalog transactions, separate from managed-node effects |
| Promotion/fencing | Native promote command exists; demote is a stub and old-role catalog update is no stop |
| Snapshot/bootstrap | No controller snapshot/install protocol established; no PGDATA installation inferred |
| Reads/retries | HTTP retries have no durable result identity; no SQL ReadIndex/dedup path established |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | No controller replicated-log progress; management catalog revision is not WAL entry identity |
| Q3 | No controller election term/lease generation established |
| Q4 | Management PG catalog plus independent managed-node WAL/PGDATA; no internal Raft store |
| Q5 | HTTP command attempts/catalog transactions; no replicated entry boundary |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | No controller snapshot/configuration recovery protocol established |
| Q10 | Heuristic priority/health/lag ranking is not a proven WAL-prefix eligibility check |
| Q11 | Demote is a stub; no complete fenced former-primary rejoin path established |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | No state-complete PG bootstrap or consensus snapshot installation established |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | No implemented controller quorum read barrier to map to SQL snapshots |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | No native inherited-WAL current-term certification established |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`Makefile:33–44`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/Makefile#L33-L44)
2. [`cmd/server/main.go:79–94`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/server/main.go#L79-L94)
3. [`cmd/agent/main.go:242–310`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/agent/main.go#L242-L310)
4. [`internal/reconciler/reconciler.go:195–359`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)
5. [`internal/agent/coordinator.go:245–319`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/agent/coordinator.go#L245-L319)
6. [`internal/orchestrator/orchestrator.go:228–265`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/orchestrator/orchestrator.go#L228-L265)
