# BiHA administration experience

English | [Русский](admin-experience.ru.md)

BiHA integrates server patches, the extension and the worker in Enterprise. There is no separate consensus service to install. Operators still configure each node, select replication and voting policy, and handle some repair and upgrade steps.

## 1. Set up an operational cluster

1. Install compatible Enterprise packages on each host. Check the client, physical replication and BiHA control paths. Synchronize node clocks. Configure the service role authentication.
2. Run `bihactl cluster init` on the first host. Set the election and write-admission thresholds. Choose asynchronous or synchronous replication. The tool creates the extension, service objects and managed configuration. Start the server.
3. Use `bihactl node add` and `pg_ctl start` on each follower in turn. Check the new node state, timeline and replay progress before adding another follower. Read back the live synchronous set and voter configuration.
4. Configure the client route. Optional `proxima` can be enabled at init. Enabling it in an existing cluster requires documented restarts of the non-referee nodes. Check access to P2L and the proxy peer port.

**Sources:** [Vendor setup prerequisites](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-A-BIHA-CLUSTER-PREREQUISITES-AND-CONSIDERATIONS), [`bihactl cluster init`](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-CLUSTER-INIT), [management of proxima](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-MANAGING-PROXIMA), [initial state and catch-up](architecture-analysis.md#3-initial-state-and-catch-up).

## 2. Operate and maintain

Check `biha.status_v`, `biha.config()` and `biha.monitoring()` from more than one node. Read `biha.get_ssn()` and compare actual `pg_stat_replication` streaming and progress fields. Compare a reported term, the role, database consistency and write admission separately. Check slot disk use and retention. A standby's flush LSN without matching timeline evidence does not establish which history it has.

Plan changes to thresholds and the synchronous set during [membership operations](architecture-analysis.md#4-live-membership). Service mode suspends elections while WAL receipt continues. Cluster-wide settings can require coordinated restarts. The vendor's minor upgrade path to 18.6 upgrades a follower, switches leadership to it, upgrades the rest, switches back and updates the extension. The plain referee must be replaced rather than updated in place. Major upgrade procedures differ by source version.

**Sources:** [Original observation queries](../../biha.md#observation-queries), [service mode](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-SERVICE-MODE), [minor upgrade](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-MINOR-UPGRADE), [upgrade and migration](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-MIGRATION).

## 3. Diagnose and recover

- **Cannot elect or write:** Compare missing heartbeats, slot progress, effective voting flags, `nquorum`, `minnodes` and `ANY` separately. Use the `BCP`, `NC`, `PGC` and `BC` log tags for control transport, decisions, PostgreSQL transitions and configuration exchange. Check the proxy independently.
- **Divergent former primary:** Capture the timeline, WAL and `biha.error_details()`. Check the trim or rewind state. Rewind with the Enterprise `--biha` option when appropriate; automatic rewind is off by default. If required WAL is unavailable or repair fails, make a fresh copy from a trusted leader. Confirm history and catch-up before restoring client access.
- **Backup restore:** Keep the new copy isolated from production membership while restoring. Remove the documented BiHA startup configuration before starting the separate restored instance. Rejoin only through the documented physical standby and conversion sequence. Compare the recovered timeline and avoid duplicate live node identity.

**Manual work:** The package reduces separately managed components. Operators must still choose topology and durability policy, schedule role changes, and decide whether to rewind or copy again. No setup duration, failover duration or hands-on recovery time was measured.

**Sources:** [Vendor log categories](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-LOGGING), [`NODE_ERROR` recovery](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RESTORING-NODE-IN-NODE-ERROR), [original study: repair and restore](../../biha.md#6-repair-and-restore).
