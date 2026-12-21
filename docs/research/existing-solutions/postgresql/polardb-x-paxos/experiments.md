# PolarDB X-Paxos: experiments

English | [Русский](experiments.ru.md)

The [prior review](#1-prior-results) is source evidence. The proposed checks cover [commit and reads](#3-commit-visibility-and-replacement), [vote metadata](#4-term-and-vote-persistence), [rejoin](#5-rejoin-with-a-wal-gap) and [membership](#6-learner-and-membership-timeout). None of these experiments ran for this dossier.

## 1. Prior results

No cluster, patched server build, failover or power-loss test was recorded in the prior recheck. The normal follower flush check and absence of an explicit term/vote metadata sync are source findings. The [original three-node failure example](../../polardb.md#7-three-node-failure-example) is a derived schedule. It contains no observations or performance data.

**Sources:** [Prior validation record](architecture-analysis.md#validation-and-incomplete-coverage), [original study's proposed tests](../../polardb.md#8-what-to-test-in-upstream-postgresql).

## 2. Common configuration

Use the patched server and bundled libpq at `92b47e57851bb29b58d3b5afb6c44751588122be`. Use three data voters A, B and C on separate VMs with local disks. Put each client and consensus connection on routes that a test controller can stop independently. Use SQL port `15432` and consensus port `25432` on each VM. Configure `polar_enable_dma=on`, `polar_enable_dma_logger=off`, `polar_dma_port_deviation=10000`, `polar_dma_election_timeout=5000`, `polar_dma_config_change_timeout=60000`, `fsync=on`, `full_page_writes=on`, `synchronous_commit=on` and `synchronous_standby_names=''`. Use the default synchronous X-Paxos library mode, no forced voter, and no delayed election. Initialize B and C from A's base image and configure replication authentication. Keep the physical stream and X-Paxos channels observable.

Confirm these effective settings and the three data-voter roles before each run. Install `polar_monitor`. Create `ha_probe(id bigint PRIMARY KEY)` and commit `id=1` on A. Wait for A, B and C to report the same committed LSN and timeline, and for B and C to replay the row. Capture a clean image for repeated runs. Log voter IDs, terms, indexes, WAL receive/flush/replay and consensus LSNs, client messages and fault times. Sample the [diagnostic views](admin-experience.md#2-diagnose) on reachable nodes.

**Setup limit:** this is a test configuration. The public sample and source traces do not establish a complete standalone installation procedure. If setup cannot establish exactly three eligible data voters, record the setup result and stop that run.

## 3. Commit, visibility and replacement

**Hypothesis:** an ordinary synchronous commit cannot publish or acknowledge beyond quorum. The async SQL branch may return earlier. Neither result proves fresh-read authority.

1. Keep A's client route open. Stop A's consensus and WAL links to B and C. Keep B and C connected. On A, insert `id=2` and send COMMIT. Use a second session to query `id=2` in fresh `READ COMMITTED` transactions. Record whether A accepted the WAL write before it demoted. If A demotes before the write reaches the barrier, repeat; that run does not exercise the barrier.
2. Record A's local flush and committed WAL positions. Record reply, row visibility and connection status separately. After a successful write of `id=3` on the new primary, request a fresh read of that row from A before old-backend exit if the window permits. Record election time and first successful write separately.
3. Use a fresh clone of the clean image and repeat with only the writer's session set to `synchronous_commit=off`. In a separate connected run, drop the COMMIT reply at a test proxy after the server sends it. Reconnect with the bundled libpq host list and resolve the operation by its row key.

**Success and failure:** `id=1` survives. In the sync run, A does not acknowledge or expose `id=2` to another session while beyond quorum. Either observation is a barrier failure. The async run checks acknowledgement and visibility independently. A successful old-primary read that cannot see the already published `id=3` fails the separate fresh-read criterion. A dropped reply must leave a distinguishable unknown client outcome even if the row is present.

**Recovery and limits:** fence A from clients; heal the links and wait for accepted history and replay before testing it again. Restore the clean image between modes. The result applies to ordinary XID commits and this build. Prepared transactions, cancellation and fixed snapshots need separate runs.

**Sources:** [SQL paths](../../polardb.md#3-sql-visibility-and-page-writes), [three-node failure example](../../polardb.md#7-three-node-failure-example), [client outcome](user-experience.md#3-lost-commit-reply).

## 4. Term and vote persistence

**Hypothesis:** a vote response can precede stable storage of the term and vote on the ordinary filesystem path.

1. Keep the common three-voter configuration. Give B an ext4 filesystem with default mount options on a test disk that models loss of unflushed writes. Capture B's durable disk state and metadata before the election. Trigger a normal election and trace B's metadata open, write and close operations and the vote response.
2. Cut B's VM power after the granted response and before the test disk persists the metadata write. Restart B on the surviving durable image. Compare the recorded term and vote with the response. Check whether B can serve as a voter or stops on metadata validation.
3. Repeat with a process kill and a clean shutdown as controls. Record the storage settings, cut point and which writes the disk model preserved.

**Success and failure:** the durable-vote criterion requires B to retain its term and vote across the power cut. An older valid value is a persistence failure. A CRC error and refused startup are an availability failure; they are not evidence of vote reuse. If the disk model cannot identify preserved writes, the result is inconclusive.

**Recovery and limits:** keep B out of service until it is rebuilt from the clean test image. A process kill does not model host power loss. Results do not transfer to filesystems or disks with stronger persistence contracts.

**Sources:** [Metadata flush trace](architecture-analysis.md#new-finding-metadata-flush-is-not-durable-sync), [source-derived crash window](architecture-analysis.md#crash-recovery-and-serving-limits).

## 5. Rejoin with a WAL gap

**Hypothesis:** a returning node can discard a divergent log suffix, but rejoin still depends on a valid base and retained WAL.

1. Use the common configuration with the archive settings below. Set `WAL_ARCHIVE` in each server's environment to a separate writable test directory. Set `WAL_RESTORE` in A's recovery environment to the readable archive fixture for the trial. Put `restore_command` in A's recovery configuration. Check that the new primary archives a completed segment. Keep A fenced from SQL clients after replacement.

   ```text
   archive_mode = on
   archive_command = 'cp "%p" "$WAL_ARCHIVE/%f.tmp" && mv "$WAL_ARCHIVE/%f.tmp" "$WAL_ARCHIVE/%f"'
   restore_command = 'cp "$WAL_RESTORE/%f" "%p"'
   ```

2. Save A's isolated disk state during the synchronous scenario in [experiment 3](#3-commit-visibility-and-replacement). On the new primary, force a WAL segment switch and run a checkpoint. Identify the segment A needs from its recovery request; record the exact filename, timeline and requested LSN. Confirm the completed file is in the accepted primary's archive. Confirm that file is absent from A's local WAL and unavailable from all configured streaming sources. If slot retention prevents a gap, record that protection. A run without a confirmed gap does not exercise this experiment.
3. Use identical copies of A's saved state for both trials. Give the positive trial a copy of the accepted primary's archive. Give the negative trial the same archive copy without the required segment. Keep all other files and settings the same. In the positive trial, require A's `restored log file` message to name that exact segment. In the negative trial, record A's request for the same file and the failed restore. Record the attach LSN and timeline, agreement and replay positions, suffix handling, and receiver or restore errors.
4. After replay on the selected history, check that A has `id=1` and `id=3` and lacks `id=2`. Check A's recovery state while it lacks the required segment. Keep A fenced from application traffic in both trials.

**Success and failure:** the positive trial must restore the exact segment and rejoin without losing committed rows. If no successful restore occurs, the paired trial is inconclusive; diagnose the archive path before interpreting the negative trial. In the negative trial, blocked recovery or a request for a base copy is acceptable. Readiness with missing committed history or a retained rejected row fails. Log progress alone does not count as repair.

**Recovery and limits:** restore access to the matching archive or replace A's data directory with a fresh base copy from the accepted primary. The three probe rows do not establish general repair of page changes, all forks or recovery targets.

**Sources:** [Replay and rejoin](../../polardb.md#6-replay-and-rejoin), [bootstrap and retention](architecture-analysis.md#3-initial-state-and-catch-up), [archiver command prerequisite](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/pgarch.c#L455-L465), [recovery command prerequisite](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlogarchive.c#L73-L81), [restore success log](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlogarchive.c#L255-L261).

## 6. Learner and membership timeout

**Hypothesis:** one expired administration request can leave membership work pending. Learner acknowledgement and SQL readiness can diverge.

1. Prepare D with its own base backup. Keep A, B and C as voters. Reload `polar_dma_config_change_timeout=5000` and `polar_dma_new_follower_threshold=20` on the running leader. Record D's local descriptor log head before registration, with its term. Keep D's two replication channels disconnected. Make synchronous commits on A until its descriptor log head is more than ten entries above D's recorded local head. Use this difference only as the starting lag.
2. Submit automatic add in a separate session. While D is disconnected, poll `polar_dma_cluster_status` on A for D's address and learner role. Record when learner registration becomes visible, the configuration entry status and the request outcome. Attribute the timeout to promotion only if D was registered as a learner before the request timed out. Use the server's `addFollower wait timeout` message to confirm which phase timed out. After the timeout, reconnect D. Observe its reported match index, role, election timer and replay position. Check membership before retrying the command.
3. In a separate run, start from the three-voter image, stop C and request its removal on the live pair. Test that the resulting two-voter set requires both. For planned leader removal, transfer leadership to a caught-up voter and confirm writable service there before requesting removal. Record term, old and new sets, commit index and first successful write.

**Success and failure:** no voter is counted before its configuration is effective. A timeout does not suffice as evidence of abort. The recorded set must match the quorum used for later commits. A removed offline member cannot be assumed fenced by a local transition it has not received. If promotion cannot be made to overlap the timeout, record that run as inconclusive.

**Recovery and limits:** keep one known working voter set; finish or inspect the pending change before another change. Rebuild and re-add any removed node through the learner path. This exercise cannot prove all interleavings of failure and configuration application.

**Sources:** [Configuration path and timing](../../polardb.md#5-membership), [timeout, startup scan and transfer](../../polardb.md#9-four-architecture-questions), [automatic add phases](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L854-L880), [match-index updates](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2157-L2166), [cluster view](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/polar_monitor/polar_monitor--1.1.sql#L26-L43), [compiled timeout definition](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/utils/misc/guc.c#L2316-L2324), [new follower setting](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/utils/misc/guc.c#L2380-L2386), [live assignment](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2568-L2573), [library setter](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_c.cc#L229-L232).
