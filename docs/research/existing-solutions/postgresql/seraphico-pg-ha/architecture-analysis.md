# seraphico/pg-ha: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `368404b7d5996dff08e3557ea38365f214c86d17`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Two histories and the live quorum executor

Raft protects KV/CAS/TTL DCS metadata. Native PG WAL carries user effects. The leader lock, embedded Raft leadership and PG primary are distinct. Priority mode removes DCS eligibility before dropping a PG sync participant; additions configure PG then publish only caught-up members. Quorum mode is a separate executor, not the same rule with ANY substituted for FIRST. [1](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L894-L970)

`QuorumExec::cycle` first reloads after executor restart and returns. A later cycle observes SHOW, replication status and /sync. A pending SetPg is recorded before issuing ALTER/reload, and subsequent cycles confirm SHOW or retry/write back before planning another relaxation. This accounts for a file write succeeding when reload or the caller times out. The mark is taken from observed effective shape; a fresh mark forbids lowering q in the same cycle. Only voter flush positions at least the mark count as caught up, without a lag allowance. Each DCS/PG action rechecks lease; one PG action ends the cycle because reload is asynchronous. Failure or `Ok(false)` DCS write stops the sequence. [2](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/quorum_sync.rs#L586-L799)[3](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/quorum/mark.rs#L38-L76)

Finalization of another leader's /sync precedes planner steps. Before promotion the executor installs and confirms `ANY n' (V')` while still in recovery; failure refuses promotion. Priority→quorum writes the quorum representation first; quorum→priority requires converged V=S, q=0, n=|S| before FIRST and handoff. Leaving to async waits for remaining voters to catch up before clearing control eligibility. Unreasonable/wildcard values are replaced without relaxing q. Strict insufficient-standby mode installs a blocking placeholder. The planner and executor preserve separate (V,q) election and (S,n) ACK states; changing one store does not atomically change the other. [2](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/quorum_sync.rs#L586-L799)

## Election and fencing

The live quorum vote runs before anchoring the lease/acquiring the lock. Stored quorum-kind /sync remains authoritative even if desired mode has already changed to async. An ineligible local primary is stopped; a failed prior stop is retried before another election. Demotion writes standby configuration and attempts stop even if that write failed. Paused mode explicitly changes lease treatment; a hung primary requires the configured watchdog. These paths protect authority through local actions, not per-COMMIT generation checks. [4](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/election.rs#L78-L194)

## Persistence and restart boundary

The persistent store uses a framed raft_log.wal, independently atomic JSON hard state, FSM, membership/applied cursor and snapshot. WAL replay reconstructs entries/purge; invalid identity or unreadable existing state fails startup. Atomic JSON writes fsync temporary contents, rename, then fsync directory. Normal apply persists FSM first and membership/applied second; install additionally writes snapshot and hard state sequentially. Startup independently loads these files; it does not select one common installed generation. [5](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L606-L749)[6](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1171-L1260)

Crash after FSM replacement but before membership replacement can leave new state with an old reported applied cursor; crash during install can mix snapshot generations. This is an established cross-file crash window, not a reproduced SQL-loss counterexample. Deterministic KV replay and preserved log may repair particular batches, but idempotence/generation consistency across every install is not established by individual fsyncs. Old Set entries with now=0 fall back to per-node wall clock, while new entries carry leader-stamped time. [6](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1171-L1260)[7](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L150)

OpenRaft is locked to 0.9.24. Its storage contract requires state/applied/membership to describe the same prefix; adapter error propagation does not make multi-file replacement atomic. In-memory constructors are also available and do not provide crash durability. Control snapshots contain no PG pages: clone/rewind and voter admission remain separate. No Rust build, fault injection or running PG test executed; the complete planner state space and cross-file failure outcomes remain partial.

## PostgreSQL and protocol boundaries

WAL insert/write/flush, buffer eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks and redo remain native PG in the traced paths; orchestration reconfigures synchronous settings and invokes promote/rewind/clone. No per-record Raft hook or custom resource manager was established. Normal synchronous primary COMMIT waits before ProcArray removal; page changes/local commit status, visibility, follower replay and successful client reply are distinct. Cancellation/settings overrides/restart require separate handling. See [native boundary trace](../pg-integration-boundaries.md). Existing transaction snapshots are not refreshed by a metadata read barrier.

| Requirement → implementation | Evidence status |
|---|---|
| Figure 2 stable vote/log before response | Control adapter/library boundary above; not a PG data certificate |
| §5.4/§5.4.2 election and current-term commit | Control-log property only; physical-history admission is separate |
| §6 membership | Control voters, synchronous ACK participants and PG eligibility are distinct |
| §7 snapshot/install | Control snapshot does not contain PGDATA or repair speculative pages |
| §8 reads/retries | No general SQL ReadIndex, durable request/result dedup or transaction migration established |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | Control progress is not a complete-record WAL end LSN |
| Q3 | Control election/lease generation separate from PG timeline |
| Q4 | Separate durable control state plus PG WAL/data, as traced above |
| Q5 | Control command/rule boundary, not each native WAL record |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | Control snapshot progress/configuration; PG checkpoint separate |
| Q10 | Physical prefix relies on PG history/eligibility, not equal control index |
| Q11 | Offline rewind/rebuild or external rejoin policy; control truncation insufficient |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | Physical clone/catch-up separate from control snapshot/admission |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | Control metadata barrier does not filter speculative SQL snapshots |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | No native inherited-WAL current-term certification established |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`crates/pg-ha-core/src/ha/mod.rs:894–970`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/mod.rs#L894-L970)
2. [`crates/pg-ha-core/src/ha/quorum_sync.rs:586–799`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/quorum_sync.rs#L586-L799)
3. [`crates/pg-ha-core/src/quorum/mark.rs:38–76`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/quorum/mark.rs#L38-L76)
4. [`crates/pg-ha-core/src/ha/election.rs:78–194`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-core/src/ha/election.rs#L78-L194)
5. [`crates/pg-ha-dcs/src/store.rs:606–749`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L606-L749)
6. [`crates/pg-ha-dcs/src/store.rs:1171–1260`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/store.rs#L1171-L1260)
7. [`crates/pg-ha-dcs/src/state_machine.rs:25–150`](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs#L25-L150)
