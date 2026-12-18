# ophymx/pg-agent-rs: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `5e5a1d1c9bea187f91e8522b228997b95d6b4ea2`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Connected lease and PG execution path

OpenRaft/redb replicates primary-lease CAS, pause and switchover commands; linearizable metadata reads call ensure_linearizable or forward. The HA tick observes local PG, peers and lease; RoleExecutor executes promote/stop/follow decisions inline with the HA loop. This is not WAL consensus or a SQL ReadIndex. [1](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L113-L147)[2](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)

Before taking a dead holder's lease, candidacy asks reachable peers whether they recently observed that holder SERVING. A standby then detaches its walreceiver, waits until peers no longer report receiving, and requires positions stable across consecutive ticks. A rival disappearing between samples delays one tick, then is omitted if still unavailable. Selection compares the strict maximum of reachable flushed (timeline,LSN), node ID only breaking exact ties; it then CASes expected holder/term. This closes the moving-position and allowed-lag problems in that path, but the quantified set is reachable peers, not automatically every holder of an ANY1 ACK. [2](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)

RoleExecutor journals promotion best-effort: journal failure logs a warning and promotion proceeds. `promote_and_wait` is ensure-shaped and retried; unknown completion is reconciled from role. Demotion uses ensure_stopped and logs failure, so an unsuccessful stop is not a durable fence certificate. Successful promotion triggers quorum-commit convergence and PGPool self-attach; the ANY1 policy arms after a standby is attached, and may initially remain unarmed. This interval is an intentional data guarantee boundary. [3](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L255-L365)

## Persistence, recovery and quorum limits

redb stores log/vote/commit and a serialized FSM including applied ID and membership. Append commits before its callback. FSM effects and progress are one serialized transaction; snapshot serializes control state only, installs it, then serves metadata. Cargo.lock pins OpenRaft0.9.25/redb4.1.0; redb defaults to Immediate. Independent native PGDATA, GUCs and operation journal require re-observation on restart. A Raft snapshot cannot supply a PG baseline. [4](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L483-L613)

Failure schedule requiring additional admission proof: for five data nodes, an ANY1 write set {old primary A, standby B} can be disjoint from a Raft lease quorum {C,D,E}. If A/B become unreachable, reachable maximum among C/D/E does not certify the write. Frozen positions solve temporal comparison, not this set intersection. This is a conditional source-derived schedule, not a reproduced five-node loss; scope may deliberately be three nodes or an operator may impose stronger settings. Even in three nodes, external privileged settings/cancellation and a still-serving old PG require explicit fencing assumptions. [2](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)[3](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L255-L365)

No Rust build or distributed test executed. Established: actual CAS/runtime wiring, strict reachable maximum, walreceiver freeze, durable control FSM/progress. Partial: general topology data-holder intersection, successful physical stop under host pause, bootstrap admission and SQL client reconnect/unknown outcome.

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

1. [`crates/pg-agent-core/src/raftconsensus.rs:113–147`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L113-L147)
2. [`crates/pg-agent-core/src/ha.rs:512–765`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/ha.rs#L512-L765)
3. [`crates/pg-agent-core/src/roleexec.rs:255–365`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/roleexec.rs#L255-L365)
4. [`crates/pg-agent-core/src/raftstore.rs:483–613`](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L483-L613)

Snapshot install is a separate durability path from atomic batch apply. `install_snapshot` decodes and persists `self.data`, then writes `META_SNAPSHOT` in a second redb transaction. A crash/error between those writes leaves new FSM/applied/membership with older snapshot metadata. No common-generation restart selection was established in this review; callback error propagation alone is not cross-write atomicity. [Actual install](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftstore.rs#L596-L613).
