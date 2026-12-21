# psqlmaster/gorgona: architecture analysis

Source `2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd`, review 2026-12-18.

## Real HA plugin and custom timing protocol

plugins/gfm is a Python daemon with a listener thread plus a five-second supervision loop. It has no replicated command log. CANDIDATE/LEADER_STATUS carry cluster/node/epoch/scalar LSN/send time; replication graph messages are observations. TCP quorum deduplicates addresses, excludes self and may count recent mesh presence when a PG port is down. Neither TCP reachability nor presence is an exclusive vote or durable data ACK. Witnesses participate in reachability but hold no PGDATA. [1](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L329-L363)

start_election requires network quorum once, advances epoch above local/seen values, persists it best-effort, broadcasts candidacy and sleeps ten seconds. A recent leader pulse aborts; otherwise a still-candidate promotes. The listener ranks same-epoch candidates by LSN/name; a higher-epoch rival candidate may be noted while continuing the local election. Competing LEADER_STATUS resolves higher epoch first, then LSN/name, demoting/rebuilding the loser. This is conflict resolution after observed leadership, not a stable vote-grant quorum protocol. No timeline ancestry accompanies scalar LSN comparison. [2](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1300-L1337)[3](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L947-L1031)

Promotion verifies pg_is_in_recovery is false before publishing LEADER. If PG is down it removes standby.signal/recovery settings, starts the service and waits; it rechecks candidate role after waiting so a listener's role change is not overwritten. If a primary is isolated, the main loop calls demote_node. That method calls systemctl stop without inspecting its return code, then sets STANDBY/fenced=True. Executed the actual method on an uninitialized test object with subprocess.run mocked to return1: it still reports STANDBY/fenced=True. No service or PG ran; this reproduces the local acknowledgement semantics, not an actual split brain. [4](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L512-L608)

## Persistence and restart

Epoch and seen_epoch are separate temp+replace files; no fsync is issued. Read errors yield zero; write exceptions log and continue. Role/fence flags/graph are volatile. Status JSON is observability, also temp+replace; it is not an authoritative WAL certificate. Startup detects actual PG role, gates initial start with grace/observed peer epochs, and can start primary data when no superior leader was seen. Those observations cannot restore a lost exclusive vote because no such stable vote exists. [5](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L209-L224)[6](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1033-L1108)

Repair stops/reconfigures the local instance and uses pg_rewind, escalating to full basebackup; auto_rebuild pauses election eligibility while running. This is physical repair rather than log truncation. No native synchronous-set transition or WAL quorum certificate was established in this plugin, so its availability observations cannot prove acknowledged-data retention. Direct clients and existing sessions depend on an actually successful stop; SQL reads keep native PG snapshots, and lost COMMIT replies remain unknown. [7](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm_rebuild.sh#L269-L300)

Established: message decision order, promotion recheck, error/restart policy and unchecked stop outcome. Custom-protocol safety/whole-host pauses remain unproved; no privileged script, distributed cluster or power-loss test was run.

## Native PG and custom-protocol boundary

The plugin invokes PG role probes, service stop/start, promotion and external rebuild scripts. SQL/WAL/replay/MVCC remain native in these paths; the plugin neither replicates a command log nor provides a per-WAL-entry commit/apply boundary. Normal primary SyncRep waiting, if configured externally, precedes ProcArray removal; cancellation/restart/standby replay have separate semantics. See [native PG trace](../pg-integration-boundaries.md). No SQL ReadIndex or durable client-result ledger is established.

| Own protocol obligation | Actual mechanism and evidence boundary |
|---|---|
| Exclusive authority | TCP/mesh-presence count and timed candidacy; no exclusive durable RequestVote grants or replicated log |
| Epoch continuity | Best-effort separate epoch/seen files; read error resets to0, replace has no fsync |
| Conflict handling | Received leader epoch/LSN/name comparison; loser demotes/rebuilds after observing conflict |
| Snapshot/bootstrap | No consensus snapshot or lastIncludedIndex; native rewind/basebackup script replaces physical state |
| SQL authority | Successful physical stop is needed; local fenced flag is set even on mocked stop failure |

## State and crash windows

| State / owner | Persistence and restart | Crash/error consequence |
|---|---|---|
| epoch, seen_epoch / GFM | Separate best-effort temp+replace files, read errors→0 | Lost/regressed epoch possible; no stable voting promise recovered |
| role, fenced, timers, graph / GFM | Volatile; actual PG role and fresh observations rebuild view | A label does not prove process death or exclusive ownership |
| PGDATA/WAL / PG | Native local recovery and external rewind/basebackup | Physical suffix/pages require repair; epoch file cannot undo them |
| Status JSON / observer | Best-effort replacement, not authority | Missing/stale status does not certify last acknowledged WAL |
| Promotion/stop/rebuild / external actions | Separate from local role publication | Crash between effect and flag needs actual role recheck; failed stop may precede destructive repair |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | Control progress is not a complete-record WAL end LSN |
| Q3 | Control election/lease generation separate from PG timeline |
| Q4 | Best-effort epoch files plus native PGDATA/WAL; no durable replicated control store |
| Q5 | Broadcast status/candidate messages; no replicated entry boundary |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | No consensus snapshot/progress; native PG checkpoint and external rebuild are separate |
| Q10 | Scalar LSN/name ranking has no established timeline-ancestry or matched-prefix proof |
| Q11 | Offline rewind/rebuild or external rejoin policy; control truncation insufficient |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | Native rewind/basebackup helper; no consensus snapshot/admission protocol established |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | No quorum SQL read barrier exists in this timing protocol; native snapshots remain separate |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | No native inherited-WAL current-term certification established |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`plugins/gfm/gfm.py:329–363`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L329-L363)
2. [`plugins/gfm/gfm.py:1300–1337`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1300-L1337)
3. [`plugins/gfm/gfm.py:947–1031`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L947-L1031)
4. [`plugins/gfm/gfm.py:512–608`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L512-L608)
5. [`plugins/gfm/gfm.py:209–224`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L209-L224)
6. [`plugins/gfm/gfm.py:1033–1108`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1033-L1108)
7. [`plugins/gfm/gfm_rebuild.sh:269–300`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm_rebuild.sh#L269-L300)

Reproduce with `python3 experiments/gfm_stop_failure.py --source /path/to/gorgona`. The harness verifies the pinned `plugins/gfm/gfm.py` SHA-256 before import, writes no bytecode into the checkout and mocks service execution; it does not stop a real PostgreSQL server.
