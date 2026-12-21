# Deployment and administration experience

English | [Русский](admin-experience.ru.md)

**Purpose.** Examine the dirac/pg-raft administrator's path across the cluster lifecycle: installation, initial configuration, operation, maintenance and failure recovery.

**Scope.** Dependencies and components, bootstrap and configuration, adding and removing nodes, diagnostics and role transitions, backup, recovery and upgrades. For each scenario, record manual actions, automation, the outcome, limitations and supporting sources.

**Assessment for PGiraffe.** How simple the solution is to deploy and maintain: mandatory components and settings, required knowledge, manual operations and recovery complexity. Identify advantages and disadvantages against our [product principles, §3](../../../../project-principles.md).

**Finding.** Dirac automates election, PostgreSQL promotion and routine backup. Operators still provide a common ordered server list, shared backup access and a separately managed proxy.

## 1. Set up and operate the cluster

1. Install PostgreSQL and `pg_raft_node` on each database host. FUSE capture uses unpatched PostgreSQL with a FUSE mount. Hook capture requires the patched build and `pg_raft_wal` preload module. The [capture comparison](project-overview.md#integration-with-the-postgresql-core) separates these dependencies. The [saved smoke runs](experiments/commit-barrier/README.md) used patched PG18.7 in all four modes, with the hooks inactive for FUSE.
2. Distribute the same ordered TOML server list and set each node ID, ports, PostgreSQL settings and backup store. Provide a filesystem directory that all nodes can reach. Run `pg_raft_initdb` once with an empty store; it verifies and publishes the first backup. Start each daemon with its configured ID, then start `pg_raft_proxy` for the application endpoint. See the [upstream setup instructions](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L108-L168), [bootstrap verification](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L57) and [backup creation](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L80-L108).
3. Check `leader_sync`, `follower_sync`, `wal_capture` and `commit_wait` against the intended guarantees. Both ledger sync flags default to `false`. [Configuration](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81). A running standby can create and verify backups automatically under the [backup policy](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1041). Operators still supply, monitor and protect the common store; [retention depends on the available backup and redo coordinates](architecture-analysis.md#initial-state).

## 2. Distinguish proxy health from SQL service

- `GET /health` checks that the HTTP handler responds. It returns 200 without checking the primary. `GET /primary` returns 503 when the tracker has no selected primary. [HTTP handlers](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/admin.cc#L162-L191).
- `GET /status.json` shows which nodes the proxy sees as connected, leader and serving. If a node status call succeeds, it reports `applied_idx`, `primary_flushed_lsn` and `standby_applied_lsn`. Compare each in its own coordinate system: a Raft apply index does not prove PostgreSQL replay. Status can omit these fields or return a node error. The calls are per node; treat the result as diagnostic samples, not a simultaneous quorum snapshot. [Status handler](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/admin.cc#L194-L207), [fields](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L389-L419).
- For SQL service, separately check a fresh connection through the main port and inspect the [promotion sequence](architecture-analysis.md#pg-role-transitions) when election succeeds but no primary serves. For backup recovery, inspect node logs and distinguish ledger installation from physical restore and PostgreSQL catch-up.

## 3. Recover and maintain membership

The daemon normally stops and restarts a former primary as a standby. If required redo WAL is missing or restart fails, it can restore a backup. Treat interrupted physical restore and former-primary page repair as separate open checks. [Recovery paths](architecture-analysis.md#restart-repair-and-snapshot-installation), [restore crash window](architecture-analysis.md#install-restart-and-physical-copy-details).

An intact-disk restart retains the node's term and vote. A replacement needs the same ID for the configured member, node configuration and backup access. Keeping the old instance offline prevents two live instances from using the ID, but cannot recover a vote lost with the disk. The [wiped-member test](experiments/lifecycle/README.md#checks-performed) verified catch-up and row count. It did not check vote continuity. **Safe voting after loss of term and vote state and reuse of the same ID is unverified.** See the [original study's backup and voting evidence](../../dirac-pg-raft.md#7-backup-and-compaction).

There is no verified rolling upgrade or live membership-change procedure for this revision. An unavailable member still counts in the fixed quorum denominator. [Fixed membership and leadership transfer](architecture-analysis.md#membership). The operational cost above a single server is coordinating the node configuration, proxy and store as well as PostgreSQL. [User experience](user-experience.md) describes the client impact.
