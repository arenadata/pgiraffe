# pg_auto_failover: a monitor extension and external keepers

## 1. Decision

**The monitor shows how a stock extension can coordinate failover.** It runs in a separate PostgreSQL instance.
Its [role assignments](#2-authority-and-fencing) do not execute inside the application database's [commit path](#3-replication-and-candidate-selection).
See the [four architecture questions](#5-four-architecture-questions) for client recovery, standby bootstrap and live changes.

| Component | Deployment in the examined paths | What pgiraffe can reuse |
|---|---|---|
| Monitor | Stock PostgreSQL extension in an external service | Keep health observations and requested roles separate. A local worker can track them, but the target requires authority from the data voters. |
| `pg_autoctl` keeper | External process on each data host | Automate stop, restart, catch-up and repair. Treat completion as evidence to check before admission. |
| Data servers | Stock streaming replication, synchronous commit and promotion | Use existing WAL transfer. Enforce decisions before visibility, fresh snapshots, replay and promotion in core. |

This deployment uses a monitor in addition to the data servers. A primary, one standby and a monitor do not give three WAL copies.
The [pgiraffe comparison](../../architecture/replication-reliability.md#7-agreed-research-scope) needs three data nodes.

**Sources:** Project documentation on the [monitor](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L55-L76), [keeper](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L116-L124) and [three data nodes](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture-multi-standby.rst#L44-L57); [extension feasibility](../../architecture/extension-feasibility.md).

## 2. Authority and fencing

**Project documentation.** Keepers report current state. The monitor combines reports with health checks and assigns goal states.
An unavailable monitor prevents a new automatic failover decision. Existing streaming replication can continue.
In the documented two-data-node partition, the primary checks the last contact with both the monitor and standby.
If both contacts expire, the keeper must stop PostgreSQL. An asymmetric partition can require the standby to disconnect first.

**Verified source.** The keeper [stops a running server in demotion states](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/keeper.c#L338-L350).
On the [stop-replication path](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L473-L502), it sets the transaction default to read-only before requesting promotion.
Thus local promotion and availability to clients using `target_session_attrs=read-write` are separate events.
This is a connection filter. It cannot certify authority or local publication for a later snapshot on an existing connection.
The examined paths do not establish a bound on self-fencing if the keeper stalls while PostgreSQL continues.

**Sources:** [State assignment](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L159-L170), [monitor outage](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L55-L60), [partition model](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/fault-tolerance.rst#L269-L288), [connection selection](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L179-L188), [fresh reads](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries).

## 3. Replication and candidate selection

**Durable copies.** With A primary, both standbys eligible and `number_sync_standbys=1`, a normal synchronous commit waits for B or C.
With `synchronous_commit=on`, that reply confirms remote flush. Losing both standbys blocks this wait.
With `number_sync_standbys=0`, the monitor can instead disable the wait when no healthy standby remains. Zero does not mean replication is always asynchronous.

**Client success and visibility.** PostgreSQL 18.0 allows a transaction to select `local` and succeed after local flush.
During a normal synchronous wait, the transaction still appears active. Cancellation can end that wait after local commit.
Once the backend leaves the active array, another transaction can see the change without confirmed remote durability.
Changing monitor policy alone cannot close either path.

**Membership.** The per-node replication flag controls participation in synchronous replication. Candidate priority controls promotion eligibility. Zero priority excludes a candidate.
The monitor can direct a preferred candidate to fetch missing WAL from a more advanced standby.
The [multi-standby failover check](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L5885-L5895) compares candidate reports with the configured count:

```c
	nac->sufficientQuorumCandidates =
		candidateList->quorumCandidateCount >= (ctx->formation->number_sync_standbys + 1);
```

With the setting at one, this check requires two quorum candidates. [When reports are insufficient](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L3557-L3586), `guard_data_loss` determines whether this check declines or allows further processing.
Passing it does not itself authorize promotion. The count concerns candidates, not durable acknowledgements for a particular transaction.
For pgiraffe, preserve the distinction between an eligible candidate and a voter. Verify configuration changes against both voter sets during a joint transition.

**Sources:** [Replication policy](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture-multi-standby.rst#L44-L57), [zero setting](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture-multi-standby.rst#L137-L155), [replication eligibility](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture-multi-standby.rst#L172-L184), [priority and catch-up](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture-multi-standby.rst#L197-L221), PostgreSQL [durability settings](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L3161-L3187), [wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557), [cancellation](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L311-L325), [publication](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2384-L2389), [joint membership](consensus-comparison.md#membership-and-joint-consensus).

## 4. Promotion, rejoin and failure test

The keeper [requests promotion and then publishes timeline history](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L1348-L1365).
The project documents ancestry checks when a replica returns. The [repair path](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L1075-L1087) falls back to a base backup if rewind fails.
Reuse that fallback. Publishing a timeline after promotion cannot reserve it before the fork. PostgreSQL [can still consume local and archive WAL after a promotion request](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3634-L3644).
Guard the exact history before promotion. Preserve recipient votes and branch evidence across repair.

**Proposed test.** Stop the monitor, then lose A. B and C may retain matching WAL, but the monitor cannot assign a new primary.
Repeat with the monitor online and A's keeper suspended. Check old sessions, the candidate's read-only interval and the first safe write.
Crash the winner before it publishes history. Test the next promotion and former-primary repair with the archive offline.

**Comparison.** [BiHA](biha.md#2-extension-and-core) documents a preloaded extension and patched server.
[Neon](neon.md#3-election-and-fencing) places election evidence with WAL keepers.
[PolarDB](polardb.md#6-replay-and-rejoin) checks committed progress during streaming recovery.
The monitor extension demonstrates coordination outside these data paths. It does not resolve [inherited WAL certification](../../architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal).

**Sources:** [Documented ancestry and repair](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L301-L319), [rejoin policy](../../decisions/former-primary-rejoin.md), [recovery boundaries](../../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin). The tests are proposals, not observed results.

## 5. Four architecture questions

1. **Raft log and WAL.** There is no Raft log or commit index. The monitor stores [keeper reports and assigned states](#2-authority-and-fencing). Its [candidate check](#3-replication-and-candidate-selection) uses WAL positions to control promotion. It does not certify individual commits or gate WAL delivery, local flush or standby replay. PostgreSQL still tracks separate [write, flush and replay positions](postgresql-synchronous-replication.md#2-which-copy-is-durable), and the monitor can change the synchronous `COMMIT` wait. The [wait exceptions](#3-replication-and-candidate-selection) can leave a locally applied suffix absent from the new primary. Promotion and rejoin follow [timeline ancestry and rewind or rebuild](#4-promotion-rejoin-and-failure-test); they do not trim data to a monitor commit index.

2. **Client operation after primary change.** The monitor [checks health and accepts keeper reports](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L208-L236). It assigns roles; keepers stop or promote PostgreSQL. The project [documents multi-host libpq with `target_session_attrs=read-write`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L175-L205). A promoted server may still [reject the read-write connection filter](#2-authority-and-fencing) during the role transition. Each existing connection stays with its original backend until it breaks or the client closes it. The application or pool reconnects; the old backend's open transaction rolls back on exit and its session state does not move. See the [client retry contract](postgresql-synchronous-replication.md#client-retry-contract) for lost `COMMIT` replies.

3. **Initial state and catch-up.** The monitor registers an empty secondary as [`WAIT_STANDBY`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_postgres.rst#L77-L89). The primary's keeper prepares access and a replication slot. The receiving keeper [streams the base backup and WAL from its upstream to a temporary directory](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/common/pgctl.c#L1320-L1340). It uses `--slot` when an upstream slot is configured. It [installs the directory after a successful copy](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/common/pgctl.c#L1385-L1411) and [sets standby recovery configuration](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/primary_standby.c#L1282-L1298).

   PostgreSQL [starts recovery at the backup checkpoint's redo LSN and uses retained WAL](postgresql-synchronous-replication.md#5-four-architecture-questions). The monitor [requires health, matching timeline IDs and lag within a threshold](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L2956-L2968) before assigning `SECONDARY`. That does not certify equal LSNs. During failover, the [preferred candidate can fetch WAL from a more advanced standby](#3-replication-and-candidate-selection). This differs from [rewind or a new backup on the repair path](#4-promotion-rejoin-and-failure-test). Neither path can skip a WAL gap. These sources do not show automatic reseeding for every streaming gap.

4. **Live membership.** The monitor registers and drops data nodes while the cluster runs. With an established primary, a quorum-enabled join [assigns `CATCHINGUP` and `APPLY_SETTINGS` together](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L2929-L2954). Registration of a second quorum standby can [raise `number_sync_standbys` from zero to one](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L237-L271). The monitor flag, the primary's applied standby list, and a reply for a WAL position are separate. [Candidate priority zero excludes promotion](#3-replication-and-candidate-selection). No data node gains an election vote.

   Normal removal assigns `DROPPED`. The [keeper stops PostgreSQL](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L1762-L1779) before reporting completion. The monitor can [lower the configured synchronous standby count](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L1276-L1304) and [tell the primary to apply the new list](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L1325-L1359). A failed keeper can leave a drop pending. A [repeat request](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L1234-L1266) removes a node already reporting `DROPPED` and leaves a pending drop alone.

   Normal removal of a write-capable node [assigns `REPORT_LSN` to surviving non-maintenance standbys](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L2248-L2258). A [planned switchover](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_perform_switchover.rst#L21-L35) can move writes before removal. For a [lost host](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_drop_node.rst#L35-L45), [`--force` deletes the monitor record and returns early](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L1247-L1259). That call does not dispatch `REPORT_LSN`, adjust the count, wait for the keeper or fence the host. There is no joint quorum or guarantee of uninterrupted writes during removal.
