# ShardPG / pg_partdist: Consensus barrier, PostgreSQL and recovery

English | [Русский](commit-barrier-analysis.ru.md)

**Basis:** static source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

<a id="mechanism"></a>
## 1. Mechanism: agree a physical prefix and separately authorize visibility

**There is no single flush gate over all `pg_wal`.** WAL capture produces ParWAL for shard relations. PRE_COMMIT replicates DATA before a separate COMMIT marker; PRE_PREPARE replicates DATA/PREPARE without a COMMITTED marker. Group consensus certifies the prefix; shard status/visibility determine transaction meaning. [Callbacks][capture], [flush order][flush], [prepared][prepared].

```text
SQL / patched WAL insert → pending capture
  PRE_COMMIT: local DATA flush → DATA quorum → COMMIT marker → marker quorum
  PRE_PREPARE (registered batch): local DATA → PREPARE records → whole-prefix quorum
  PRE_PREPARE (legacy): DATA flush/quorum → PREPARE prefix flush/quorum
native COMMIT/PREPARE and shard terminal verdict remain distinct stages
```

Native COMMIT ordering adds `pre_record_commit_hook` after all PRE_COMMIT callbacks so a coordinator decision does not precede participant PREPARE. This is a core change; LIFO callbacks alone cannot express that order. [Patched caller][pre-record].

**PREPARE has distinct paths.** `PartDistDtxPrePrepare` captures/registers the driver and enables batching only for a registered first-shard branch. In that mode, `PartWALFlushPrepareData` drains locally without a separate quorum, then Finish adds the PREPARE pair and confirms the complete prefix. The legacy path retains separate replication calls. DATA-quorum therefore must not be drawn before callback entry, nor two quorum round trips assumed for every PREPARE. [Wrapper][prepare-wrapper], [local drain][prepare-drain], [prefix confirmation][prepare-prefix].

## 2. Coordinates and owners

| State | Coordinate and owner | Limit |
| --- | --- | --- |
| Native WAL | origin LSN/TLI, PostgreSQL | Not PLSN/Raft index |
| ParWAL | partition PLSN, physical writer | Durable bytes do not establish a committed transaction |
| RDL | group index/term, journal owner | Entries, ingress and commit events differ |
| Consensus apply | Group cursor and SQL projection, including DTX decisions | Neither RDL persistence nor physical heap replay |
| Visibility | shard XID, terminal verdict, timestamps | Not inferred from native CLOG for shard tuples |

Ingress identity includes cluster/group/generation/node/incarnation. Pending ingress durably records unfinished coordination between stores; it is not another vote or commit. Follower ingress stores descriptor and PLSN in one journal event; the caller must independently verify physical bytes. [Format and obligations][identity].

**Consensus apply is not physical replay.** For a data group `group_apply_pending_inner` calls `data_apply_advance`, which updates `follower_partition_map.applied_part_lsn` through SPI and registers DTX decisions. The setter performs SQL INSERT/UPDATE rather than page redo. The transaction callback finalizes shared `last_applied`; physical replay has its own progress and admission/promotion checks. The name `applied_part_lsn` is not replay evidence. [Dispatcher][projection-dispatch], [data projection][projection-data], [setter][projection-setter].

## 3. Persistence and ACK

`write_event` checks ownership, writes header/payload, calls `fdatasync`, then publishes offset/sequence. Uncertain failure poisons the handle; another call does not turn uncertainty into success. Hardstate uses a synced temporary file, rename and datadir sync. [Event writer][rdl], [hardstate][hardstate].

Follower caps commit at the last entry matched by this RPC and persists hardstate; ACK does not wait for SQL apply. Leader computes a membership-aware candidate and requires current term. Joint membership needs both majorities. These local guards are established; complete transport/concurrency transitions are not formally proved. [Follower][follower], [leader][current-term], [quorums][membership].

## 4. Native transaction and physical pages

PRE_COMMIT does not undo prior SQL execution/page modification. Replication failure aborts SQL, but physical truncate need not roll back. `PartWALReplicateTouched` leaves a nontransactional divergence marker when physical modification may already have occurred; a missing hook also fails closed. This is detection/repair obligation, not proof of no physical changes. [Failure path][replicate].

Replica pages carry origin LSNs: patched FlushBuffer may skip native `XLogFlush` for managed relations. Protection must come from durable ParWAL and verified replay/admission, not a nonexistent local PG LSN. [Buffer patch][buffer-patch]. Native WAL-before-data reasoning cannot simply be transferred to this storage.

Shard visibility uses its own status and `commit_ts < start_ts`; with active TSO, transaction snapshot time stays fixed independently of the requested PG isolation level. SERIALIZABLE access to these tuples is rejected. This changes the user contract rather than merely copying pages. [MVCC][mvcc], [gate][access]. Complete SLRU, bulk, unlogged/temp and external-tablespace coverage is not established: patches and relation lifecycle need their own proof, not an appeal to ordinary PG16.

## 5. 2PC and control-apply publication

`dtx_pending_apply_verdict` first confirms the verdict in each affected shard quorum or verifies a moved branch's replay. Only then is terminal shard status published. Failure retains pending outcome. Scoped prepared-finish hooks link native GXACT to shard verdict; a fresh local timestamp must not replace the coordinator's decision. [Verdict][verdict], [finish prepared][prepared].

**Correction to the earlier analysis:** `raft_apply.c` comments describe historical SQL-projection rollback after early shared-cursor advancement. Current `ctrl_apply_finish` publishes the cursor after SQL COMMIT and `XLogFlush(XactLastCommitEnd)`; abort/prepare do not advance it. Failure after COMMIT fences the group and leaves reapplication to recovery. The apply API refuses arbitrary transaction blocks. The old comment cannot describe every current path. [Callback][apply], [API][apply-api], [historical comment][old-comment]. This strengthens publication ordering; it is not a formal atomicity proof for SQL/RDL/hardstate.

## 6. Figure 8 analogue and restart

An old entry may survive in RDL without commitment; the current-term rule prevents finalizing it solely by counting copies. Replacing such a suffix requires reconciling physical ParWAL history and fencing; native SQL ROLLBACK does not repair arbitrary relation pages. `control_term_barrier` also has a data-group branch with an identity-bound epoch `OP_NOOP`; managed capture checks that such an epoch is committed in the current term. This is a concrete local-admission guard, not merely an analogy with the control group. [Epoch creation][data-term], [capture guard][capture-epoch]. [Current term][current-term], [control barrier][control-term], [physical failure][replicate]. This is conditional source reasoning, not an executed Figure 8.

## 7. Baseline, checkpoint and admission

Maintenance baseline holds a relation lock, fixes the fileset and emits FULL/FPI/CLOG/MVCC/END. FULL needs durable OPEN before destructive work; END records END_SEEN. COMPLETE follows buffer/fork/status/cursor checkpoint. A receipt binds identity, invitation and import range to the baseline and persists before hardstate/ACTIVE. ACTIVE does not automatically grant voting or authorize donor cleanup. [Producer][baseline], [end][baseline-end], [replay][replay], [checkpoint][checkpoint], [proof][proof], [admission][admission].

Restart must use these durable stages rather than SQL metadata or a numerically caught-up PLSN alone. All-fork/DDL coverage and every interrupted installation remain conditional. Data-group admin API coverage differs from membership-engine existence. [Scope][membership-scope].


**RDL contents:** `raft_journal_encode` serializes operation, descriptor payload and `hex`. `RAFT_OP_PARWAL` requires a valid descriptor and matching-size hex bytes; the complete envelope goes to `rdl_append`/`rdl_append_follower_ingress`. Thus RDL stores a hex-encoded copy of physical ParWAL bytes, not just a pointer into another file. Control entries may have no `hex`; separate ingress evidence does not become an additional Raft entry. [Encoding][entry-encode], [storage][entry-store].

## Control apply clarification: cursor versus SQL visibility

`ctrl_apply_finish` protects applied-cursor publication; it does not postpone SQL execution until the callback. In the PG16 baseline, `ProcArrayEndTransaction` precedes the XACT_EVENT_COMMIT callback. With `synchronous_commit=off`, the extra native WAL flush and cursor advancement occur after that ProcArray exit; SQL effects cannot be promised to become observable only after callback flush. Ownership/commit-index guards and fencing are established, not atomic SQL/RDL/hardstate publication. [Native order][pg-callback-order], [callback][apply].

## Fresh authority and resolving an absent decision

The implementation has a ReadIndex-style `group_read_barrier_probe`: current-term barrier → sampled committed floor/configuration → new heartbeat RPCs from this call → old/new voter majorities → term/config/floor recheck. Cached match indexes cannot replace those replies. The public SQL wrapper requires superuser and standalone autocommit. This is an implemented group-level mechanism, not proof of an automatic linearizable contract for every SELECT with its TSO snapshot/locks. [Probe][read-probe], [public API][read-api].

The DTX command path gets a fresh quorum, then serializes the request and rechecks evidence. `dtx_settle_captured_prefix` additionally agrees the entire previously captured prefix before interpreting an absent decision as ABORT or choosing COMMIT: a once-per-term no-op is insufficient for a later pending decision. This internal request/outcome protocol is not general arbitrary-SQL deduplication. [Decision settlement][decision-settle], [command caller][command-quorum].

## Mixed-write scope

The PREPARE path warns about mixed managed/unmanaged shard relations rather than making them atomic under one verdict. Ordinary tables outside the touched set are not covered by that diagnostic at all. Managed-branch guarantees therefore do not cover arbitrary mixtures of SQL effects, native metadata and shard data. [Executable warning and scope][mixed-scope].

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[apply-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L21340-L21365
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[baseline-end]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L980-L1125
[buffer-patch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0002-flushbuffer-lsn-exempt-hook.patch#L1-L65
[capture]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L173-L241
[checkpoint]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_checkpoint.c#L220-L278
[control-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26332-L26450
[current-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16035
[flush]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2533-L2607
[follower]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20580
[hardstate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4162-L4237
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[membership]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L291-L310
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[mvcc]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L524-L595
[old-comment]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_apply.c#L328-L458
[pre-record]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0004-pre-record-commit-hook.patch#L24-L84
[prepared]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L427-L460
[proof]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3920
[rdl]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798
[replay]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L3310-L3441
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[prepare-wrapper]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L167-L188

[prepare-prefix]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L335-L382

[prepare-drain]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2119-L2143

[mixed-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L354-L372

[capture-epoch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L7280-L7345

[data-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26332-L26414

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[read-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26529-L26554

[decision-settle]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32256-L32298

[command-quorum]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L38505-L38543

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

[projection-dispatch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12785-L12840

[projection-data]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3002-L3072

[projection-setter]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/raft_boundary.c#L3145-L3182

**The divergence marker has its own persistence chain.** `ShardMarkDiverged` serializes installation with storage/conflict-replay transitions. Its writer requires `fsync=on`, writes an exclusive temporary file, syncs the file, performs durable rename and directory sync. A successfully installed marker therefore does not roll back with SQL ABORT. It is installed after an observed replication error, not as a general pre-modification intent; it does not prove that every crash after a page change leaves a marker. Nor does it repair pages. [Caller/locks][divergence-marker], [file protocol][divergence-sync].

**The automatic query gate differs from a fresh quorum barrier.** `ShardGuardCheckPlan` invokes `ShardReplicaAccessGate` for relation entries in the plan rtable; a pure SELECT may first wait for ingress reconciliation. On the inspected managed-shard path, `ShardLeaderGate` uses rendezvous callbacks to check local role/readiness and `service_ready_term == current term`. In the warm path this reads locked local state rather than issuing a new `group_read_barrier_probe` network quorum for every SELECT. The service term is published after successful promotion/catch-up checking. Cold restoration, overrides and other SQL paths have separate conditions. This establishes a local service gate, not ReadIndex or complete snapshot/lock semantics. [Query caller][query-access-caller], [gate][local-service-gate], [role state][local-role-state], [service getter][service-check], [publication][service-publish], [wiring][role-hook-wiring].

[divergence-marker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4925-L4975

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[query-access-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L473-L498

[local-service-gate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L795-L870

[local-role-state]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31203-L31260

[service-check]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31367-L31383

[service-publish]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L17713-L17735

[role-hook-wiring]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1103-L1118
