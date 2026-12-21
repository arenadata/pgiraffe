# pgElephant/rale

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`ca08d06723dd29614f4cf589641339dc35f7af32`](https://github.com/pgElephant/rale/tree/ca08d06723dd29614f4cf589641339dc35f7af32). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgElephant--rale`. No upstream files changed.

## Adjacent C coordination/KV library, no PG adapter established
`librale` + `raled` + CLI implement a standalone coordination/KV system. Build targets and source tree do not connect PostgreSQL WAL, SQL hooks or physical replication. The local distributed log appends term/string entries into a bounded per-node in-memory array; that function alone is not durable replicated-log commitment. [Append](https://github.com/pgElephant/rale/blob/ca08d06723dd29614f4cf589641339dc35f7af32/librale/src/dlog.c#L124-L157).

This family's name/README consensus claims do not establish Figure 2 Raft or a PG integration. Native PG log topology, apply/visibility, promotion/rewind/bootstrap, SQL client behavior have no identified call path. Keep as an adjacent dependency candidate, not another Raft-for-PG implementation. Broader standalone-library protocol/durability audit is pending and outside a claim of PG integration.

Bounded build/tree/log-path review, no build scripts, dependency installers, daemons or tests run. Q4/Q8–Q10/Q13–Q17: possible external control-plane material only; current data-plane applicability unknown. No correctness or performance claims adopted.

## Source/license boundary

- `pgElephant/rale`: public source; license evidence: no root license file identified; permission/terms not established.
