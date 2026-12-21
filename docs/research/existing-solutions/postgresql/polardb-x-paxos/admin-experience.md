# PolarDB X-Paxos: administrator experience

English | [Русский](admin-experience.ru.md)

The patched database supervises its own consensus child. Administrators still [configure both network paths](#1-deploy-and-configure), [monitor separate progress positions](#2-diagnose) and [manage backup and repair](#3-recovery-and-manual-work).

## 1. Deploy and configure

1. Install the same patched server with its DMA library on each data node. Plan for separate PostgreSQL and consensus connections. `polar_dma_port_deviation` is added to the client port; the compiled default is `10000`.
2. Set `polar_enable_dma=on` and configure replication identity, reachability and PostgreSQL replication authentication. The [cluster tool's primary configuration](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L282-L301) adds DMA enablement and the replication user. It [initializes consensus metadata before starting the node](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L311-L321).
3. Bootstrap data followers from base backups and initialize their DMA state. Check WAL history, replay progress and membership separately. Plan backup storage and the writable endpoint. The referenced tool is an example of provisioning in this fork; its sample topology does not establish a supported standalone three-data-voter configuration.
4. Record effective values and whether changes require restart. The [sample](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/polar_dma.conf.sample#L33-L51) lists `10s` for the election timeout. The [compiled initializer](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/utils/misc/guc.c#L2283-L2290) sets `5000` ms and marks it as a postmaster parameter. Record the running value before comparing election tests.

For learner promotion, the `polar_dma_new_follower_threshold` reload hook calls a distinct X-Paxos setter. Its [GUC entry](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/utils/misc/guc.c#L2380-L2386) points to the `polar_dma_min_delay_index` backing variable. The [assignment hook](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2568-L2573) uses the new value when the consensus handle exists. Verify actual promotion behavior after reload; setting readback alone does not establish the library threshold.

**Sources:** [Consensus port setting](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/utils/misc/guc.c#L2198-L2205), [data-follower metadata initialization](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L891-L902), [original deployment and tool trace](../../polardb.md#9-four-architecture-questions).

## 2. Diagnose

The optional `polar_monitor` extension exposes these views in the pinned source:

| Observation | Evidence and use |
| --- | --- |
| `polar_dma_member_status` and `polar_dma_cluster_status` | Compare member roles, term, leader, local log head, commit index and peer match indexes. Check `force_sync` before attributing a stall to loss of a majority. |
| `polar_dma_consensus_status` | Compare the requested, flushed, appended and synced positions. Record timeline and term with LSNs. Inspect the wait queue. |
| PostgreSQL WAL and recovery status | Check physical receiver and replay progress with the native PostgreSQL status where applicable. A growing WAL flush position with a flat consensus position points to the gap between the streams. Replay below the consensus position indicates a different stage. |
| `polar_dma_log_status` and `polar_dma_meta_status` | Compare local log and metadata progress. A flush statistic or saved index does not prove a disk sync of term and vote. |

Correlate these samples with demotion and startup logs. Treat SQL probe failure during a crash or promotion as a missing observation. Record when the replacement first accepts a write. It can become SQL-ready after the election result.

**Sources:** [Member and cluster view definitions](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/polar_monitor/polar_monitor--1.1.sql#L9-L43), [consensus view](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/polar_monitor/polar_monitor--1.1.sql#L62-L84), [log and metadata views](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/polar_monitor/polar_monitor--1.1.sql#L86-L121), [replay and promotion evidence](architecture-analysis.md#1-consensus-and-wal).

## 3. Recovery and manual work

After failover, establish the accepted history and keep the former primary out of the writable client endpoint. The fork can reset the divergent WAL suffix. If the required WAL is unavailable or physical page compatibility is uncertain, an operator needs a valid backup or a new base copy before admission. Do not treat log truncation as a general data repair method.

For a planned removal, transfer leadership before removing the old primary. Check the actual voter set after any timeout. After adding a learner, check both descriptor progress and PostgreSQL recovery readiness before expecting it to replace a primary. No checked source establishes a complete unattended recovery procedure across storage loss, interrupted restore and a membership change.

Integrated consensus reduces independent services. The remaining work includes matching packages, network and authentication configuration, backup retention, client endpoint management and checking repair readiness. Setup time, upgrade effort and rejoin time were not measured.

**Sources:** [Replay and rejoin](../../polardb.md#6-replay-and-rejoin), [bootstrap and membership](architecture-analysis.md#3-initial-state-and-catch-up), [live membership](architecture-analysis.md#4-live-membership), [pgiraffe administration goals](../../../../project-principles.md#3-another-significant-priority-simple-deployment-and-administration).
