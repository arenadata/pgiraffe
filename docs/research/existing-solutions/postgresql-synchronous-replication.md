# PostgreSQL 18.0 synchronous physical replication

## 1. What the baseline provides

**Use stock PostgreSQL to measure the cost of a second durable copy.** It does not elect a primary.
The [three-zone design](../../architecture/replication-reliability.md#7-agreed-research-scope) also requires safe publication, automatic failover and fencing.
See the [four architecture questions](#5-four-architecture-questions) for client recovery, standby bootstrap and live changes.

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

## 5. Four architecture questions

1. **Raft log and WAL.** There is no Raft log, election term, commit index or apply index. The standby reports separate [write, flush and replay positions](#2-which-copy-is-durable). In `ANY` mode, the primary calculates the [Nth latest position for each level](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L627-L649). This controls the backend's [synchronous wait after local commit](#3-when-can-a-wait-end). It does not gate WAL delivery, local flush or replay on another standby.

   A [transaction waiting at the time of a crash](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1342-L1352) can survive on the recovered primary but be absent from a standby. Promotion [replays available local and archived WAL](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L654-L659). It does not truncate at a synchronous wait threshold. If the chosen history lacks the suffix, fence the former primary and [rewind or rebuild it](#4-what-happens-after-a-failure).

2. **Client operation after primary change.** An operator or HA manager detects failure, fences the old primary and promotes a standby; see [failover](#4-what-happens-after-a-failure). At connection time, [multi-host libpq](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/libpq.sgml#L1108-L1114) can use [`target_session_attrs=read-write`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/libpq.sgml#L2342-L2350). This selects a server that accepts writes by default. It cannot detect two writable primaries.

   The application or pool discards a failed connection and opens a new one. The [protocol rolls back an open transaction at backend exit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/protocol.sgml#L1553-L1572). Session state, such as settings and temporary tables, does not move to the new backend. Sessions already on the standby [can stay connected during promotion](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1724-L1731). For a lost `COMMIT` reply, see the [client retry contract](#client-retry-contract).

3. **Initial state and catch-up.** Take a physical `pg_basebackup` from a running primary or [eligible standby](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L79-L98). `-X stream` [copies WAL in parallel](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L388-L399). [`-R` prepares standby startup](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L227-L240). The backup label [identifies the checkpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L628-L636). Recovery [starts at its redo position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1707-L1720) and [checks the minimum recovery point and backup-end requirement](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L2232-L2245).

   The standby [resumes streaming after its last valid record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L639-L651) and follows [timeline history across failover](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L700-L705). Use the [same physical slot for backup and streaming](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L605-L624) to retain WAL across that handoff. A sufficient [archive or `wal_keep_size`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L786-L795) can also retain it. Recovery cannot skip a gap. If no source retains the missing WAL, take a new backup.

4. **Live membership.** Standbys can join or leave while the primary runs. Reload [`synchronous_standby_names`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1355-L1361) to change the acknowledgement set or threshold. [`FIRST` uses priority; `ANY` uses a count](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L4807-L4832). An [eligible sender](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L776-L808) must be active, be streaming or stopping, match the configuration and report a valid flush position. Its reply must reach the requested LSN to satisfy the wait. A copied backup gives no election vote.

   A disconnect can leave [too few eligible standbys](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L603-L625). The primary does not reduce the count automatically. The operator can change it without the unavailable standby. Clearing the list [ends pending waits](#3-when-can-a-wait-end). That does not verify enough replies under the old rule. If a change stops midway, PostgreSQL provides no joint transition or automatic rollback. To remove the primary, the operator must [pick a safe history, fence the old primary and coordinate promotion](#4-what-happens-after-a-failure).

### Client retry contract

PostgreSQL [rolls back a transaction still open at session termination](https://www.postgresql.org/docs/18/protocol-flow.html#PROTOCOL-FLOW-TERMINATION).
But the server can finish a command before it detects the disconnect.
If the reply to `COMMIT` is lost, the client cannot infer rollback.
This also applies to a write in autocommit mode.
[`PQreset`](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-PQRESET) opens a new connection. Restore session settings and prepared statements before use.

**Application pattern for database writes.** Fence the old writer and establish the surviving history first.
Retry the whole transaction with the same request ID and payload.
In a logged table, claim a unique ID with [`INSERT … ON CONFLICT DO NOTHING RETURNING`](https://www.postgresql.org/docs/18/sql-insert.html#SQL-ON-CONFLICT).
Only the transaction that inserts the ID may perform the write. Store its result in the same transaction.
On conflict, read the saved result in a fresh snapshot on the authoritative primary. Reject a different payload.
If the outcome remains unresolved, do not repeat the write without the ID.
Retain IDs through the retry window. This pattern cannot recover lost history or deduplicate external effects.

**Sources:** PostgreSQL 18 protocol termination, libpq connection controls and `INSERT` semantics above.
This contract addresses [question 2 of the shared questionnaire](https://github.com/arenadata/pgiraffe/blob/cdc39b6a153aae37e8fbaf83f207c209f9d81338/docs/research/existing-solutions/postgresql/analysis-questions.md#L27-L29).
