# Patroni: administrator experience

English | [Русский](admin-experience.ru.md)

Operate PostgreSQL and its Patroni agent on each data node. The deprecated built-in DCS adds [voter configuration](#1-install-and-configure) and [separate diagnosis](#2-operate-and-diagnose). PostgreSQL and DCS state have [different recovery procedures](#3-recover-and-rejoin).

## 1. Install and configure

1. Install stock PostgreSQL tools, Patroni and its Raft dependencies. The [package extra](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/setup.py#L26-L32) supplies PySyncObj and `cryptography`; record the exact selected versions.
2. Set the cluster scope and unique member names. Configure PostgreSQL storage, connection addresses, replication credentials and Patroni REST endpoints. Provision a backup and WAL retention strategy. See [physical bootstrap](architecture-analysis.md#3-bootstrap-catch-up-and-rejoin).
3. Configure `raft.self_addr`, routable `partner_addrs` and a persistent `raft.data_dir` per voter. Set `bind_addr` when it differs from the advertised address. A node without `self_addr` does not vote. For a third control voter without PostgreSQL, run `patroni_raft_controller`.
4. Choose asynchronous, synchronous or quorum policy. Set strict mode, lag limits and timeline checks to match data-loss and availability goals. If clients need one write endpoint, configure a route to `/primary`. Decide whether watchdog activation is required and verify the host device and timing.

**Sources:** [Raft configuration and witness FAQ](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L205-L247), [PostgreSQL environment settings](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/ENVIRONMENT.rst#L157-L169), [original fencing study](../../patroni.md#2-authority-and-fencing).

## 2. Operate and diagnose

- Check DCS voter reachability and leader via `syncobj_admin -conn host:port -status`. Compare this with the Patroni lock holder and actual PostgreSQL role.
- For stalled COMMIT, compare `/sync`, configured and active `synchronous_standby_names`, and `pg_stat_replication` write, flush and replay LSNs. Check whether a client is waiting on SyncRep. A healthy DCS quorum does not supply a WAL ACK.
- For unplanned demotion, check DCS command deadlines, failed lock renewals, watchdog and failsafe state. Raft election and connection timers require restart. Increasing them does not extend Patroni's `retry_timeout`; review `loop_wait + 2 * retry_timeout <= ttl`.
- Treat planned PostgreSQL switchover and DCS voter changes as separate operations. Verify the voter list after a membership change and before the next change. The documented removal command addresses the control voter, not the database node.

**Sources:** [operator commands and timeout documentation](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L214-L247), [control membership evidence](architecture-analysis.md#4-live-membership), [native feedback](../../postgresql-synchronous-replication.md#2-which-copy-is-durable), [fencing and failsafe](../../patroni.md#2-authority-and-fencing).

## 3. Recover and rejoin

Check active writer authority and verify that the former primary cannot serve writes. Check timeline and WAL coverage before rewind. Rebuild a replica from a valid backup when rewind cannot work. Reinitialization removes the replica's data directory. Verify recovery state, timeline, streaming progress, and later admission to the sync or promotion set. A recovering DCS node uses control peers or its journal and dump; that recovery cannot replace a database backup.

**Manual effort.** The co-located DCS removes a separate store service from data hosts but adds a dependency, port and persistence directory per voter. A witness, watchdog and stable SQL endpoint may add operational components. Verify backups, fence and route separately during recovery. A safe migration from this deprecated backend and an exact component count depend on deployment; neither was measured here.

**Sources:** [original promotion and repair trace](../../patroni.md#4-promotion-recovery-and-failure-test), [reinitialize API](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L812-L819), [control and PG bootstrap](architecture-analysis.md#3-bootstrap-catch-up-and-rejoin).
