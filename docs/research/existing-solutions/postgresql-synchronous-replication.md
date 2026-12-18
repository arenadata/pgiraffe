# PostgreSQL 18.0 synchronous physical replication

## 1. What the baseline provides

**Use stock PostgreSQL to measure the cost of a second durable copy.** It does not elect a primary.
The [three-zone design](../../architecture/replication-reliability.md#7-agreed-research-scope) also requires safe publication, automatic failover and fencing.

| Mechanism | PostgreSQL 18.0 | Proposed use in pgiraffe |
| --- | --- | --- |
| [WAL transport and feedback](#2-which-copy-is-durable) | Stock sender and receiver | Reuse byte transport. Verify the matching history and voter separately. |
| [Waiting for a commit](#3-when-can-a-wait-end) | Stock backend wait | Reuse progress notifications. Require a core check that cancellation cannot bypass. |
| [Read authority and promotion](#4-what-happens-after-a-failure) | Standby queries and promotion exist. An operator or manager selects the primary. | Let an extension run elections and fresh read rounds. Enforce the results in core. |
| [Membership and repair](#4-what-happens-after-a-failure) | Configured standby names and offline tools | Replicate voting rules. Fence divergent copies before repair. |

**Sources:** [PostgreSQL synchronous replication](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1126-L1155), [failover](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1437-L1475), [extension boundary](../../architecture/extension-feasibility.md).

## 2. Which copy is durable?

Use the [fixed baseline](consensus-comparison.md#2-postgresql-baseline): primary A, physical standbys B and C, logged tables and durable storage.
With `synchronous_standby_names = 'ANY 1 (b, c)'` and `synchronous_commit = on`, the normal path waits for one eligible standby to flush.
The [quorum counts standby replies](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1233-L1249), in addition to A's local flush.
This gives two copies in the example. It does not attach an election term to either copy.

The [receiver reports write, flush and apply separately](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L1132-L1138).
[`remote_write` can stop at the standby operating system](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1163-L1176).
[`remote_apply` waits for replay](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1177-L1187).
If B satisfies that wait, a query on C can still miss the write. A subsequent fresh read needs its own [authority and snapshot check](../../architecture/follower-reads.md#5-which-read-contract-fits-postgresql).

**Sources:** PostgreSQL documentation and receiver code above; [Raft message requirements](../../architecture/raft-state-mapping.md#3-messages).

## 3. When can a wait end?

The backend [sets local commit status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1498-L1509)
before [waiting with its transaction still active](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557).
Local status does not mean every snapshot can see the row. The [query cancellation branch](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L317-L325) issues a warning and ends the wait:

```c
			SyncRepCancelWait();
			break;
```

The wait can also [return early](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L178-L187).
Clearing the standby list [wakes all queues](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L973-L984).
The [stock experiment](../../reviews/commit-replication-recheck.md#publication-logical-output-and-a-dependent-write) observed release after a configuration change.
A wake-up alone cannot authorize publication, even if an extension controls the normal feedback path.

**Sources:** PostgreSQL transaction and wait paths above; [prepared outcomes and other outputs](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries).

## 4. What happens after a failure?

**Failure schedule, not a measured outage.** A and B flush X. A replies, then fails. C lacks X.
Promoting C without recovering X would lose an acknowledged write. B must participate in selecting or supplying the surviving history.
An archive outage can delay recovery. It cannot justify choosing a shorter history.

PostgreSQL [requires an outside failure detector and a way to fence A](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1437-L1462).
Changing the list of standbys changes who can satisfy the wait. It does not run a [joint election](consensus-comparison.md#membership-and-joint-consensus).
Compare [Patroni](patroni.md) and [pg_auto_failover](pg-auto-failover.md) for managed transitions.
After divergence, [rewind or rebuild A](../../decisions/former-primary-rejoin.md) before returning it to service.

**Sources:** PostgreSQL failover documentation above; [promotion and inherited WAL](../../architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal).
