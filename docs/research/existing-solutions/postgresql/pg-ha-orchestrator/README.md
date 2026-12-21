# evansuslovich/pg-ha-orchestrator

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`dd8e34518f24e116d291629c0c5443262bb8a4c0`](https://github.com/evansuslovich/pg-ha-orchestrator/tree/dd8e34518f24e116d291629c0c5443262bb8a4c0). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/evansuslovich--pg-ha-orchestrator`. No upstream files changed.

## Educational Raft; PostgreSQL integration planned
The executable is a Go net/rpc Raft simulation with a single integer FSM (`SET/ADD/SUBTRACT`). Author explicitly states PostgreSQL containers/logical replication/provisioning are not started. [Declared boundary](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/README.md#L1-L7), [actual apply](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/raft/log_replication.go#L199-L220). `Node` stores term/vote/entries in Go fields, despite the 'persistent state' comment; no PG or stable-state adapter is on this path. [Node state](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/raft/server.go#L70-L91).

Thus it does illustrate log matching/replication and ordered FSM application, but not crash/restart durable Figure 2 Raft or a PG primary election. Pause/resume of a living process is not recovery after losing volatile memory. No WAL mapping, PG MVCC/commit gate, rewind/basebackup, membership data admission, snapshots or client SQL dedup/read procedure established.

Bounded protocol/FSM/source review; no build or RPC simulation launched (go.mod/README require Go 1.27+, local 1.22.2). Q4: educational implementation only; Q1–Q3/Q8–Q10/Q13–Q17/Q19 remain future integration. Revisit when PG code exists; do not count a planned orchestrator as a working PG solution.

## Source/license boundary

- `evansuslovich/pg-ha-orchestrator`: public source; license evidence: no root license file identified; permission/terms not established.
