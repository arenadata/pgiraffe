# Patroni: external leader election and PostgreSQL replication

## 1. Decision

**Use Patroni as the external baseline for [pgiraffe](../../architecture/replication-reliability.md#7-agreed-research-scope).**
Its [leader lock](#2-authority-and-fencing) selects a primary. Its [replication policy](#3-three-decisions-about-one-commit) controls which standbys must reply.
Neither mechanism makes every SQL visibility decision conditional on a durable WAL majority.
See the [four architecture questions](#5-four-architecture-questions) for client recovery, standby bootstrap and live changes.

| Component | Deployment in the examined paths | What pgiraffe can reuse |
|---|---|---|
| Patroni daemon and distributed configuration store (DCS) | External process and service | A preloaded worker can coordinate role changes. The target design must establish authority without this external store. |
| Watchdog | External system or device | Additional fencing if a process stalls. Keep database checks independent of reset timing. |
| Streaming, synchronous wait, promotion and rewind | Stock PostgreSQL features under external control | Use stock transfer and repair tools. Enforce visibility, fresh snapshots, replay limits and the fork in core. |

These paths do not require a Patroni extension in each SQL backend or a modified PostgreSQL server. The classification covers the mechanisms below.

**Sources:** [Patroni daemon](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/__main__.py#L274-L274), [streaming defaults](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L7-L13), [extension feasibility](../../architecture/extension-feasibility.md).

## 2. Authority and fencing

**Verified source.** Patroni [tries to acquire the leader lock](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L393-L402).
On DCS outage, the [failure handler](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L2774-L2788) can keep the primary running after a successful failsafe check. Otherwise it initiates offline demotion for a running primary in this path.

**Project documentation.** Failsafe mode requires acknowledgement from all listed peers. A conflicting lock update does not qualify.
The DCS majority and PostgreSQL majority can occupy different sides of a partition.
An optional watchdog resets the host if keepalives stop. Required mode makes activation a condition for promotion.
The documented default margin can expire during a process suspension. Test that interval separately from network loss.

**Fresh reads.** `/primary` checks role and lock for a routing request. A connected client can take a later snapshot.
For pgiraffe, confirm authority and local publication before each new protected snapshot. Preserve fixed snapshots.

**Sources:** [Failsafe conditions](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/dcs_failsafe_mode.rst#L26-L47), [watchdog timing](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/watchdog.rst#L14-L20), [activation failure](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1324-L1339), [routing checks](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L23-L27), [snapshot boundary](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries).

## 3. Three decisions about one commit

1. **Durability.** Assume A is primary and either B or C must flush WAL. With `synchronous_commit=on`, a normal completed wait gives two durable copies. The DCS lock does not store the second copy.
2. **Client success.** Asynchronous replication is the default. In synchronous mode without strict mode, Patroni can permit standalone writes when no suitable standby remains. It then restricts automatic promotion. Strict mode retains a wait, but a transaction can select `local` and succeed without remote flush.
3. **Visibility.** PostgreSQL 18.0 normally keeps the writer active during the wait. A query cancellation can end that wait after local commit. Other transactions can then see a change that a promoted standby lacks. Patroni documents this limit even in strict mode.

**Membership.** Quorum mode orders changes to eligible voters in `/sync` and the PostgreSQL standby list. Its aim is for each eligible election quorum to intersect the last successful write set.
The [two updates](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1084-L1091) use different mechanisms:

```python
                if transition == 'quorum':
                    logger.info("Setting leader to %s, quorum to %d of (%s)", leader, num, ", ".join(sorted(nodes)))
                    sync = self.dcs.write_sync_state(leader, nodes, num, version=sync.version)
                    if not sync:
                        return logger.info('Synchronous replication key updated by someone else.')
                elif transition == 'sync':
                    self.state_handler.sync_handler.set_synchronous_standby_names(nodes, num)
                    ssn_updated = True
```

Reuse the transition tests. Interrupt each update and recompute the safe promotion set after restart.
This ordering alone does not establish a committed membership record or durable votes under both configurations.

**Sources:** [Synchronous and strict modes](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L44-L59), [cancellation](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L109-L109), [quorum policy](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L176-L191), [transition invariant](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1048), PostgreSQL [flush levels](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L3161-L3187), [wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557), [cancel path](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L311-L325).

## 4. Promotion, recovery and failure test

Patroni runs [`pg_ctl promote`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/__init__.py#L1428-L1440).
PostgreSQL [can still replay local and archived WAL](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3634-L3644). Candidate selection cannot impose an exact fork position.
For rejoin, Patroni [stops the target](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/rewind.py#L537-L541) and [can run rewind](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/rewind.py#L562-L569).
For pgiraffe, preserve branch evidence and local votes first. Rebuild if safe rewind is impossible.

**Proposed test.** Isolate A from B and C while A can still renew the DCS lock. Enable strict quorum mode.
Cancel a waiting commit. Read from a second session on A. Repeat with `synchronous_commit=local` and record client success separately.
Remove A, then test promotion and rejoin without the archive. Measure time to safe service separately from repair.
Whether the surviving nodes can certify every inherited record before promotion remains [open](../../architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal).

**Comparison.** [BiHA](biha.md#2-extension-and-core) documents integration with modified core.
[Neon](neon.md#2-sql-and-page-server-progress) feeds WAL quorum progress back to PostgreSQL.
[PolarDB](polardb.md#3-sql-visibility-and-page-writes) checks progress inside database paths.
Patroni provides the comparison for external coordination with stock replication.

**Sources:** [Rejoin requirements](../../decisions/former-primary-rejoin.md), [replay and promotion](../../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin), [research scope](../../architecture/replication-reliability.md#7-agreed-research-scope). This study checks source and documentation. It does not report a fault injection run.

## 5. Four architecture questions

1. **Raft log and WAL.** The DCS records leadership and `/sync` policy. A Raft-backed DCS agrees on changes to that metadata; PostgreSQL WAL does not enter the DCS log. PostgreSQL [reports receive-side progress as write, flush and replay](postgresql-synchronous-replication.md#2-which-copy-is-durable). Patroni changes the [backend wait policy and promotion conditions](#3-three-decisions-about-one-commit). There is no DCS commit or apply index that gates WAL delivery, local flush, standby replay or SQL `COMMIT`. The normal wait can delay the reply, with the cancellation and policy exceptions above. On failover, the [promotion and repair paths](#4-promotion-recovery-and-failure-test) use PostgreSQL timelines. A locally applied suffix absent from the winner's history can be lost. The former primary does not roll it back in place; it rewinds or rebuilds.

2. **Client operation after primary change.** Patroni checks candidate health and [acquires the DCS lock before enforcing the primary role](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L2143-L2167). A load balancer can use [`/primary` or `/read-write`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L23-L31) to route new connections. `/leader` only checks the lock; a standby leader can also hold it.

   Demotion [stops the old PostgreSQL server](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1985-L1990). The client or pool must reconnect. PostgreSQL rolls back an open transaction when its backend exits. Session state does not transfer. For lost `COMMIT` replies, safe retries and session restoration, use the [client retry contract](postgresql-synchronous-replication.md#client-retry-contract).

3. **Initial state and catch-up.** The DCS [`initialize` key](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replica_bootstrap.rst#L6-L9) distinguishes replica creation from first cluster bootstrap. Patroni [documents a leader or a replica tagged `clonefrom`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replica_bootstrap.rst#L189-L195) as the built-in source. It also supports [custom restore methods](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replica_bootstrap.rst#L94-L112). Source code [runs `pg_basebackup -X stream`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/bootstrap.py#L291-L297) and [reads the DCS again before choosing whom to follow](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L614-L627).

   PostgreSQL uses the [backup checkpoint's redo LSN and retained WAL](postgresql-synchronous-replication.md#5-four-architecture-questions) to recover and follow the current timeline. The backup command does not name a durable slot by default. Retention across the handoff is a separate condition, and custom methods must supply a usable copy and the required WAL. If no source retains the missing WAL, [reinitialize the replica](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L812-L815).

4. **Live membership.** Data standbys can join or leave online. There are three separate sets: DCS service voters, Patroni `/sync` failover voters, and PostgreSQL `ANY k` acknowledgers. The [resolver](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L68-L104) aims for intersection between write acknowledgements and promotion evidence. With `n` active standbys and `k` required replies at steady state, `/sync.quorum` is `n-k`. In an automatic race with quorum active, an ordinary standby candidate [needs `n-k` qualifying peer LSN reports if it belongs to the voting set, or one more otherwise](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1568-L1588). This count is independent of the DCS service majority.

   The former leader named in `/sync` [can pass the quorum check without enough reports](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1681-L1685) if it observes no node ahead. A named manual failover candidate [can bypass the quorum precheck](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1721-L1729). Promotion still requires the [DCS leader lock](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L2143-L2167). The report count is a promotion eligibility check. It does not fence the old primary.

   Copy completion alone grants no voting rights. With an empty synchronous list, Patroni [sets the PostgreSQL list and waits for confirmation](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L106-L138) before registering voters. First admission [checks that the new setting took effect and the streaming connection reached its target LSN](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/sync.py#L517-L547). When the list is nonempty, the [resolver can register voters first](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L419-L444). It [removes inactive standbys](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L384-L417) without their consent and can remove them from either list first. If the synchronous list becomes empty, it clears the voter list first.

   After an interruption, the [next loop rediscovers both states](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1065) and retries. A conflicting [versioned DCS update](#3-three-decisions-about-one-commit) stops that attempt. Strict mode [retains a blocking wait](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L191-L191) when no replicas remain active. Use [switchover and leader step-down](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L675-L682) before planned removal of a leader. Automatic replacement requires an eligible survivor and the [DCS lock and fencing](#2-authority-and-fencing).
