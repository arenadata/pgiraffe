# BiHA experiment plan

English | [Русский](experiments.ru.md)

**Status: unexecuted.** The [original failure traces](../../biha.md#7-failure-traces-and-observations) are also proposals. No executed BiHA results were found in that study. Its upstream source trace and vendor historical release notes are separate evidence and have no BiHA runtime measurements.

## Baseline and observations

Use Enterprise 18.6.0 on three independent disposable hosts, A, B and C. Use IDs 1–3, one segment, three regular voting nodes, direct followers and A initially in `LEADER_RW`. Set `nquorum=2`, `minnodes=2`, `fsync=on`, `synchronous_commit=on`, and `synchronous_standby_gap=0`. Use PostgreSQL port 5432, BiHA control port 5433, and no archive recovery. Set `biha.heartbeat_send_period=1000` ms, `biha.heartbeat_max_lost=10`, `biha.no_wal_on_follower=20000` ms and [`biha.watchdog_timeout=2`](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-WATCHDOG-TIMEOUT-CONFIGURATION-PARAMETER) seconds. Start each branch with the nodes caught up. Use separate initializations for asynchronous, strict `ANY 1 (biha_node_1,biha_node_2,biha_node_3)`, and `ANY 1 MIN 0` with the same list. Read back the live settings. Change only settings mentioned in each branch.

From an independent controller, log request IDs, SQLSTATEs, warnings, terminal replies and timestamps. Use logged test tables with a unique request identifier and a business effect in the same transaction. Capture all reachable nodes' [status and replication observations](../../biha.md#observation-queries). Record terms, configuration versions, timeline history, and write, flush and replay LSNs; confirm the target COMMIT record end before comparing LSNs. Use fresh snapshots for visibility. Bound each observation phase to 60 seconds after the last fault change. Report an unmet precondition or missing observation as inconclusive. The 60-second limit is a test deadline, not a vendor availability promise.

## 1. Acknowledgement, election and fencing

**Hypothesis:** For an uncancelled strict commit, one eligible direct standby must flush its WAL. That transaction survives election even when the other follower lacks it. Async and relaxed modes can acknowledge without a remote copy.

1. In strict mode, interrupt only A–C WAL traffic while keeping control traffic. Insert request `x` on A. Verify B flushes `x` and C lacks it before stopping A. Record the first write admitted on B or C and query `x` there before allowing unrelated writes.
2. Reset to the initial state. Interrupt both A-to-follower WAL paths with control intact. Issue `x`. In strict mode, check whether A reaches a synchronous wait and whether a second fresh session on A sees `x`. Cancel the wait from the client in a separate run. Record the exact result and what is visible before and after restart or failover. Repeat without cancellation in async and relaxed mode, each on its own clean cluster.
3. Reset again. Partition A from B and C on both ports, leaving B and C connected. Keep a direct client on A. Record the last new write and fresh read on A and the first write on the replacement. Compare with control-only and WAL-only isolation. In a separate variant, pause A's worker with network paths open. Probe with fresh queries as an ordinary application role because [monitoring and BiHA roles are exempt](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-HANGING-PREVENTION). Record the watchdog response and whether the worker exits. Resume it if it is still paused.

**Pass and fail:** For the strict uncancelled path, success before a qualifying remote flush or loss of the acknowledged row after promotion contradicts the hypothesis. Strict-mode refusal before the wait is a separate readiness result. Async or relaxed loss confirms exposure only if the observers establish no remote copy when success occurred. Concurrent evidence of successful new writes on distinct histories violates the single-writer check. Report visibility after cancellation separately; do not treat a warning as a clean rollback.

**Recovery and limits:** Heal the links with the old primary excluded from client traffic. Use the repair workflow below before readmission. These schedules cannot prove durable vote ordering or absence of brief overlap between observations.

**Basis:** [Commit and election thresholds](architecture-analysis.md#1-wal-and-consensus-boundaries), [vendor relaxed mode](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RELAXED-SYNC-REPLICATION).

## 2. Proxy and unknown COMMIT outcome

**Hypothesis:** `proxima` routes a new P2L connection to the write-ready replacement. It cannot continue the original transaction or session. A durable request identifier resolves an ambiguous reply on the selected history.

1. Use the strict baseline and enable `proxima`. Use P2L port 4545 and proxy peer port 4546 on each node. Configure an A/B/C libpq host list with `connect_timeout=3`. Place the test relay on the first path, to A's P2L endpoint, before opening the client connection. Keep the relay transparent during setup. Confirm the initial target is A. In that connection create a temporary table and prepare a statement. Begin a transaction and insert one request identifier and one business effect.
2. Arm the relay to hold the response before the client sends COMMIT on the same connection. Forward COMMIT. Confirm that a qualifying follower has flushed the commit record, then stop A. Drop the held response and close the failed connection. Reconnect using the same host list. Allow new connections through the relay without a response hold.
3. On the replacement, query the request identifier in a fresh transaction. Check the effect count and session state, and try the application retry sequence with the same identifier. In the unsent control, discard COMMIT at the relay. Verify that the original PostgreSQL backend connection closes and its transaction ends before stopping A and checking the result on the replacement.

**Pass and fail:** The old session ends or reports a connection failure. The first successful new P2L write lands on `LEADER_RW`. The committed variant has one effect; the unsent variant has no effect before retry. The old temp table and session prepare do not transfer. A successful retry that duplicates the effect falsifies the proposed retry contract.

**Recovery and limits:** Release the relay, restart or repair A as instructed below, and remove test data on the selected leader. An absent request identifier resolves only this selected history. The test does not cover external effects or every driver and proxy failure.

**Basis:** [User failure semantics](user-experience.md), [vendor proxima routing](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-LOAD-BALANCER).

## 3. Former-primary repair

**Hypothesis:** Heartbeat-only divergence can be trimmed. A suffix containing durable user changes requires a repair that corrects both WAL and data files.

1. Use the async baseline, `biha.autowaltrim=on`, `biha.autorewind=off`, and enable data checksums at initial creation. In separate clean runs, interrupt A's WAL delivery with heartbeats still active. Create a suffix consisting only of documented heartbeat records in one run. In the other, commit an indexed row on A and request a checkpoint. Verify the suffix contents and that neither follower has the test record. If the heartbeat-only precondition cannot be demonstrated, do not classify that run.
2. Stop A abruptly with [`pg_ctl stop -m immediate`](https://postgrespro.com/docs/enterprise/18/app-pg-ctl#APP-PG-CTL) to avoid a shutdown checkpoint. Let B and C elect a leader and create a distinct marker on the selected timeline. Keep A stopped. Use the timeline history and an offline WAL inspection to verify the final durable suffix from the actual common point. If the heartbeat-only branch contains an extra non-heartbeat record, or the final suffix cannot be verified, report that branch as inconclusive. Restart A without routing any user traffic to it. Record common timeline and LSN, trim status, rewind status, `NODE_ERROR`, and first readable state.
3. For the user-data suffix, preserve A's WAL and use documented rewind or reseed where required. In a separate copy of the scenario with `biha.autorewind=on`, interrupt the former primary during repair and repeat startup. Inspect the old-row absence, the new marker, and index-backed versus sequential query results after verified catch-up.

**Pass and fail:** Heartbeat-only trim resumes replication if required WAL exists. A user-data suffix must not qualify for trim. After supported repair, the node either stays out with a diagnosed error, or follows the new history without showing the old test row. An admission with divergent rows or indexes violates the recovery check.

**Recovery and limits:** If the repair contract fails, retain the evidence and rebuild A from the trusted leader. Process interruption alone does not establish power-loss safety, nor does SQL agreement establish complete page equivalence.

**Basis:** [Vendor recovery behavior](architecture-analysis.md#1-wal-and-consensus-boundaries), [operator recovery procedure](admin-experience.md#3-diagnose-and-recover).

## 4. Bootstrap and voter change

**Hypothesis:** A new physical copy can finish without a vote. On donor loss or uncertain voting change, the product either preserves the selected history on admission or reports a state that prevents unsafe admission.

1. Start with the strict A/B/C baseline. Create D, ID 4, with `bihactl node add --can-vote=false --backup-method=pg_basebackup` and the normal connection options. Generate a sequence of committed request markers during copying. In one run stop A while D copies. In another stop A after the copy and before starting D. In a control run keep A available throughout. Verify consistency, timeline, replay and all expected markers before enabling D's vote.
2. In independent runs from the successful copy, replace C with D. Pre-position both on the same history. Use `biha.set_can_vote` and `biha.remove_node` per the prerequisites. Before enabling a fourth voter, use threshold 3 for both election and write admission while all three original voters are healthy. After C is stopped and removed, restore threshold 2. Update the synchronous set separately with readback. Record interruption from each change. Interrupt the leader after one configuration change reports success but not all active peers report its version. In a separate branch run planned switchover, then remove the stopped former leader.
3. Record reported voter configuration, reported synchronous sets and actual streaming peers after recovery. In a clean repeat, partition nodes so the outgoing `AC` and incoming `BD` sets cannot see each other while the policy is changing. Record which elections and new writes succeed on which histories.
4. In two clean runs, register A, B, C and D and set `nquorum=3` and `minnodes=2`. Use the same synchronous settings and verify that B, C and D are caught up on the same timeline before the failure. Keep D ineligible for leadership in both runs. Leave D's vote disabled in one run and grant it in the other. Stop A and leave only B, C and D connected. Record the resulting term and leader and collect any available vote trace. Under the documented threshold, an election with D enabled gives behavioral evidence that D's vote counted. If an election succeeds with D disabled, investigate the effective configuration and report the discrepancy. Failure alone does not establish why a vote did not count.

**Pass and fail:** The D-disabled run should not elect a leader; the D-enabled run should elect B or C if the election prerequisites hold. A failed or interrupted copy must not admit D on missing WAL or the wrong timeline. The test fails if competing groups acknowledge new writes on distinct histories or an admitted replacement loses a previously confirmed marker. If the topology stays safe at the cost of unavailable writes or requires operator repair, record that separately.

**Recovery and limits:** Heal communications, keep the ambiguous or lagging node out of client service, compare configuration versions and timeline, then rebuild the copy or reconcile membership from the verified leader. The threshold sequence is a test proposal, not a vendor guarantee of atomic membership or a replacement for joint consensus. If the documented setters disallow the transition, record the rejection. [`biha.config()`](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-CONFIG) reports configured values. A successful election can demonstrate that a vote counted by that point. The exact activation instant remains unknown unless a trace establishes it.

**Basis:** [Bootstrap and membership evidence](architecture-analysis.md#3-initial-state-and-catch-up), [vendor cluster composition](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CHANGING-CLUSTER-COMPOSITION).
