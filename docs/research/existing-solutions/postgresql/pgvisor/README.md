# dreamoutbox/pgvisor

English | [Русский](README.ru.md)

**Deep update 2026-12-18:** leader minority isolation does not itself trigger the traced fence; stop/fallback errors are not confirmed, and resync can clear PGDATA after ignoring stop failure. The proxy can retry a write after losing its response, without durable dedup. Independently source-checked, not runtime-reproduced. [Details](architecture-analysis.md).

**Deep analysis:** [architecture, failures and recovery](architecture-analysis.md).

**Basis:** source review, 2026-12-17; [`7e335d2629ff40e967c26350bab9c906e88c2ac5`](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dreamoutbox--pgvisor`. No upstream files changed.

## Finding: library components are not the active election path
Rust workspace contains OpenRaft type declarations, log/FSM storage adapters and a `FailoverOrchestrator`. However repository-wide call-site searches found **no `Raft::new` or consensus `client_write` in the shipped executables**; `FailoverOrchestrator` is referenced by its own tests/exports, not by the sidecar monitor. The active sidecar election polls HTTP status, builds a reachable-ID list, waits five misses, then lets the lowest ID promote. [Actual election](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L165-L245). This is not Figure 2 Raft voting/replication. A dependency or storage trait implementation does not prove a running consensus cluster.

## Available components and separate journals
`ClusterCommand` carries registration, role and arbitrary metadata, not SQL/WAL. Storage implements durable vote/log callbacks and applied metadata persistence; its independent WAL and state files are not PostgreSQL WAL. Snapshot payload contains control FSM nodes/roles/KV/membership, not PGDATA. [Payload](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/types.rs#L19-L44), [adapter](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/engine.rs#L165-L205), [apply](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/engine.rs#L279-L308). FSM writes temp+fsync+rename but no parent directory fsync in that method. [Persistence](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/state_machine.rs#L92-L112).

SQL -> sidecar-managed PG -> native WAL streaming/replay. The active election ranks by node ID, not a quorum certificate of data-history freshness; it directly invokes supervisor promote. The hypothetical path in the unused orchestrator cannot supply the missing production vote/log path. [Unused orchestrator semantics](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/orchestrator.rs#L77-L120).

## Failure, client and scope
Fencing runs immediate `pg_ctl stop`, falling back to an attempted child kill whose result is not enforced. [Action](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L311-L355). Promotion does not establish that the lowest reachable ID contains every acknowledged transaction. A conditional failure scenario is asymmetric HTTP reachability yielding different reachable sets and therefore different lowest IDs; no durable one-vote-per-term mechanism was found in the active monitor. This is a source-derived risk, not a reproduced split brain. Backup/PITR restore is a PG lifecycle, not InstallSnapshot of this metadata FSM. No SQL ReadIndex or client serial-number deduplication established; the deep proxy trace establishes an unknown-outcome write retry risk.

**Verification:** read manifests, core storage/FSM/orchestrator and executable call sites; no Rust toolchain/build prepared, no author tests or PG services executed. Q4/Q8–Q10/Q13–Q17: useful negative example for checking build/call wiring, and a source of PG supervisor actions. Not an established working Raft+PG implementation at this revision. Next: wire an actual Raft runtime/network, define data eligibility and membership/restore contracts before testing consensus claims.

## Source/license boundary

- `dreamoutbox/pgvisor`: public source; license evidence: no root license file identified; permission/terms not established.
