# ShardPG / pg_partdist: static source verification

English | [Русский](source-verification.ru.md)

**Basis:** static source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

The six Analysis Questions and PGiraffe Q1–Q20 are separate lists. Q1–Q20 remain in architecture-analysis and are not requirements imposed on another product.

**Statuses:** C — established in code; A — conditional; N — absent in the inspected path; O — insufficient evidence. Status concerns the proposition, not the entire project.

| Question / chain | Established answer | Status | Conditions | Evidence | Missing link / boundary |
| --- | --- | --- | --- | --- | --- |
| S01. RDL / ParWAL | Descriptor plus hex copy of physical payload; identity-bound ingress; durable event before progress. | C/A | Stable identity; valid ParWAL envelope | [Code][identity], [envelope][entry-encode], [append][entry-store] | Cross-store replay/ingress races under restart |
| S02. ACK / hardstate | Follower ACK follows matched-prefix journal/hardstate, not SQL apply. | C/A | Matched RPC prefix; successful sync calls | [Code][follower] | Composition with every concurrent journal owner |
| S03. Current term / quorum | Candidate must have current term; joint quorum counts both sets. | C/A | Effective old/new membership; current term | [Code][current-term] | End-to-end data-group reconfiguration/admission |
| S04. SQL apply rollback | Callback protects the applied cursor; SQL ProcArray exit precedes the callback, with idempotent recovery separate. | C/A | Standalone apply; ownership guard; native commit flush | [Code][apply], [native order][pg-callback-order] | Idempotent recovery after SQL effect before saved cursor |
| S05. Primary physical state | Replication errors mark divergence; absence of all persistent rejected effects is not proved. | C/O | Replication error on touched managed relation | [Code][replicate] | Complete repair of every persistent rejected effect |
| S06. 2PC / verdict | Each shard verdict precedes terminal status; incomplete deliveries remain pending. | C/A | Canonical verdict and participant group available | [Code][verdict] | All interrupted GXACT/pending-outcome transitions |
| S07. Baseline / restart | OPEN/END_SEEN/checkpoint/COMPLETE and receipt stages exist; all-fork crash proof incomplete. | C/A | Maintenance lock; complete fileset; same identity/incarnation | [Code][admission] | All supported forks/lifecycle paths under interrupted install |
| S08. Membership scope | Control-group admin support is narrower than membership engine; ACTIVE is not a vote. | C/O | Control-group administrative API | [Code][membership-scope] | Data-group orchestration; admission versus voter transition |
| S09. Reads / isolation | Custom TSO visibility; SERIALIZABLE rejected; complete per-read authority composition unproved. | C/O | TSO active; supported shard tuple format | [Code][access] | Per-read authority/role-loss/snapshot composition |
| S10. Routing / session | Remote hook branch rejects; no session-migration mechanism in this path. | C/N | Local routing hook branch; Citus routing separate | [Code][router] | Full Citus route/error/retry composition |
| S11. Layout / upgrades | Provided baseline+patches do not prove all tablespaces, geometry, DDL or mixed versions. | O | Exact PG16/Citus baseline plus listed patches | [Code][patches] | Complete patched DDL/SLRU/relation lifecycle dispatch and persisted-format compatibility |
| S12. Callback ordering / PREPARE | Registered batch confirms the complete DATA/PREPARE prefix; callbacks initiate stages, not follow quorum. | C/A | First-shard registered branch; legacy separate | [Wrapper][prepare-wrapper] | Not every PREPARE has the same number of replication rounds |
| S13. Epoch / fresh authority | Capture requires a committed local epoch; fresh group read quorum is implemented. | C/A | Valid identity/config/term; explicit barrier caller | [Epoch][capture-epoch], [read quorum][read-probe] | Full arbitrary-SQL snapshot/lock composition |
| S14. Decision absence | Captured prefix is settled before interpreting an absent outcome. | C/A | Serialized DTX path | [Settlement][decision-settle] | Every internal-driver recovery/concurrency transition |
| S15. Mixed writes | Managed/unmanaged shard mixes warn; ordinary tables lie outside the touched-set diagnostic. | C/O | Inspected PREPARE path | [Scope][mixed-scope] | Common atomicity of arbitrary native/shard SQL effects is not established |
| S16. Unsupported native APIs | Bulk reset is disabled; gated native maintenance/reference/logical paths have explicit refusals. | C/N | Named APIs and active gating; custom APIs separate | [Reset][reset-disabled], [maintenance][maintenance-guard], [reference][reference-guard], [logical][logical-guard] | Do not generalize to every specialized maintenance/DDL path |
| S17. Apply meaning | Data apply updates SQL progress/DTX projection rather than performing heap redo. | C | Dedicated autocommit apply path | [Dispatcher][projection-dispatch], [data][projection-data], [setter][projection-setter] | Physical replay/checkpoint/admission cursor is checked separately |
| S18. Divergence persistence | Marker requires fsync, temp/rename/dirsync; SQL ABORT does not undo it. | C/A | Marker writer completed successfully; storage contract | [Caller][divergence-marker], [sync][divergence-sync] | Window after physical change before marker installation; complete repair separate |
| S19. Query service gate | Plan guard checks local role/readiness/service term, not a fresh quorum for each SELECT. | C/A | Managed shard; warm readiness-qualified path; no overrides | [Caller][query-access-caller], [gate][local-service-gate], [role][local-role-state], [service][service-check] | All paths/Citus plans, concurrent role loss and SQL snapshot/lock composition |
| S20. Baseline / utility scope | Baseline blocks relation access; native utility guard has a separate replica branch. | C/A | Stated baseline/utility entry path; role predicates | [Lock][baseline-lock-scope], [role branch][replica-utility] | Complete online-transfer/relation-lifecycle proof does not follow from maintenance API |

## Assumptions and proof chains

Only pinned versions and stated modes are covered. Identity/configuration must be correct, no-sync modes excluded from strict claims, and storage must honor write/sync/rename contracts. ACK, publication, failure and restart conditions belong to specific paths rather than method names. Full chains/settings: [commit-barrier-analysis](commit-barrier-analysis.md). Components: [project-overview](project-overview.md); processes/flows: [architecture-overview](architecture-overview.md).

## What this review strengthens

The current control-apply path is clarified: a historical early-cursor/SQL-rollback comment cannot replace inspection of `ctrl_apply_finish`. Current callback flushes native commit WAL before cursor publication; follower ACK separately does not await SQL apply. See [detailed chain](commit-barrier-analysis.md) and [register](source-verification.md). [Callback][apply], [ACK][follower].

## Limits and retained evidence

A diagram or twenty Q rows does not close the table's open items. The named cross-store, concurrency, identity, publication or lifecycle proofs are still required. Source alone does not establish numeric latency/throughput/RTO. Existing tests/logs were neither changed nor rerun; Figure 8 is not marked executed. Missing runtime observation does not make an implemented mechanism absent.

## Pinned dependencies

PG baseline is `postgres/postgres@e9067809ee722ed18152baed2191eaf92d770b29` (16.14); Citus gitlink is `ad266a2c0a3c9bdab1426ed33d1bc2d9a7d74f45`. Separate complete source copies were obtained in research-cache; the original empty gitlinks were not populated. PG baseline is read together with the supplied patches, not treated as an already built fork. Archive hashes and origin URLs are stored beside the separate copies. [Declared baseline][dependency-base].

## Sources and protocol

Pinned source: [xinrongpeng14-web/shardpg](https://github.com/xinrongpeng14-web/shardpg/tree/4f4e5453497d6eed1a7fa5944cda488f1e6429fa). Raft.pdf provides comparative obligations (§5–§8), not a reason to rename another protocol Raft. Source inventory is pinned in the shared [manifest](../source-manifest.json).
PG16.14/Citus baselines were obtained separately at gitlink commits; original empty gitlinks remain unchanged. Patches were read as product code; native baseline is not presented as an already built patched fork.


## Independent audit: changes

Corrected callback ordering in diagrams and separated batched PREPARE. Confirmed data-group epochs, fresh group read quorum and captured-DTX-prefix settlement. Weakened the interpretation of the post-COMMIT callback as first SQL publication; clarified mixed-write scope. The dossier supports mechanism selection/comparison; full SQL/RDL/ParWAL recovery composition remains separate.

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[current-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16035
[follower]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20580
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868
[router]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/router/write_router.c#L119-L179
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[dependency-base]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88

[prepare-wrapper]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L167-L188

[capture-epoch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L7280-L7345

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[decision-settle]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32256-L32298

[mixed-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L354-L372

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

[maintenance-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2679-L2755

[reference-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L259-L274

[logical-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L551-L573

[reset-disabled]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32001-L32013

[projection-dispatch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12785-L12840

[projection-data]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3002-L3072

[projection-setter]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/raft_boundary.c#L3145-L3182

The repeat audit traced the divergence-marker file protocol and automatic query service gate; baseline locking and role-specific utility scope are also explicit in UX/admin. [Details](commit-barrier-analysis.md).

[divergence-marker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4925-L4975

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930

[query-access-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L473-L498

[local-service-gate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L795-L870

[local-role-state]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31203-L31260

[service-check]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31367-L31383

[service-publish]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L17713-L17735

[role-hook-wiring]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1103-L1118

[replica-utility]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2582-L2668
