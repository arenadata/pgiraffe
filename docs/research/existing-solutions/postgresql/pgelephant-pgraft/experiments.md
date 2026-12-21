# pgElephant/pgraft: Experiments

English | [Русский](experiments.ru.md)

[Dossier](README.md) · [Failure boundaries](architecture-analysis.md#six-question-recheck) · [Operational checks](admin-experience.md#2-diagnose-and-recover)

## 1. Prior execution

The [saved library harness](architecture-analysis.md#executed-library-contract-experiment) ran with Go 1.26.2 and etcd Raft v3.6.0. It received one Ready, withheld `Advance()`, and received no second Ready while waiting. After `Advance()` the control received another Ready. This checks the library contract. It does not exercise pgraft persistence failure, C apply, snapshot transfer, or PostgreSQL failover.

The [`835bf392` upstream harness](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/test/cluster/run.sh#L258-L314) defines clean leader restart, compacted KV catch-up, and follower removal and re-addition tests. The configuration [sets PostgreSQL `fsync = off`](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/test/cluster/run.sh#L83-L104). This dossier did not run it or obtain cluster results from it.

## Common proposed configuration

Run each case on an isolated Linux test host with PostgreSQL 16.11, Go 1.26.2 and etcd Raft v3.6.0. Build separate extension installations at pins `bc816afee21018a6836356fcc8d2cbf44753be54` and `835bf392357d0c3f16633d4323ffac78800d8023`. Use the latter unless the case calls for both. Start nodes 1–3 with independent `initdb` data directories, separate durable extension directories outside `PGDATA`, SQL ports 56401–56403 and peer ports 56501–56503 on loopback. Reserve 56404 and 56504 for node 4. Set `shared_preload_libraries = 'pgraft'`, `fsync = on`, `synchronous_commit = on`, `pgraft.snapshot_count = 100`, `pgraft.election_timeout = 1000`, and `pgraft.heartbeat_interval = 100`. Use ordered names `node1,node2,node3` and the same fresh test token. Bootstrap these three with state `new`. Use `existing` for the fourth and append its peer to the configuration list without reordering. No physical or logical PostgreSQL replication and no proxy.

Record wall-clock events and process IDs, voter sets from instrumented Raft `ConfState`, term, log head, commit index, Go applied index, C effect cursor, result or error, and per-node KV values. Record actual storage sync calls where applicable. Use disposable state per case and preserve the fault logs before recovery. Injection hooks are proposals; this dossier makes no source or runtime changes.

## 2. Ready persistence and C backpressure

**Hypothesis.** `bc816afe` stalls after a transient Ready save error; `835bf392` retains and retries the same Ready. At `835bf392`, the Go cursor can precede a C effect but must not pass an entry the queue refused.

1. On a follower, fail the first Ready storage write that contains a new unique put, before any bytes change. Clear the fault after 500 ms. Trace Ready identity, durable write, dependent message, and `Advance()`. Use both pins.
2. At `835bf392`, repeat with an fsync error after write. Separately pause C apply on the leader for 12 seconds immediately after acceptance of another command. Record status before and after the C effect. Repeat with a one-time C apply persistence failure and a later queued command.
3. Keep the two healthy voters live. After an fsync error, restart the affected worker and compare the Raft prefix and KV state. Release the C pause and confirm both entries in order.

**Criteria.** No dependent message or `Advance()` may precede successful storage. The old pin should not redeliver the failed Ready. A retryable write on `835bf392` should recover without restart; an fsync error should suppress progress until restart. A C retry must block later effects. Any `true` before C effect fails the client contract. A paused C effect may coexist with a higher Go cursor. This is a process test, not a power-loss durability claim.

## 3. Compacted catch-up and interrupted install

**Hypothesis.** `835bf392` can reconstruct the compacted KV prefix; the metadata-only snapshot at `bc816afe` cannot reconstruct a key absent from the recipient.

1. For each pin, wait for an agreed leader. Stop a previously enrolled follower, as in the [upstream lagging-follower test](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/test/cluster/run.sh#L267-L274). Put `snapshot-only = original` and never update it again. Write 2,400 commands across 200 other keys on the leader, with the same expected value for every write to a given key. Read the sentinel and all 200 expected values on the leader. A `true` response at `bc816afe` proves only queue acceptance. Verify that a snapshot covers the sentinel and that the retained log begins after the sentinel write. Record any unmet precondition before judging the recipient.
2. At `bc816afe`, restart the follower with its original identity and verify that it receives the snapshot. Observe its Go index, voter set and KV contents without interrupting the install. This pin [does not call C restore](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2033-L2045).
3. At `835bf392`, restart the enrolled follower once without interruption as a control. Repeat from fresh cluster state and pause immediately after Go persists the incoming snapshot, before C restores it. Terminate only that test worker, then restart without replacing its files. Compare the installed snapshot index, voter set, sentinel and all 200 values. Require an additional post-snapshot marker to appear.
4. At `835bf392` only, add a fresh node 4 after compaction. Check whether it needs a new snapshot that includes it. `835bf392` [supports an empty node joining in `existing` mode](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1747-L1764). An empty `bc816afe` node [bootstraps with the configured peers](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1205-L1221).

**Criteria.** The expected `835bf392` result is image plus tail after restart; any missing sentinel or later effect applied ahead of the image fails. At `bc816afe`, missing sentinel with an advanced index confirms the source-derived gap. If a node cannot resume, remove and re-add it only while a healthy majority exists. The test does not exercise native PostgreSQL base backups or replay.

## 4. Membership restart and leader removal

**Hypothesis.** With a nonempty snapshot that predates a membership change, `Applied` can suppress redelivery of the committed change on restart.

1. Write until every voter has taken a snapshot. Record snapshot indices and keep the run below the next snapshot threshold. Append node 4 in `existing` mode; record when each node applies the voter change. Check that the selected restart target still has its older snapshot.
2. Apply one sentinel KV put after that change. Confirm the restart target persists the sentinel cursor. Stop and restart that target. Compare its initial and converged `ConfState` and addresses. Ensure logs distinguish local recovery from repair by the live cluster.
3. In a separate fresh run, stop and remove a follower while two old voters remain. Restore three voters by re-addition and verify catch-up. Then submit removal of the current leader. Record the last accepted proposal and the first usable replacement leader.

**Criteria.** A restart must recover the committed voter set before voting or serving as leader. Seeing an older voter set with the later KV cursor confirms the gap, even if later traffic repairs it. A leader removed by a committed change must stop accepting new proposals. Record the handover interval; use 30 seconds as the test observation limit, not a product guarantee. If the reply is lost, resolve membership with the reachable majority before the next change. This does not test simultaneous membership changes.

## 5. Client failover and uncertain writes

**Hypothesis.** Extension role change leaves a surviving PostgreSQL session in place. A lost KV result does not imply failure. An extension effect is not atomic with the caller's native SQL transaction.

1. Keep a session open on the leader with a temporary table and prepared statement. Interrupt only its Raft peer traffic. Wait for the other two nodes to elect a replacement. Check native SQL, session state, and leader-only KV calls on the old connection. Resolve the new leader with `get_leader()` and reconnect explicitly.
2. On the new leader, pause the C worker after a committed put enters its queue. Wait for the ten-second result or disconnect the test client before the reply. Resume C apply. With a captured call ID, inspect the command status; separately verify the key on the new leader. Record whether the disconnected client obtained the ID.
3. On the active leader execute `BEGIN`, write a native SQL row and call `pgraft.kv_put` with a distinct key, then `ROLLBACK`. Compare the row and KV key in new sessions. Separately stop PostgreSQL with an active session and check reconnection, SQLSTATE or connection error, and session loss.

**Criteria.** Native session continuity is limited to the surviving server. No KV call may report success before local C effect. A timed-out call may apply on resume. The native SQL row must roll back. A surviving KV key confirms the independent effect boundary. Record ambiguity separately from known rejection. Restore peer traffic, reconcile unique keys from observed effects, and discard this test cluster. The test does not establish a safe generic retry for an arbitrary SQL COMMIT.
