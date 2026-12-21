# electricapp/pgbattery: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Authority and transition trace

The governor embeds OpenRaft; redb is the authoritative control store. Supervisor SQL changes PG configuration; gateway routes sessions. SQL bytes are never entries in this Raft log. `View::read` copies committed membership and mode; the reconciler holds the supervisor lock for local operations, while network `Effect`s execute afterwards under deadlines. This prevents a local promotion racing a local operation; it does not make the copied view a new quorum confirmation after every await. [1](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)

`required_sync_standbys(other)=other/2`; `sync_standby_list` lists every committed peer voter as `FIRST k`, rather than the connected subset. With N fixed data-bearing voters, the primary plus ceil(N/2)-1 standbys intersects each strict electoral majority. The WAL-position vote gate is the extra condition that makes intersection useful: in strict sync mode an intersecting voter must reject a candidate behind its live WAL position. This argument assumes a common lineage, correct names, durable sync ACKs and every control voter carrying PG history. It is not a proof of arbitrary joint-membership transitions. [2](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/replication.rs#L52-L146)[3](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L597-L643)

The state machine deliberately permits async degradation: after leadership grace, zero healthy streaming voters and intact control quorum select AsyncFallback. Reconciler first proposes `CommitSyncMode(false)`; only a later pass seeing committed async may clear the PG wait list. Returning to sync installs the list first, then proposes active mode. SQL timeout/failure is logged and a later observation retries. Consequently this is explicitly RPO>0 in fallback, even though Raft still has a majority. Merely seeing a sync-mode metadata entry is insufficient proof that an ALTER SYSTEM completed. [1](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)[2](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/replication.rs#L52-L146)

## Opening, continued fencing and recovery

Promotion first waits the previous-lease hold-down and claims the new timeline through committed control state. Initial write opening probes PG role/read-only/sync state, re-reads lease and hold-down after the probe, checks actual sync standby count or committed async mode, then removes read-only. The already-writable fast path returns Open before these rejection checks. Continued authorization therefore depends on the independent fence and gateway, not the initial-opening method alone. [1](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)[4](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252)

Lease renewal uses the observed quorum-ACK anchor, so a delayed observation cannot create a fresh full lease. The independent bounded fence changes read-only and attempts client-backend eviction. Scheduling and whole-host pause remain assumptions: a default GUC alone does not revoke a transaction already running. A direct privileged PG connection can also change settings; no Raft term is attached to each SQL COMMIT. Gateway backend loss returns 08006 for an in-flight operation; it does not replay an unknown COMMIT. [4](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252)[5](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348-L391)

## Durable states and crash windows

| State / owner | Mutation and durable boundary | Restart / snapshot |
|---|---|---|
| Vote, metadata log / OpenRaft-redb | redb transaction commit before vote return / log-flushed callback | reopen redb; truncate conflicts in control log |
| FSM, applied position, membership / adapter | serialized control state and progress persisted; snapshot install writes data/metadata/digest/progress together | snapshot restores metadata only |
| PGDATA, WAL, timeline / PG | native flush, replay, promotion; separate from redb | rewind with explicit divergence budgets or base copy |
| Lease, probes, health grace / governor | volatile clock-based observations | reconstructed, never a durable SQL certificate |

A crash after metadata mode/claim but before PG ALTER/promote leaves intent for reconciliation, not proof of a completed PG effect. A PG promotion followed by process death must be reconciled against the committed claim before writes reopen. A Raft snapshot cannot repair divergent pages. No distributed crash test was executed. [6](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L810-L875)

## Library contract and verification limits

Cargo.lock pins OpenRaft 0.9.25 and redb 4.4.0. OpenRaft requires durable votes before return, append persistence before LogFlushed, and persistent FSM plus applied membership or a persistent snapshot recovery strategy. redb write transactions default to Immediate durability; pgbattery's append commit is therefore not merely an OS-cache write. This adapter boundary was checked against the exact crate sources, not a proof of every OpenRaft engine interleaving. [7](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L74-L201)[8](https://github.com/cberner/redb/blob/7061f7e60d4573311c0636e161d417b93e9fd2b1/src/transactions.rs#L1495-L1551)

Established: fixed-set intersection arithmetic, deliberate degradation ordering, separate initial/continued gates, control persistence boundaries. Partial: joint voter/data-set changes, frozen-host fencing, all upgrade modes, end-to-end redb/PG repair. No Rust toolchain/build or author chaos tests executed.

## PostgreSQL and protocol boundaries

WAL insert/write/flush, buffer eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks and redo remain native PG in the traced paths; orchestration reconfigures synchronous settings and invokes promote/rewind/clone. No per-record Raft hook or custom resource manager was established. Normal synchronous primary COMMIT waits before ProcArray removal; page changes/local commit status, visibility, follower replay and successful client reply are distinct. Cancellation/settings overrides/restart require separate handling. See [native boundary trace](../pg-integration-boundaries.md). Existing transaction snapshots are not refreshed by a metadata read barrier.

| Requirement → implementation | Evidence status |
|---|---|
| Figure 2 stable vote/log before response | Control adapter/library boundary above; not a PG data certificate |
| §5.4/§5.4.2 election and current-term commit | Control-log property only; physical-history admission is separate |
| §6 membership | Control voters, synchronous ACK participants and PG eligibility are distinct |
| §7 snapshot/install | Control snapshot does not contain PGDATA or repair speculative pages |
| §8 reads/retries | No general SQL ReadIndex, durable request/result dedup or in-flight transactional migration established; eligible idle-session migration is separately described in the [client summary](README.md) |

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

1. [`src/governor/reconciler/mod.rs:234–346`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L234-L346)
2. [`src/governor/reconciler/replication.rs:52–146`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/replication.rs#L52-L146)
3. [`src/governor/network.rs:597–643`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L597-L643)
4. [`src/governor/fence.rs:197–252`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252)
5. [`src/gateway/handlers/failover.rs:348–391`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348-L391)
6. [`src/governor/storage.rs:810–875`](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L810-L875)
7. [OpenRaft0.9.25 storage contract](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L74-L201)
8. [redb4.4.0 durability default](https://github.com/cberner/redb/blob/7061f7e60d4573311c0636e161d417b93e9fd2b1/src/transactions.rs#L1495-L1551)

The fence reports `Closed::Fenced` after the read-only close succeeds even when `terminate_client_backends` fails or times out: `log_termination` records that outcome without changing this return. Backend eviction is attempted, not established by that status. Existing transactions/direct clients therefore require their own successful-disconnection or process-fencing evidence. [Error path](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252).
