# electricapp/pgbattery


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4`](https://github.com/electricapp/pgbattery/tree/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/electricapp--pgbattery`. No upstream files changed.

**Update 2026-12-18:** Traced voter-derived sync lists, commit-async-before-clear ordering and sync-before-mode restoration. The fixed-set synchronous argument excludes intentional RPO>0 fallback; continued writable authority depends on the independent fence/gateway, beyond initial opening. OpenRaft0.9.25/redb4.4.0 contracts checked; no Rust/chaos tests.

## Architecture and verification boundary
External Rust governor + PostgreSQL process supervisor + PG-wire gateway. OpenRaft coordinates cluster metadata; redb stores its log/vote/snapshots. Native PostgreSQL carries SQL data through physical WAL. This is **control log + PG WAL**, not SQL/WAL entries in Raft. Focused reading of construction, storage adapters, vote gate, lease, write gate, fencing and failover; no Rust build (Cargo unavailable). The extensive author chaos tests were not run.

```text
metadata command -> OpenRaft -> redb -> cluster FSM -> governor/supervisor
SQL -> gateway -> native PG primary -> WAL streaming -> sync standby ACK
```

[Type/payload](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L40-L76), [actual construction](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L230-L314). Cluster FSM records voter/learner intent, lineage, sync mode, primary term and claimed timeline. Its apply index prevents duplicate metadata execution; it is not a client transaction deduplication key. [State](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L23-L116), [apply](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L710-L735).

## Persistence and protocol boundary
Append serializes entries in a redb write transaction and commits before the OpenRaft completion callback. Vote writes explicitly request immediate durability; membership and applied position are paired, and snapshot install writes data/metadata/digest/progress together. [Append store](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L461-L500), [callback/error](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L1289-L1345), [applied/snapshot](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L1510-L1607), [snapshot transaction](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/storage.rs#L810-L875). A snapshot contains the control FSM, not PG pages. OpenRaft supplies elections/log matching/current-term commitment and joint-membership machinery; those library internals were not independently proved here. Add-learner/change-membership calls are actually exposed. [Membership](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/raft.rs#L1053-L1071).

## WAL, promotion, visibility
The RPC handler applies a **live WAL-position gate before OpenRaft voting**; strict sync mode permits zero lag, async mode permits a configured budget. Timeline ordering relies on a committed timeline-claim/promotion discipline, not merely the scalar timeline number in isolation. [Gate](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L597-L643), [actual dispatch](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/network.rs#L734-L782), [threshold](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L982-L1017).

Promotion waits out the prior lease and checks local PG role/timeline. Opening writes checks a current lease, failover hold-down and delivered synchronous-standby durability; `PrimaryOpened` separately gates gateway routing. [Promotion](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/follow.rs#L115-L160), [write gate](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L680-L753). Lease renewal is anchored at the quorum ACK instant rather than giving stale contact a fresh full interval. A separate bounded fence task changes read-only and attempts client-backend eviction. [Lease](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/lease.rs#L108-L177), [fence](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252).

SQL still executes and becomes MVCC-visible through native PG paths, without a Raft apply barrier. The control proof must also cover session overrides, cancellation, direct PG-port clients, process freezes and the assumptions that make timeline ordering safe. Those are integration questions, not contradictions in OpenRaft. Rewind has explicit divergent-WAL budgets and bounded execution; basebackup/rejoin remain a separate PG lifecycle from Raft snapshots. [Repair entry points](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/crates/pgbattery-supervisor/src/process/rewind.rs#L1-L105).

## Client and PGiraffe relevance
Idle replayable sessions can reconnect behind a surviving gateway connection. In-flight requests/transactions are not blindly re-executed: backend loss reports SQLSTATE 08006 and an unknown outcome, including COMMIT. [Actual disconnect path](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348-L391). This directly addresses the boss's distinction between connection, transaction outcome and deduplicated retry (§8).

## Recheck: initial opening differs from continued authorization

`open_writes` revalidates lease/hold-down/sync readiness before changing a fenced primary to writable. But when `state.read_only.settled(false)` already holds, it returns `WriteGate::Open` before those rejection checks. Continued authorization therefore also depends on the independent fence task and gateway checks, not on this method rechecking every already-open result. This is a more precise call-path description, **not an established fence bypass**; races, scheduling delay and stop confirmation remain to be tested. [Fast path](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/reconciler/mod.rs#L707-L743), [independent fence](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/fence.rs#L197-L252). Native execution/page changes and MVCC publication also need distinct treatment ([PG ordering](../pg-integration-boundaries.md)).

## Source/license boundary

- `electricapp/pgbattery`: public source; license evidence: [LICENSE_COMMERCIAL (see text)](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/LICENSE_COMMERCIAL), [LICENSE (AGPL-3.0)](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/LICENSE).

Commercial offer is explicitly documented in `LICENSE_COMMERCIAL`, including an Enterprise binary/private-source repository. This review covers the pinned public tree only; private-feature guarantees were not audited.
