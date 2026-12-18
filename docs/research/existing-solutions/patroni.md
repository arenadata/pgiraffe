# Patroni: external leader election and PostgreSQL replication

## 1. Decision

**Use Patroni as the external baseline for [pgiraffe](../../architecture/replication-reliability.md#7-agreed-research-scope).**
Its [leader lock](#2-authority-and-fencing) selects a primary. Its [replication policy](#3-three-decisions-about-one-commit) controls which standbys must reply.
Neither mechanism makes every SQL visibility decision conditional on a durable WAL majority.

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
