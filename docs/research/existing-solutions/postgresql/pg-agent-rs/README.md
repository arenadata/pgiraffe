# ophymx/pg-agent-rs


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`5e5a1d1c9bea187f91e8522b228997b95d6b4ea2`](https://github.com/ophymx/pg-agent-rs/tree/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/ophymx--pg-agent-rs`. No upstream files changed.

**Update 2026-12-18:** Traced walreceiver freeze, consecutive stable-position samples, strict maximum among reachable peers, CAS and actual role execution. A conditional five-node ANY1 schedule lacks automatic data/control intersection; this is source reasoning, not reproduced SQL loss. OpenRaft0.9.25/redb4.1.0 contracts checked; no Rust/PG tests.

## Architecture and verified path
External Rust agent embeds OpenRaft and redb for a **CAS primary lease**, pause and switchover commands; native PG physical replication and PGPool routing carry user traffic. Unlike PgVisor, `RaftRuntime` constructs the runtime and `Agent` wires its store and role executor into the HA loop. [Construction](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L320-L366), [wiring](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/agent.rs#L532-L578), [payload](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L80-L98).

```text
lease CAS -> Raft/redb -> committed control FSM -> HA decision -> RoleExecutor
SQL -> PG/PGPool -> physical WAL -> native sync feedback
```

Consensus leadership is not necessarily lease ownership. `try_takeover` includes expected `(holder,term)` and a proposer-minted timestamp; deterministic FSM applies the supplied value. Unknown control state is an error, not a vacant lease. Its read path explicitly calls `ensure_linearizable` or forwards to the leader. **That barrier protects lease metadata, not arbitrary SQL reads.** [Read/takeover](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L113-L147).

## Durable control state versus PG data
Log/vote/commit and serialized FSM are in redb; append commits before callback; FSM state and applied position persist together. Snapshot install persists FSM and snapshot metadata in separate writes, which need a crash-window check. It restores control state only, not a PG basebackup. [Durable adapters](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L288-L338), [apply/install](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L558-L610). Elections/current-term commitment/conflict handling are delegated to OpenRaft; this review did not re-prove library internals or complete membership operations.

A held lease whose store stays unknown past the retry budget yields demotion; nonholders take no role-changing action on unknown state. The executor performs stop/follow/promote and freezes walreceiver before candidacy to prevent a moving flush-position race. [Unknown-state path](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L322-L346), [action path](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L187-L225). A recent-serving witness can defer takeover under asymmetric reachability. [Witness](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L538-L580).

Native quorum commit is armed as `ANY 1 (other members)` after standby attachment and is not automatically disarmed. **ANY 1 is a majority only for particular pool sizes**; it is not automatically a five-node Raft data quorum. The operator has an explicit `allow-async` escape. [Sync action](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L443-L504). SQL execution and page changes precede native sync waiting; normal primary MVCC publication follows that wait. This is not a WAL Raft replay barrier; see [native PG ordering and exceptions](../pg-integration-boundaries.md). Demoted stopped PG stays stopped pending operator `cluster recover`, rather than automatic destructive rebuild. [Rejoin policy](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L430-L437).

## Source/license boundary

- `ophymx/pg-agent-rs`: public source; license evidence: [LICENSE-APACHE (Apache-2.0)](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/LICENSE-APACHE), [LICENSE-MIT (MIT)](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/LICENSE-MIT).
