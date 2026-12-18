# VALKV-LABS/pgcluster

English | [Русский](README.ru.md)

**Deep update 2026-12-18:** controller lease and agent watchdog are traced through heartbeat publication, timeout/delay, safe-mode and failed-stop outcomes. This remains conditional fencing, not observed power isolation; SyncStrict requiring all standby replies can block promotion. [Details](architecture-analysis.md).

**Deep analysis:** [architecture, failures and recovery](architecture-analysis.md).

**Basis:** source review, 2026-12-17; [`6941cb7045f6b723d7f8a2e9a4d80bb5df13c798`](https://github.com/VALKV-LABS/pgcluster/tree/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/VALKV-LABS--pgcluster`. No upstream files changed.

## Architecture and actual integration
Rust controller/proxy + `vk-agent` on PG hosts. OpenRaft coordinates topology, primary identity/LSN/timeline, modes and backup manifests. Sled stores the control log/vote; user rows use native PG WAL. The live runtime is in `raft/mod.rs`, **not** placeholder `raft/node.rs`; it creates SledLogStorage and an initially empty in-memory topology FSM. [Construction](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/mod.rs#L100-L155), [commands](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/commands.rs#L8-L55).

Vote and append flush sled before returning. However apply and InstallSnapshot only update in-memory topology/membership/last-applied and notify watchers; the reviewed snapshot builder also returns bytes without persisting an installed snapshot generation. With log purge, a complete restart needs the compacted FSM restored from durable storage; that path is not supplied by these methods. [Log persistence](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/storage.rs#L157-L189), [apply](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L104-L136), [install/get snapshot](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L177-L223). Conditional risk: compact -> restart all controllers -> retained tail cannot reconstruct discarded topology. Not reproduced; requires isolated restart test. Library Raft guarantees do not repair an adapter that loses snapshot state.

## WAL eligibility and failover order
Candidate selection actively probes received/replayed LSN; `SyncStrict` refuses promotion unless **all standbys answer**, because `ANY 1` alone does not identify which standby holds the last commit. It ranks scalar LSN and priority. [Candidate path](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/candidate.rs#L13-L108). This trades availability for data evidence; it is not standard Raft voting on PG WAL.

Failover invokes and verifies PG promotion **before** proposing `SetPrimary`; a failed proposal is logged and execution continues, and new timeline is temporarily hardcoded to 1. [Order](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/mod.rs#L73-L116). That creates a concrete obligation: fence/data-plane access must prevent a promoted-but-unpublished PG from serving unauthorized traffic. Controller lease independently probes a majority of voters, stamped at round start; this proves reachability, not unique SQL authority by itself. [Lease](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/lease.rs#L78-L121). Agent heartbeat/safe-mode/hard-stop paths have timeout, probe-error and failed-stop limits: is_running().await.unwrap_or(false) skips the stop attempt on observation error. [Watchdog error branch](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/main.rs#L123-L143). The metadata command does not create a WAL Raft replay barrier. Native sync waiting can delay normal primary MVCC publication; cancellation/restart and standby replay remain separate ([details](../pg-integration-boundaries.md)).

## Lifecycle, clients and PGiraffe
PG seed/repoint/slots/backup remain separate from control snapshots; membership of controllers differs from PG data-node membership. Native SQL sessions/unknown COMMIT outcomes do not become deduplicated because topology is replicated. Focused source review, no Rust build/tests/services; isolated Rust build was not prepared. Q4/Q8–Q10/Q13–Q17: useful explicit 'ask every possible ACK holder' admission and real promotion/publication ordering. Q1–Q3/Q19 remain open. Next: durable compacted-FSM restart, timeline ancestry, partial promote/SetPrimary failure, agent stop confirmation, sync fallback and proxy failover behavior.

## Source/license boundary

- `VALKV-LABS/pgcluster`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/LICENSE).
