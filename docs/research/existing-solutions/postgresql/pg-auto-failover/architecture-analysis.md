# pg_auto_failover: architecture analysis

English | [Русский](architecture-analysis.ru.md)

The [monitor](#6-log-unit-producer-and-apply) manages role metadata. PostgreSQL owns [physical WAL and its progress](#1-wal-and-progress-boundaries), [commit waits](#5-replication-modes-and-acknowledgements), and [initial recovery](#3-initial-state-and-catch-up). Keepers coordinate [live configuration](#4-live-membership) and [role changes](#2-client-failover). This baseline has no Raft state machine, commit index or replica votes. See the [component diagram](architecture-overview.md#1-components-and-paths).

## 1. WAL and progress boundaries

**Verified source.** The keeper samples local PostgreSQL. The [metadata query](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/common/pgsql.c#L2765-L2772) selects:

```c
		" case when pg_is_in_recovery()"
		" then coalesce(pg_last_wal_receive_lsn(), pg_last_wal_replay_lsn())"
		" else pg_current_wal_flush_lsn()"
		" end as current_lsn,"
```

In PostgreSQL, the receive function returns the last location received and synced to disk by streaming, or NULL before streaming starts. The fallback can represent archive/local replay. The report is one sampled LSN, not three separate standby positions. The [keeper publishes it with its role and TLI](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/keeper.c#L1660-L1673). The [walreceiver status message](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L1127-L1138) separately carries write, flush and replay progress for `SyncRep`.

| Shared boundary | Baseline equivalent and limit |
| --- | --- |
| Received / log head | PostgreSQL has local insert, write and flush coordinates; the receiving PostgreSQL has write, flush and replay coordinates. A monitor LSN sample is not a Raft log head. |
| Raft commit barrier | Absent. Native `SyncRep` can hold a backend at COMMIT for selected WAL feedback. Monitor decisions do not gate WAL send, local flush or standby redo transaction by transaction. |
| Raft apply barrier | Absent. Standby replay advances independently. In the promotion path with a populated `targetLSN`, the keeper [checks replay again even after an earlier catch-up](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/primary_standby.c#L1755-L1803). The [predicate compares that target to `pg_last_wal_replay_lsn()`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/common/pgsql.c#L3120-L3135). This is a promotion guard, not a publication barrier. |

**Durability and visibility.** Native commit records can reach local disk before remote acknowledgement. The backend normally remains active during a synchronous wait; cancellation can end that wait after local commit. `synchronous_commit=local` skips the remote wait. Another backend can then see a locally committed transaction whose WAL the new primary lacks. These are native PostgreSQL [wait and publication limits](../../postgresql-synchronous-replication.md#3-when-can-a-wait-end).

**Divergence and recovery.** The keeper [publishes history after successful promotion](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L1348-L1365). This publication does not reserve the timeline before the fork. The [former-primary repair path](../../pg-auto-failover.md#4-promotion-rejoin-and-failure-test) uses `pg_rewind` and falls back to `pg_basebackup` if rewind fails. One ancestry path [checks for a local LSN ahead of upstream even when TLI matches](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/primary_standby.c#L2551-L2571) and [tries rewind on that condition](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/primary_standby.c#L2594-L2614). Equal TLI and an LSN comparison do not prove equal WAL bytes. Repair follows the chosen PostgreSQL history, without trimming to a monitor commit index. The sources do not prove recovery for every WAL gap, same-number fork or interruption during repair.

**Sources:** pinned keeper, promotion and walreceiver code above; [PostgreSQL 18 administrative functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-RECOVERY-INFO-TABLE); [original progress analysis](../../pg-auto-failover.md#5-four-architecture-questions).

## 2. Client failover

**Documented behavior.** The monitor checks health and accepts keeper reports. Keepers stop or promote the local server. If the monitor is down, a new automatic decision cannot be made even if streaming carries on. In the documented pair partition, the primary keeper uses loss of contact with both the monitor and standby. In the asymmetric case, the standby disconnects first. These time and contact assumptions require a functioning keeper. They do not prove an old backend stops if its keeper stalls.

**Verified source.** The [stop-replication transition](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L473-L502) sets `default_transaction_read_only` before promotion. It can therefore finish physical recovery before ordinary `target_session_attrs=read-write` connections accept it. This default is not an ongoing fencing proof. A direct connection using a different policy does not get the same client-side filter.

**Consequence.** The client or pool starts another connection. An existing backend and its transaction or session do not move. A lost reply can leave unknown transaction status. See [specific SQL and retry effects](user-experience.md#2-sql-sessions-and-unknown-outcomes).

**Sources:** [Original authority and fencing evidence](../../pg-auto-failover.md#2-authority-and-fencing), [documented client selection and failover](../../pg-auto-failover.md#5-four-architecture-questions).

## 3. Initial state and catch-up

**Verified in the original study.** The monitor registers an empty secondary as `WAIT_STANDBY`. The primary keeper prepares authentication and a slot. The receiving keeper streams a physical image and associated WAL via `pg_basebackup` into a temporary directory, using the slot when configured. It installs the directory after a successful copy and writes recovery configuration. Native recovery starts from the backup checkpoint's redo LSN and consumes continuous WAL on the chosen history. A slot helps retain WAL; it cannot supply an already missing range.

The monitor's [secondary transition](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L2956-L2968) checks health, matching TLI and a WAL-lag threshold. That threshold allows lag. The transport can also fetch WAL temporarily from a more advanced standby during candidate catch-up. This does not constitute a Raft snapshot or a vote-admission protocol. An interrupted install, restart or retention failure still needs validation. See [bootstrap experiment](experiments.md#3-bootstrap-and-membership).

**Sources:** [Original backup trace and source ranges](../../pg-auto-failover.md#5-four-architecture-questions), [native backup/recovery baseline](../../postgresql-synchronous-replication.md#5-four-architecture-questions), [candidate catch-up](../../pg-auto-failover.md#3-replication-and-candidate-selection).

## 4. Live membership

**Verified source.** With an established primary, a join with `replicationquorum=true` can set `CATCHINGUP` on the new node and `APPLY_SETTINGS` on the primary in the [same monitor decision](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L2929-L2954). Adding the second quorum-enabled standby can raise the count from zero to one. The registry flag, primary's effective setting and a standby ACK for a given LSN are distinct. `candidatepriority=0` excludes automatic selection. Neither flag is a voting right.

Normal removal requests `DROPPED`. The keeper [stops PostgreSQL before completing its local action](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L1762-L1779). The monitor may reduce `number_sync_standbys` and request a settings update on the primary. If a keeper is lost, the transition can stay pending. [A retry can finalize a reported drop; a force request deletes and returns early](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L1234-L1266). The force branch does not stop the host or execute the later settings and promotion steps. Normal removal of the writer can request `REPORT_LSN` from surviving standbys; planned switchover first is a separate operator path.

**Limit.** No overlapping Raft voter configurations exist. There is no evidence that a half-completed policy transition preserves the same availability or acknowledgement rule across failures. Check settings on the data server as well as the monitor.

**Sources:** [Original membership trace with registration, reconfiguration, removal and switchover ranges](../../pg-auto-failover.md#5-four-architecture-questions).

## 5. Replication modes and acknowledgements

**Verified transport and wait.** PostgreSQL sends physical WAL between hosts. `SyncRep` governs which replies release an ordinary synchronous COMMIT: `remote_write` waits for standby OS write, `on` for standby flush, `remote_apply` for replay. `local` waits for local flush and `off` does not wait for local flush on ordinary asynchronous commits. No custom WAL transport or consensus wait supplies these ACKs. See the [native durability comparison](../../postgresql-synchronous-replication.md#2-which-copy-is-durable).

| Mode | Effective policy and consequence |
| --- | --- |
| `SINGLE` | Empty `synchronous_standby_names`; no remote wait. |
| Two data nodes, count zero | The [pinned code](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L2593-L2637) returns a named `ANY 1` for the one quorum-enabled standby with goal `SECONDARY`. Otherwise it returns the empty string. |
| Multiple standbys, positive count | The [general settings branch](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L2644-L2686) builds `ANY N` from the eligible list when nonempty and the primary is not in `WAIT_PRIMARY`. For A with B and C both eligible and applied `ANY 1`, loss of both replies blocks ordinary synchronous commits while the setting remains effective. |
| Multiple standbys, count zero | The same branch substitutes `1` for `0` with a nonempty eligible list outside `WAIT_PRIMARY`. It can return empty and permit primary-only commits. The [documentation](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture-multi-standby.rst#L132-L155) describes `*`/empty. The pin can emit a named `ANY 1`; measure the live setting. |

The [keeper fetches and applies the monitor's setting](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L703-L723). The formation's configured count is not evidence that the primary already applied it. During multi-standby failover a [candidate gate counts reported quorum candidates against `number_sync_standbys + 1`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L5885-L5895). With insufficient reports, [`guard_data_loss` controls whether this gate declines or continues](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/group_state_machine.c#L3557-L3586). This gate alone proves neither permission to promote nor the presence of a specific acknowledged transaction.

**Separate logical path.** On PostgreSQL 17+, the keeper [enables `sync_replication_slots`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/primary_standby.c#L94-L106) and [applies `synchronized_standby_slots`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/fsm_transition.c#L725-L744). The monitor [builds the slot policy around promotion candidates reported as `SECONDARY`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L2705-L2717), a different set from the synchronous ACK list. These help external CDC use failover-enabled slots. They do not turn the inter-node stream into logical replication. Consumer continuity was not tested.

**Sources:** pinned settings, keeper and failover code above; [original quorum and priority study](../../pg-auto-failover.md#3-replication-and-candidate-selection).

## 6. Log unit, producer and apply

**Data unit.** PostgreSQL generates physical WAL as data changes occur. A [physical walsender](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3279-L3324) sends a bounded `w` message: start LSN, current sendable WAL end, send timestamp and raw WAL bytes. The message carries a byte range. Page-aligned cuts need not follow WAL record boundaries; messages do not correspond to SQL statements or transaction boundaries. The [walreceiver decodes the header and writes the payload](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L829-L851). PostgreSQL recovery separately replays complete WAL records. It does not re-execute client SQL. The same producer/receiver protocol applies to cascading WAL fetch during catch-up.

**Control unit.** The monitor stores [node rows](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/pgautofailover.sql#L101-L125) with reported and goal states, TLI, LSN, health and eligibility settings. It also stores [event rows](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/pgautofailover.sql#L193-L210) for state changes and [timeline ancestry and explicit lineage choices](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/pgautofailover.sql#L241-L269). The extension [records keeper reports and runs the group state machine before returning the goal](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/monitor/node_active_protocol.c#L541-L584). The keeper then acts on PG and reports again. The monitor has its own PostgreSQL WAL for its database; monitor events and TLI/LSN reports are control metadata, not copies of application WAL or replicated verdicts. There is no Raft entry to apply.

**Sources:** pinned physical protocol and monitor schema/dispatch code above; [original authority and fencing study](../../pg-auto-failover.md#2-authority-and-fencing).
