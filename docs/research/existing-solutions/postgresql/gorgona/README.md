# psqlmaster/gorgona


[Deep architecture and executable analysis](architecture-analysis.md).

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd`](https://github.com/psqlmaster/gorgona/tree/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/psqlmaster--gorgona`. No upstream files changed.

**Update 2026-12-18:** Traced timed candidate/leader conflict handling, startup gates and verified-promotion publication. Actual demote_node with mocked systemctl exit1 still sets STANDBY/fenced=True; no real service ran. Epoch files remain best-effort, with no replicated log/snapshot or exclusive durable votes. No distributed split brain reproduced.

## GFM is a real PG HA plugin, but not a demonstrated Raft implementation
The root project is a P2P scheduler, **but `plugins/gfm` contains a separate Python PostgreSQL failover manager**. Its protocol broadcasts candidate/leader/replication status with epochs; it does not implement a Raft replicated command log. Do not exclude the whole repository merely from its root description. [Plugin contract](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/readme.md#L1-L40).

Actual network-quorum check counts distinct TCP-reachable nodes (optionally recent mesh presence), not exclusive durable RequestVote grants or durable WAL holders. Election increments epoch, writes it, broadcasts candidacy and promotes if no superior candidate appears during its wait. [Quorum](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L329-L363), [election](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1300-L1337). Epoch persistence uses temp+replace without file/directory fsync; read failure returns zero and write error logs/continues. [Persistence](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L209-L224). These are custom-protocol semantics, not Figure 2 Raft election safety.

Fencing calls `systemctl stop` then marks local state fenced without checking the return code in that method. Rebuild uses native pg_rewind, escalating to basebackup on failure. [Fence](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L599-L608), [repair](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm_rebuild.sh#L269-L300). A concrete proof obligation is stop failure or asymmetric TCP reachability: counting reachable nodes alone does not establish one exclusive primary. No split brain was experimentally reproduced.

Architecture: mesh authority/epoch files + native physical PG WAL/replication. No data quorum commit/apply gate, complete Raft membership/snapshot protocol or SQL ReadIndex/deduplication established. Witness reachability counts do not imply WAL replicas. Q4/Q8–Q10/Q13–Q17: relevant **custom HA analogue**, not a standard Raft-for-PG engine. Focused plugin-source review, the isolated mocked stop check ran, with no privileged scripts/systemd/DB services. Remaining: distributed message/timing, sync-data eligibility, successful physical stop, power-loss durability and driver outcomes. Root-only classification would miss this plugin.

## Source/license boundary

- `psqlmaster/gorgona`: public source; license evidence: [license.txt (BSD-style)](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/license.txt).
