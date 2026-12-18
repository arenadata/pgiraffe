# seraphico/pg-ha


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`368404b7d5996dff08e3557ea38365f214c86d17`](https://github.com/seraphico/pg-ha/tree/368404b7d5996dff08e3557ea38365f214c86d17). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/seraphico--pg-ha`. No upstream files changed.

**Update 2026-12-18:** Traced restart reload, pending SetPg/readback, flush-mark catch-up, pre-promote sync configuration and mode handoff. Persistent startup independently loads FSM/progress files: mixed-generation crash windows remain, despite individual fsyncs. OpenRaft0.9.24 adapter contract checked; no Rust/PG tests.

## Finding and source scope
Rust HA manager with an embedded OpenRaft-backed DCS, a separate PostgreSQL lifecycle manager and proxy. Raft replicates **KV/CAS/TTL operations on leadership/configuration state**, not PostgreSQL transactions. DCS leadership and PG leader-lock ownership are separate concepts. Native WAL replication can be async (the enum default), FIRST sync, or ANY quorum. [Commands](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L111), [modes](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/synchronous_mode.rs#L15-L69).

## Log topology and real path
`RaftDcs` builds an actual `Raft::new` with log/state-machine adapters; callers can choose persistent or in-memory stores. Persistent mode uses its own framed `raft_log.wal` plus hard-state/FSM/membership/snapshot files; this WAL is **not pg_wal**. SQL -> PG execution/page changes/WAL -> native replication -> optional sync wait -> normal primary MVCC publication; DCS CAS -> Raft quorum -> KV FSM -> HA action. [Construction/storage selection](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/raft_dcs.rs#L140-L240), [persistence methods](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1091-L1208).

Storage errors propagate as Raft storage errors. Snapshot install persists FSM, membership, snapshot and hard state sequentially; startup loads those files independently without common-generation selection, leaving a cross-file crash window despite individual fsyncs. A DCS snapshot transfers control data, not a physical PG base backup. TTL timestamps for new Set entries are supplied by the leader; expiration is an explicit replicated command, avoiding independent follower wall-clock mutation for those entries. [Install](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1221-L1260), [timestamp contract](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L57).

## Sync eligibility, fencing and recovery
Priority-sync transitions remove a member from DCS `/sync` **before** removing it from PG's wait list; additions change PG configuration first, then publish only caught-up standbys relative to the captured flush mark. Quorum mode has a distinct transition implementation; do not extend the priority rule to it without inspecting that machine. [Actual three-phase path](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L894-L970). Elections additionally restrict PG data-history eligibility; an old writable primary without the lock is stopped. [Eligibility](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/election.rs#L121-L166).

Demotion writes standby configuration then attempts immediate PG stop even if the write failed, recording unconfirmed fencing when stop fails. DCS-unreachable handling also demotes. [Demotion](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L1105-L1128), [DCS failure](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L1317-L1348). Thus a committed control decision is followed by a fallible local action; promotion, stop confirmation, watchdog and rewind/bootstrap are an independent safety chain. No Raft-index-to-data-LSN commit barrier was found in the traced path. Normal primary MVCC publication follows the synchronous COMMIT wait; cancellation, settings changes, restart and standby replay are separate boundaries ([details](../pg-integration-boundaries.md)).

## Source/license boundary

- `seraphico/pg-ha`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/LICENSE).
