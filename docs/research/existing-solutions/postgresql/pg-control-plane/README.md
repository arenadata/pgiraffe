# pgElephant/pgControlPlane


[Deep architecture and executable analysis](architecture-analysis.md).

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7`](https://github.com/pgElephant/pgControlPlane/tree/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgElephant--pgControlPlane`. No upstream files changed.

**Update 2026-12-18:** Resolved both executable trees: root/prototype has a promotion ACK stub; Makefile/Dockerfile select cmd/server→internal/reconciler→cmd/agent with real pg_ctl promote, but demote is a stub. Isolated copy confirmed internal/reconciler compiler errors (unused query/concrete type assertion); prototype unit test passed. Thus the selected server is not established runnable at this pin.

## Control/management surface, not another Raft engine
Go service stores cluster catalog rows in an ordinary PostgreSQL database. Optional pgraft setup constructs GUC text and **only logs it**, then returns a configuration object; it does not install/apply that configuration in this method. [Catalog persistence](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/cluster/manager.go#L23-L44), [setup](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/orchestrator/orchestrator.go#L228-L265).

Prototype reconciler attempts promotion of the reachable replica with the smallest reported lag below 10 seconds by calling an agent HTTP endpoint. This is not Raft log freshness or a quorum certificate. [Selection](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/reconciler/reconciler.go#L31-L63). The separate selected `internal/reconciler`/cmd-agent path and its build failure are now established above; the prototype client reaches a stub ACK, not PG promotion.

Architecture established: management catalog/HTTP agents + backend PG WAL, with an advertised external pgraft integration. No implemented internal log/vote/commit/apply/snapshot protocol found in the traced setup. Neither management PG WAL nor generated GUCs creates WAL Raft, a SQL visibility barrier, safe membership/bootstrap, leader fencing, §8 deduplication or SQL linearizable reads.

## Source/license boundary

- `pgElephant/pgControlPlane`: public source; license evidence: no root license file identified; permission/terms not established.
