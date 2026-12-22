# xinrongpeng14-web/shardpg: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Focused source review; complete lifecycle audit remains unfinished.

## Scope and authority

PG16/Citus multi-group experiment. Group 0 control consensus and data-group physical histories are different authorities. RDL event log stores descriptors and ingress evidence bound to cluster/group/generation/node/local incarnation; native pg_wal, ParWAL bytes, relation files, shard transaction status and SQL projections are separate durable states. Ingress evidence is not a Raft entry and cannot by itself advance commit. The provided PG patches and optional native prepared-finish hook alter the contract; stock PG plus the extension is not equivalent.

Sources: [pg-raft-src/include/raft_durable_log.h:1–114](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L114).

## Physical and descriptor durability

RDL write_event writes header and payload then fdatasync before publishing event offset; uncertain write can poison the journal. Commit is another durable event. Hardstate uses temp/sync/rename/directory-sync. Follower commitment is capped at entries matched by this request, not unrelated local tip; election freshness is term then index and commit requires current term. These facts establish selected Figure 2 boundaries. They do not establish that every physical bytes/descriptor consumer retains identical history across all ingress races: that complete concurrency audit is still open.

Sources: [pg-raft-src/src/raft_durable_log.c:1730–1798](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798), [pg-raft-src/src/raft_consensus.c:4162–4225](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4162-L4225), [pg-raft-src/src/raft_consensus.c:15976–16031](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16031), [pg-raft-src/src/raft_consensus.c:20529–20558](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20558).

## Native callbacks and prepared outcome

PartWALXactCallback PRE_COMMIT emits fileset/freeze updates then PartWALFlush(...,true). PRE_PREPARE instead calls PartDistDtxPrePrepare: DATA/PREPARE prefix must reach quorum before native EndPrepare; it must not emit a committed marker because rollback remains possible. Utility interception captures gid before PREPARE and calls PartDistDtxOnFinishPrepared before COMMIT/ROLLBACK PREPARED. Coordinator-driven shardpg_fc_ branches use canonical timestamp/decision, avoiding a fresh local timestamp. Matching kernels defer verification until locking original GXACT; older kernels use pre-utility refusal. dtx_pending_apply_verdict first replicates verdict to each shard quorum or verifies moved branch replay, then calls ShardXidDecisionWrite for terminal status. Failed delivery returns false and retains pending state. Thus native prepared state, coordinator decision and shard visibility are three distinct stages.

Sources: [pg-partdist-src/src/pg_partdist.c:173–241](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L173-L241), [pg-partdist-src/src/pg_partdist.c:590–615](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L590-L615), [pg-partdist-src/src/dtx/dtx_participant.c:427–460](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L427-L460), [pg-partdist-src/src/dtx_pending.c:1332–1385](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385).

## Projection, restart and membership

Control SQL projection uses a term fence. Current `ctrl_apply_finish` first observes SQL COMMIT, flushes `XactLastCommitEnd`, then advances shared `last_applied` under the ownership guard; abort/prepare do not advance it. The early-cursor rollback comment in `raft_apply.c` is historical, not the current publication order. Post-commit errors fence the group; idempotent restart across SQL effects, RDL and hardstate remains a separate proof obligation. Membership module separates appended/effective from committed configuration, requires old and new majorities; admin capability currently establishes control-group change, not automatic physical admission for arbitrary data groups. An RDL snapshot is not a relation-files baseline. The producer/replay/admission addenda below establish staged maintenance-baseline and resumable admission source ordering. Physical transport/fork coverage, concurrent errors and integration fault tests remain incomplete; ACTIVE admission does not grant a vote.

Sources: [pg-raft-src/src/raft_apply.c:328–458](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_apply.c#L328-L458), [pg-raft-src/src/raft_membership.c:291–308](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L291-L308), [pg-raft-src/src/raft_membership.c:545–585](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585), [pg-raft-src/src/raft_consensus.c:1820–1838](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838).

## State ownership and recovery

| State and owner | Durability | Mutation / allowed regression | Recovery / snapshot |
| --- | --- | --- | --- |
| Hardstate; group owner | Temp/sync/rename/dirsync | Term/vote per group | Group reload; identity fences |
| RDL; journal owner | Event fdatasync; poison on uncertain error | Entries, ingress, commit distinct | Scan with identity, no blind cursor reuse |
| ParWAL/physical/shard clog | Separate physical and verdict persistence | DATA/PREPARE before terminal verdict | Pending decision retry; staged baseline source path traced below, runtime installation untested |
| SQL projection/applied cursor | SQL COMMIT + native WAL flush before cursor | Abort does not advance; post-commit error fences | Retry after effects but before saved cursor requires idempotent recovery |

## State and crash windows

Ownership and durability are separate: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state and PGDATA are not one atomic write. Losing volatile cursors is safe only when recovered from authoritative history. The table records the limits of established evidence.

| Requirement → path | Persistence/error/restart → evidence status |
| --- | --- |
| Durable RDL → event fsync | Module restart/error tests pass; PG integration partial|
| Prepared verdict → shard quorum → clog | Established source ordering; complete GXACT restart partial|
| SQL projection → last_applied | Post-commit flush/cursor guard; complete restart composition unproved|
| Physical baseline → membership | OPEN/END/checkpoint/admission source ordering traced below; transport/fork/concurrency/runtime limits remain|

## Q1–Q20 answers

| Q | Mechanism or boundary |
| --- | --- |
| Q1 | Native WAL plus partition stream |
| Q2 | RDL index and physical PLSN separate |
| Q3 | Term plus generation/incarnation |
| Q4 | Hardstate/RDL/ParWAL/SQL projections |
| Q5 | Descriptors, ingress and txn markers distinct |
| Q6 | Current-term commit + data-group identity-bound OP_NOOP; capture requires a committed epoch. |
| Q7 | Patched WAL/buffer hooks; dedicated native consensus rmgr not established in this review. |
| Q8 | RDL term/index reconstruction is separate from a native WAL-position term map. |
| Q9 | Snapshot alone not physical baseline |
| Q10 | Request-matched commit cap |
| Q11 | Ingress/repair fences; full physical repair incomplete |
| Q12 | Capture checks last-commit+pending_ingress < capacity-2; this does not bound native WAL/PGDATA divergence or repair time. |
| Q13 | No measured repair costs |
| Q14 | Custom partition storage; full persistence proof partial |
| Q15 | Maintenance baseline/admission receipt established; transport/fault tests partial |
| Q16 | Shard verdict gates distinct from native MVCC |
| Q17 | Fresh group quorum read barrier implemented; arbitrary SQL snapshot/lock composition remains unproved. |
| Q18 | Applied cursor follows callback flush; SQL ProcArray exit precedes the callback: separate publication points. |
| Q19 | Read/lock interactions not fully traced |
| Q20 | Epoch barrier plus settlement of the entire captured decision prefix; separate RDL, not a native-WAL-only design. |

## Validation and incomplete coverage

Rerun: `test_raft_durable_log.py`, 2 tests passed (2026-12-18), isolated C module; neither PG integration nor power loss. Earlier-run results remain in README. Full PG16/Citus build, physical baseline install, data-group admission and concurrent prepared recovery were not executed. Subsequent source-only addenda below trace the baseline producer/replay/admission ordering.

[Brief dossier and previously checked sources](README.md).

## Physical learner admission has an actual durable proof path

data_learner_baseline_read verifies fixed file size, regular/single-link/no-symlink identity, both checksums, system/node/cluster/group/generation/incarnation, invitation index/term/request, baseline index/PLSN bounds, and that imported commit/PLSN cover the baseline end. It syncs the proof file and datadir and rechecks named inode. Creation writes an exclusive nonce temp, syncs it, renames and syncs datadir; interrupted temps are retained but are not authority. Admission requires ACTIVE replica, anchored local history and baseline catalog match. Catalog inspection takes ConditionalLockRelationOid(AccessShareLock), returning EAGAIN rather than reversing lock order with the baseline emitter. It checks durable checkpoint>=import_plsn, fileset mappings and baseline_durable=true against recovered catalog state. Thus learner admission is more than numerical catch-up, but these proof checks do not themselves establish the entire physical import writer/restart path. Data groups use membership protocol state, while raft_membership_change_supported still enables admin changes only for control group 0.

[pg-raft-src/src/raft_consensus.c:3705–3795](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3795), [pg-raft-src/src/raft_consensus.c:3798–3920](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3798-L3920), [pg-raft-src/src/raft_consensus.c:1820–1838](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838).

## Baseline producer, replay and resumable admission

The baseline producer is a maintenance protocol, not an online fuzzy snapshot. shard_baseline_emit → ShardBaselineEmitEx refuses a statement with an assigned XID/prior writes, obtains AccessExclusiveLock (30s bounded acquisition), stabilizes heap/index/TOAST fileset and registers files before capturing FPI. It drains older captured WAL before FULL, establishes native WAL ordering, emits targeted FULL/CTRL, drains, emits chunked full-page images, drains again, exports shard allocator/vacuum/CLOG and SHARD_MVCC identity, then emits matching END only if capture-loss epoch stayed unchanged. Error preserves divergence/incomplete state; END emission alone does not clear a source divergence marker. Targeted FULL truncates only the designated target; other replicas retain pages.

On the replay side FULL writes durable OPEN before truncation, END writes END_SEEN rather than COMPLETE. Replay checkpoint flushes relation buffers, smgrimmedsyncs existing forks, EnhancedClogSyncs decisions, persists allocator/reclamation metadata and XID-map/cursor checkpoint (strict file sync → rename → directory sync). Only afterward ReplayBaselineFinalizeIfDurable writes COMPLETE and clears pending. Restart uses checkpoint at/after baseline, otherwise starts at base-1 so FULL is consumed; a retained OPEN/END_SEEN keeps incomplete copies fenced. This is a concrete pages/status/cursor/publication ordering, not merely a marker named snapshot.

Learner import remains never-voted STAGING: authenticated origin and exact retained prefix are checked; RDP import persists minimum reader capability/origin, entries, commit and config checkpoint without granting physical/replay progress. Physical inventory is independently checked. Admission requires matching committed FULL/END, replay_catchup through import_plsn, catalog/baseline proof, then durable admission receipt before history/seen/hardstate and ACTIVE publication. Resume checks the same receipt and frozen prefix rather than importing a different history after a crash. It restores durable hardstate/log before opening a live group slot. Return explicitly says voting_granted_by_this_operation=false and source_cleanup_allowed=false. Thus ACTIVE local admission is not a voter change or permission to delete the donor. Exact physical transport/redo coverage, concurrent errors and every supported relation fork still need integration tests; this trace does not certify the whole data-group protocol.

[pg-partdist-src/src/wal/shard_fileset.c:844–920](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920), [pg-partdist-src/src/wal/shard_fileset.c:980–1125](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L980-L1125), [pg-partdist-src/src/replay/replay_worker.c:2233–2278](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L2233-L2278), [pg-partdist-src/src/replay/shard_replay.c:2200–2245](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L2200-L2245), [pg-partdist-src/src/replay/shard_replay.c:2620–2643](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L2620-L2643), [pg-partdist-src/src/replay/shard_replay.c:3310–3441](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/shard_replay.c#L3310-L3441), [pg-partdist-src/src/replay/replay_checkpoint.c:220–278](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_checkpoint.c#L220-L278), [pg-raft-src/src/raft_consensus.c:28155–28210](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28155-L28210), [pg-raft-src/src/raft_consensus.c:28345–28545](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545), [pg-raft-src/src/raft_data_prefix.c:159–204](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_data_prefix.c#L159-L204).

<a id="static-2026-12-22"></a>

## Static deepening, 2026-12-22

The current control-apply path is clarified: a historical early-cursor/SQL-rollback comment cannot replace inspection of `ctrl_apply_finish`. Current callback flushes native commit WAL before cursor publication; follower ACK separately does not await SQL apply. See [detailed chain](commit-barrier-analysis.md) and [register](source-verification.md). [Callback][apply], [ACK][follower].

[Six-question brief](analysis-brief.md) · [Components](project-overview.md) · [Diagrams](architecture-overview.md) · [Commit/recovery chains](commit-barrier-analysis.md) · [Source register](source-verification.md) · [UX](user-experience.md) · [Administration](admin-experience.md) · [PGiraffe takeaways](design-takeaways.md).


Granularity clarification: an RDL ParWAL entry contains a descriptor and a hex copy of physical payload; ingress evidence is a separate event. [Encoder][entry-encode], [append][entry-store], [complete chain](commit-barrier-analysis.md).

## Independent recheck result

Separated ordinary COMMIT and registered/legacy PREPARE; the diagram no longer places quorum before callback entry. Checked data-group epoch admission, fresh group read quorum and DTX captured-prefix settlement. Native ProcArray exit and applied-cursor callback are separate boundaries. Mixed managed/unmanaged writes have no established common atomicity. [Details](commit-barrier-analysis.md), [batch][prepare-wrapper], [epoch][capture-epoch], [read quorum][read-probe], [SQL publication][pg-callback-order].

[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[follower]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20580

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[prepare-wrapper]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L167-L188

[capture-epoch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L7280-L7345

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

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
