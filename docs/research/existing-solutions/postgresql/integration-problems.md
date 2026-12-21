# Root problems of PostgreSQL consensus integration

English | [Русский](integration-problems.ru.md)

**Substantive recheck2026-12-18:** [depth assessment and corrections](architecture-recheck.md), [all 58 dossiers](architecture-recheck-matrix.md). Useful selected architecture paths; full lifecycle and all available source are not uniformly closed.

2026-12-18. Synthesis of the [pinned source registry](source-manifest.json), 39 paired deep dossiers and 19 bounded exclusions/availability reviews. This is an architectural comparison, not a safety certification or an exhaustive internet inventory. Each project link below leads to its actual call paths, immutable source ranges, configuration limits and remaining questions. [Coverage/checkpoint](research-progress.md); [independent reviews](independent-review.md); [closed implementations](closed-implementation-boundaries.md).

The baseline is the supplied [extended Raft paper](../../../../raft.pdf), Figure 2/3 and §§5–8, not an RFC. Its properties apply to the replicated object. Neon and PolarDB X-Paxos are Paxos-derived analogues; Multigres has its own authority protocol. A difference from Figure 2 alone does not refute those protocols.

## 1. Choose the authoritative history before choosing a log format

**Boundary.** Raft orders entries; PostgreSQL generates physical WAL while executing transactions. An entry may carry bytes, an LSN descriptor, a transaction verdict or a control command. Equal numeric positions do not identify equal physical histories. Election term, timeline, node identity and cluster incarnation are different coordinates.

**Required contract.** A positive match must identify the same complete prefix in the same group/incarnation. A certificate referring to bytes requires those bytes to exist durably. Snapshot/compaction must retain enough boundary identity to reconstruct the claim.

**Existing mechanisms.** [dirac](dirac-pg-raft/architecture-analysis.md) orders WAL byte ranges in a ledger and derives committed WAL. [ShardPG](shardpg/architecture-analysis.md) couples per-group RDL descriptors to PartWAL ingress evidence, identities and baseline receipts. [PolarDB](polardb-x-paxos/architecture-analysis.md) checks term/LSN/timeline and flushed physical WAL against a consensus-position log. [Neon](neon-safekeepers/architecture-analysis.md) retains raw WAL with term history at acceptors that do not execute SQL. These are different storage contracts, not implementations of one-record/one-entry.

**Cost and comparison.** A payload ledger adds storage/materialization I/O; descriptors avoid duplicating payload but introduce a cross-store durability dependency; native WAL needs reconstructible term/history boundaries through recycling and timeline changes. PGiraffe Q1–Q10 remain design hypotheses. Compare identical workloads with complete-record, byte-range and descriptor entries; fault at record/segment boundaries, after payload flush but before descriptor persistence, and across promotion with missing history. Check recovered identity, not merely equal LSNs.

## 2. A library ACK is only as durable as its adapter

**Boundary.** Network code, memory mutation, storage callback and stable storage are separate effects. Figure 2 requires relevant term/vote/log persistence before the corresponding reply. Successful write/close alone is not stable storage under the ordinary filesystem contract.

**Mechanisms and gaps.** dirac has a durable term file but ledger sync is configuration-dependent and disabled by default. Neon flushes WAL, persists voting state and performs startup syncfs before accepting traffic. ShardPG persists RDL events/hard state with explicit synchronization. [pgbattery](pgbattery/architecture-analysis.md) and [pg-agent](pg-agent-rs/architecture-analysis.md) trace OpenRaft through their redb transactions/callbacks. Conversely, [PolarDB metadata](polardb-x-paxos/architecture-analysis.md) writes/closes term/vote state without fsync; detected write failures abort, so this is not an ignored-write-error claim. [Geryon](geryon/architecture-analysis.md) loses term/vote across reopen; its real-package harness reproduces a second grant in the same term. [Shahrah](shahrah/architecture-analysis.md) has file persistence without a durable-sync contract and a reset-on-load-error boundary.

The [Patroni](patroni-raft/architecture-analysis.md) dependency finding is specifically the permitted PySyncObj **0.3.8 floor**, not every installed/current Patroni dependency. A local restart harness reproduces double grant there; deployment version must be resolved separately.

**PGiraffe comparison.** Test failed write, failed sync, crash after rename and before directory sync, corrupt startup state, and rejoin that replaces PGDATA. Keep local voting identity outside destructive data repair or preserve it explicitly. Refuse to acknowledge uncertain persistence. Process restart tests are insufficient evidence of power-loss durability; synchronization adds latency that should be measured rather than silently disabled.

## 3. Match, commit, apply and successful effect are distinct promises

**Boundary.** A receiver's whole local tail can include entries absent from the leader's request. A delivery queue is not an applied state machine. Figure 2 and §5.4.2 require matched-prefix ACKs, current-term direct commitment and ordered application of the entire committed prefix, including inherited entries.

**Evidence.** dirac creates a current-term empty ledger entry; ShardPG tests the candidate entry's term. Neon uses its own election/term-start protocol. [PgFacade](pgfacade/architecture-analysis.md) has source-established conflict-replacement and skipped-prefix apply paths; these were independently rechecked. Geryon has reproduced persistent suffix replacement/reopen and unchecked-tail problems. [Quan](quan-postgres-db/architecture-analysis.md) was narrowed: a shorter leader can receive an inflated match and later panic on suffix slicing; the earlier oversized-heartbeat commit example is not claimed reachable from its native sender. The [dreamoutbox](dreamoutbox-pg-raft/architecture-analysis.md) artificial receiver harness likewise does not prove a native-sender SQL-loss schedule.

**PGiraffe comparison.** Certify the request's matched endpoint. Apply every entry up to committed N exactly in order, even when only the current-term entry directly establishes N. Test inherited old-term suffix, empty heartbeat with extra follower tail, apply failure/queue saturation, restart after effect but before progress, and lost storage callback. The [etcd Ready experiment](pgelephant-pgraft/architecture-analysis.md) shows that omitting Advance stalls delivery; it does not automatically retry the same Ready. Error comments cannot replace the actual library lifecycle.

## 4. Bridge independently durable stores without inventing atomicity

**Boundary.** Log, FSM state, SQL WAL, applied cursor, result cache and external control effect may commit independently. Two logs are not inherently unsafe; an unhandled crash window between them is.

**Required contract.** On restart, either recover the terminal effect with its progress/result, or safely retry from a durable intent. An uncertain commit must be reconciled, not interpreted as definitely absent. A cursor may not certify an effect that failed.

**Existing approaches.** The optional [pg_broker](pg-broker/architecture-analysis.md) SQL storage couples broker effect and progress in a native SQL transaction and uses an owner/cancellation fence; runtime/snapshot wiring is still incomplete. [Multigres](multigres/architecture-analysis.md) persists proposal and decision in separate PG transactions, preserves the exact unfinished proposal and reconfirms it under the required synchronous policy. [DB Branch](db-branch/architecture-analysis.md) re-enumerates actual data receipts before publishing replica metadata. [seraphico pg-ha](seraphico-pg-ha/architecture-analysis.md) has separately installed state/progress files; cross-file restart reconciliation remains a boundary. [VALKV](valkv-pgcluster/architecture-analysis.md) combines durable log/vote with a memory FSM/snapshot, leaving compacted full-restart recovery unsupported by the inspected store methods.

**PGiraffe comparison.** Draw a crash matrix for every durable effect and define the authoritative source for each recovery decision. Compare one transactional effect/progress store against explicit durable intent→effect→receipt reconciliation. Inject crashes at each arrow; test the uncertain-result branch, not just clean replay. Control-plane snapshots cannot repair an independent SQL database by themselves.

## 5. Separate speculative pages, local COMMIT, publication and reply

**Boundary.** In native-WAL and HA paths, SQL can change buffers before the relevant quorum agreement; command-before-execution architectures can reverse that order. PostgreSQL's WAL rule constrains data-page persistence, not all in-memory modification. Native synchronous COMMIT normally waits before ProcArray removal: a fresh snapshot on the primary does not simply see every locally committed transaction while SyncRep waits.

The [PostgreSQL 17.6 experiment](experiments/native-syncrep-boundaries.md) establishes three distinct cases: while A waits for an unmet ANY2 policy, a new A session sees no inserted row but replayed standby B sees it; cancelling the wait makes the local commit visible; killing A during a later wait and restarting its PGDATA makes that local transaction visible without B. This is a process-crash/native-PG experiment, not Raft failover or power loss.

**Required contract.** Specify whether the system guarantees durable acknowledged history, one writable authority, or linearizable visibility of only a chosen prefix. Those are different requirements. Native SyncRep can support the first within a proved HA protocol; it does not universally implement the third across cancel/recovery/standby replay.

**Mechanisms and costs.** A committed-WAL feed can gate follower replay (dirac); a core flush/publication hook can delay the normal local path (PolarDB); speculative execution needs a separate publication/repair contract. Rewind/rebuild repairs discarded physical history but costs time/I/O and cannot retract observations already returned. Q14/Q16–Q19 proposals must also cover dependent writes, DDL, sequences, locks and existing transaction snapshots; consensus ReadIndex does not erase those effects.

**PGiraffe comparison.** Reuse the native probe, then add consensus loss, speculative checkpoint, cancellation, settings override, prepared commit and restart with a chosen committed boundary. Compare replay gating against speculative replay plus publication filtering. Check both returned reads and dependent writes, not just page contents or a numerical commit cursor.

## 6. Connect election eligibility to holders of acknowledged WAL

**Boundary.** Control voters may be witnesses or PG nodes without the latest data. A control majority and a data ACK set need not intersect. “Largest reachable LSN” is meaningful only within compatible history and an eligibility rule preserving every required acknowledgment.

**Actual mechanisms.** [Patroni](patroni-raft/architecture-analysis.md) has an explicit quorum-transition resolver and catch-up conditions before relaxing old ACK requirements. In synchronous mode at fixed membership, pgbattery combines the full voter-derived sync list, election intersection and WAL vote checks; its deliberate async fallback has RPO>0, and its already-writable fast path has a separate ongoing-authority obligation. seraphico pg-ha has explicit pending sync-set configuration, reload/readback and catch-up stages. pg-agent freezes walreceiver and compares stable reachable positions; this solves movement during selection but does not by itself prove ANY1 data/control intersection for arbitrary larger topologies. ClusterGuard uses the **last sampled** primary LSN; that is not automatically the last acknowledged commit LSN.

**PGiraffe comparison.** Formalize valid write sets W and election/admission sets E, including witnesses, then prove E cannot authorize a candidate missing W's required history. Test the smallest disjoint-set topology, unavailable freshest holders and incompatible timelines. If the certificate cannot be established, wait rather than promote. Availability is an explicit cost of preserving the guarantee; do not require a majority of all data nodes when a different sufficient protocol is actually proved.

## 7. Certify the inherited suffix without a promotion circular dependency

**Boundary.** A newly elected control leader may need PG promotion to append WAL; promotion itself may replay/publish an uncertified suffix. §5.4.2 prohibits committing older entries solely by counting copies. A local term-start record alone does not resolve this.

**Mechanisms.** dirac's independently writable ledger allows a current-term empty entry before PG promotion; Neon separates acceptor election/certification from SQL execution. ShardPG has its own group markers/verdict machinery. A native-WAL-only design must explain how it appends and quorum-certifies the new epoch while PG remains fenced, or prove a different safe recovery boundary. [dreamoutbox](dreamoutbox-pg-raft/architecture-analysis.md) commits its control PRIMARY command first; that certifies a control decision, not every native-WAL suffix.

**PGiraffe comparison.** Q6/Q20 must test: old leader leaves an uncommitted suffix, successor inherits it, first new-term entry is attempted, quorum disappears, successor crashes/restarts. Record both log authority and SQL visibility at every step. Compare independent certification metadata against fenced promotion/core recovery changes; evaluate the extra store against the circular dependency it removes.

## 8. Change control membership, ACK policy and data eligibility together

**Boundary.** Adding a voter, adding a synchronous standby and admitting a promotion candidate alter different sets. Raft §6 joint consensus is one safe protocol; a library's serialized membership change has its own contract. Copying a new peer list into memory does not establish either.

**Mechanisms.** ShardPG distinguishes joint control-group configuration and data-group activation. ClusterGuard uses actual HashiCorp AddVoter/RemoveServer paths, validates final topology and rolls back prior successful additions on later failure; this is a sequence, not one atomic multi-node change. Multigres uses durable promises and outgoing/Both/incoming policies, rejecting unsupported simultaneous cohort+N changes; an exact pending proposal is recovered rather than replaced. Patroni's resolver links data ACK and electoral constraints; historical [Metatroni](metatroni/architecture-analysis.md) does not inherit every newer guard automatically.

**PGiraffe comparison.** Keep explicit transition state, survivor eligibility and restart reconciliation. Test removing an unavailable member/current leader, ACK-set replacement, reduced quorum, async degradation and crash between GUC reload and committed policy. Verify data catch-up before granting eligibility, with hold-down during uncertain transitions. Extra waits and restricted change shapes are meaningful safety/availability trade-offs.

## 9. A snapshot needs the actual state, boundary and install protocol

**Boundary.** A control snapshot may correctly contain no user data because its FSM is only metadata. It then cannot serve as a PG backup. Conversely, compacting a data log without a recoverable data state loses the ability to reconstruct the chosen prefix.

**Mechanisms.** Neon acceptor bootstrap stages validated WAL/control state, synchronizes files/directories and publishes a complete generation; compute/pageserver lifecycle is separate. dirac validates/materializes ledger snapshots but physical PGDATA restore is a separate persistence boundary. ShardPG traces FULL/FPI/CLOG/MVCC/END production, durable OPEN/END_SEEN/COMPLETE replay, checkpoint, staged import and baseline receipt before hard-state/ACTIVE admission. These source paths are not full fault-tested installations. pgElephant's KV handoff/snapshot and VALKV's memory-only installed FSM show why a snapshot method name alone is insufficient.

**PGiraffe comparison.** Bind data identity, lastIncludedIndex/term/configuration, PG checkpoint/basebackup/WAL range and incarnation. Stage→validate→sync→publish; retain donor WAL until an acknowledged usable baseline exists. Test crashes mid-copy, between snapshot chunks, before checkpoint, after receipt and before admission. Preserve local vote independently. Measure donor I/O/retention and restore time separately from election latency (Q9/Q11–Q15).

## 10. Enforce authority at PostgreSQL, including failures and old sessions

**Boundary.** A lease/control decision is metadata; a writable PG process and its clients are external actors. Setting a default read-only GUC does not reliably revoke all existing transactions or privileged/direct access. A paused host can outlive a controller's timeout unless enforcement assumptions cover it.

**Mechanisms.** [ClusterGuard](clusterguard-ha/architecture-analysis.md) automatic failover actually orders fence→verify→authorize→promote. Agent-quorum inference can substitute expired authorization evidence when the old agent is unreachable, so timely agent enforcement remains an assumption. pgbattery includes gateway, attempted backend eviction and hold-down paths; failed termination does not prove existing sessions were revoked. VALKV's producer/agent watchdog has configured timeout/delay and stop-error boundaries; PG promotion precedes committed SetPrimary. [PgVisor](pgvisor/architecture-analysis.md) actually uses HTTP elections, has no loss-of-quorum self-fence in the leader branch and can label itself fenced despite a failed stop. Gorgona's failed-stop mock reproduces a fenced flag despite subprocess failure. These findings concern their exact pins/configurations.

**PGiraffe comparison.** Treat stop/fence as a verified effect with a deadline and a non-success outcome, not a boolean assignment. Cover existing sessions, direct clients, superuser overrides, process/whole-host pause, failed stop, controller restart and old-primary return. Compare external fencing, enforced SQL admission and local watchdog under explicit clock/scheduler assumptions. Delayed stop must not be used as evidence it has already happened.

## 11. Rejoin repairs physical state; truncation only repairs a log

**Boundary.** An acceptor that never replayed rejected WAL may truncate it. A PG node may have written pages, commit status and checkpoint state derived from that suffix. Removing its log bytes does not undo those effects. A committed SQL transaction is not undone by ordinary ROLLBACK.

**Mechanisms.** Offline pg_rewind/rebuild is the native repair family in HA projects; exact prerequisites and failures matter. ClusterGuard traces rewind failure→reclone and both-fail outcomes. dirac separates needs_backup from election/serving but data-copy durability must still match clearance. PgVisor's inspected resync path ignores stop failure before clearing PGDATA; it is not a verified safe install. Source WAL, history retention and independent local voting state determine whether repair is possible.

**PGiraffe comparison.** Q11's fenced rewind/rebuild choice needs crash-safe completion/readiness, not just execution of a tool. Test speculative checkpoint, missing archive/history, failed rewind and failed clone, restart during replacement and a repeated promotion. Measure the whole verified repair, including copy/sync/replay (Q12/Q13), not only the utility runtime. Admission control may reduce divergence cost but cannot replace the safety argument.

## 12. Reads, connection survival and unknown transaction outcomes need separate contracts

**Boundary.** §8 authority checking protects the replicated state machine being read. It does not refresh an old SQL snapshot, hide speculative replay, migrate TCP/session state or resolve a lost COMMIT reply.

**Mechanisms.** ClusterGuard's VerifyLeader→Barrier→term/role→VerifyLeader sequence protects control reads. SQL needs a certified history position, apply/publication wait and an appropriate snapshot. pgbattery migrates eligible idle sessions but reports unknown in-flight outcomes (08006) rather than blindly replaying them. PgVisor retries a leader-routed write on loss of the upstream response before any response bytes reached the client; a committed autocommit write may run twice. This is an independently checked source schedule, not an executed PG duplicate-write test.

The paper's deduplication requires stable client/request identity, retained result and atomic effect/progress, including snapshot and retention semantics. No general SQL exactly-once contract was established merely from routing, UPSERT, proxy reconnect or control Raft. [ProtectDB](protectdb/architecture-analysis.md) intends an apply ledger but required implementation files are absent from the pinned tree. [Orochi](orochi-db/architecture-analysis.md) has disconnected worker/backend/RPC state and fail-open transaction decision paths; its API names are not an end-to-end 2PC proof.

Define the linearizable object as a statement or a whole SQL transaction. A deliberate REPEATABLE READ snapshot is not by itself a violation when that transaction overlaps later writes; per-statement freshness would be an additional isolation contract.

**PGiraffe comparison.** Specify acknowledged-history durability, session behavior and retry semantics separately. Test loss immediately before/after durable effect and before/after reply; resolve using an application transaction key/outcome service or return an explicit unknown result. For reads test superseded leader, lagging follower, old snapshot, dependent write and standby lock conflict. State the scope of any external/nontransactional effect that cannot be deduplicated atomically.

## Compare architectures under the same scenarios

| Architecture | Natural certification point | Native PG integration and added obligations | Discriminating failure |
|---|---|---|---|
| WAL-payload ledger | Durable matching ledger prefix | WAL interception/materialization; PG page repair/publication separate | Speculative checkpoint then rejected suffix |
| WAL + consensus descriptors | Matching descriptor **and** durable named bytes | Core/native flush coupling; metadata recovery and retained identity | Descriptor survives, bytes or metadata certificate do not |
| SQL command before execution | Committed command | Determinism, routing all effects, atomic SQL effect/progress, complete data snapshot | Crash after SQL effect before durable progress/result |
| Transaction decision log + prepared PG | Committed verdict over durable participants | 2PC outcome recovery, participant identity, visibility gate | Lost decision reply and prepared participant restart |
| Control log + native synchronous WAL | Native ACK plus proved eligibility/fencing protocol | Sync-set transitions, data quorum intersection, admission and rejoin | Latest ACK holders unavailable while control quorum survives |
| PG-backed Raft adapter | Local SQL commit satisfies storage callback | Must still supply network engine/FSM/install; not replication of all PG | Commit-unknown callback, duplicate apply, effect/progress split |

No row is a winner or a proven-safe product. Compare acknowledged writes, fresh reads, unavailable holders, current-term certification, membership, bootstrap and repair with identical guarantees. Avoid measuring a weaker async mode against a stronger durable mode as though only implementation efficiency differed.

## Evidence achieved and next decision gates

All 39 selected deep candidates received an analysis, but actual wiring/storage/error/restart depth is uneven; 20 Q rows alone do not establish completeness. The [coverage matrix](deep-coverage.md) records per-project boundaries; missing code, inactive paths and private engines remain explicit. Real tests distinguish local source findings from distributed PG claims; see [test ledger](deep-tests.md). Full patched-PG fault runs, power-loss durability, all custom-protocol proofs and every host-pause/member transition remain incomplete. Their precise next experiments are retained, not marked safe.

For PGiraffe, first fix the promised write/read/client contracts; next compare the six arrangements above on the same fault schedules. Q1–Q10 describe a candidate representation, not an established design. Native SyncRep/MVCC is a useful mechanism with defined escape paths, and an independent consensus ledger is a useful mechanism with its own materialization/repair cost. The next prototype should make one of those whole recovery/publication contracts executable rather than reproduce only the happy-path RPC diagram.
