# pg_auto_failover: administrator experience

English | [Русский](admin-experience.ru.md)

Deployment adds [one monitor and one keeper per data host](#1-deploy-and-configure). The monitor tracks [role convergence and settings](#2-operate-and-diagnose). A lost monitor or disputed timeline can require [manual recovery](#3-recover-and-upgrade).

## 1. Deploy and configure

For three data nodes, provision four PostgreSQL instances: monitor M and data servers A, B and C. Install the monitor extension on M and `pg_autoctl` where it manages each instance. Run `pg_autoctl create monitor`, then `pg_autoctl create postgres` with that monitor's URI on A, B and C. Start the managed services. Configure stable advertised names and ports, authentication, TLS trust and network access for clients, monitor/keeper traffic and streaming replication. The create commands can initialize empty instances or register supported existing data.

Set promotion priorities and ACK eligibility separately. With two eligible standbys, set and verify `number_sync_standbys=1` if ordinary commits must wait for one of them. Confirm `SHOW synchronous_standby_names`, the transaction's `synchronous_commit` and both standbys' `pg_stat_replication` rows. Publish a multi-host DSN to applications. Retain backups and enough WAL for repair. The monitor is an additional service and control dependency; it cannot replace a data backup.

**Sources:** [Monitor create options](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_monitor.rst#L11-L30), [data-node options and initialization](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_postgres.rst#L39-L89), [policy semantics](architecture-analysis.md#5-replication-modes-and-acknowledgements).

## 2. Operate and diagnose

- Use `pg_autoctl show state` to compare reported and assigned roles, health, TLI and LSN. A role discrepancy can mean a keeper has not received or completed the change. It does not prove a running backend's read-write state.
- Use `pg_autoctl show events` for the monitor's transition history. Match it against keeper and PostgreSQL logs, role checks and `pg_stat_replication` write/flush/replay columns. For a stalled COMMIT, check the data primary's effective setting and backend wait event.
- Use `pg_autoctl perform switchover` for a planned role change. The CLI's 60 s wait limit does not stop monitor orchestration. Before restarting the command or removing a node, check convergence. Verify the new read-write connection from the client network.
- Use normal drop when the keeper is reachable. A loss of connectivity can leave `DROPPED` pending. For a lost host, verify fencing and check the remaining ACK policy before using forced registry removal. [Membership trace](architecture-analysis.md#4-live-membership).

**Sources:** [State fields](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_show_state.rst#L119-L153), [event history](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_show_events.rst#L9-L21), [switchover timeout](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_perform_switchover.rst#L21-L35).

## 3. Recover and upgrade

**Former data primary.** Verify that it cannot accept clients as a writer before rejoin. Follow rewind or fresh base backup, then verify the target history and replica catch-up. The [operator guide](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/operations.rst#L457-L494) describes a two-node ambiguity: a standby's out-of-band fork can look like a legitimate promotion. In a disputed case, confirm the intended lineage from other evidence before an explicit `pg_autoctl accept timeline`. The guide describes subsequent automatic repair; the dossier does not validate its timing.

**Lost monitor.** The documented replacement sequence fences the old monitor, disables it on each data node with the current primary last, creates a new monitor, and registers the current primary first. Then register the standbys. This requires operator authority and per-node work. It does not elect a controller from surviving data nodes.

**Upgrade.** The documented pg_auto_failover package flow updates packages across hosts and restarts the monitor for its extension upgrade. Confirm keeper compatibility and converged states after the update. A PostgreSQL major upgrade is a separate procedure; it was not assessed here.

**Sources:** [Original rewind and rebuild path](../../pg-auto-failover.md#4-promotion-rejoin-and-failure-test), [monitor replacement sequence](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/operations.rst#L573-L610), [package and extension upgrade](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/operations.rst#L144-L174).
