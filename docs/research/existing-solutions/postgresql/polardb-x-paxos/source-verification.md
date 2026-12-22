# PolarDB X-Paxos: static source verification

English | [Русский](source-verification.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

The six Analysis Questions and PGiraffe Q1–Q20 are separate lists. Q1–Q20 remain in architecture-analysis and are not requirements imposed on another product.

**Statuses:** C — established in code; A — conditional; N — absent in the inspected path; O — insufficient evidence. Status concerns the proposition, not the entire project.

| Question / chain | Established answer | Status | Conditions | Evidence | Missing link / boundary |
| --- | --- | --- | --- | --- | --- |
| S01. Representation | WAL bytes and term/index/LSN descriptors are separate; variable operations differ. | C | Public DMA/X-Paxos; ordinary fixed entries | [Code][layout] | Special variable operations analyzed separately |
| S02. Physical ACK | Normal batch checks physical flush before descriptor flush; special modes are not certified. | C/A | Normal data-node batch; check_lsn=true | [Code][adapter] | Duplicate/cache/mock/log-only and ancestry composition |
| S03. Core wait | Fast and normal XLogFlush returns join consensus on DMA data nodes. | C/A | DMA enabled; writable data-node fast/normal XLogFlush | [Code][xlog-fast] | All async/alternate callers and bypass modes |
| S04. Failed wait | False wait result terminates process; it is not successful SQL ACK or proven rollback. | C | False result reaches critical-section failure branch | [Code][wait-fail] | Exit does not establish physical rollback or data repair |
| S05. Term/vote persistence | Write/close exists; mandatory durable sync is absent on inspected ordinary-FS path. | C/N | Inspected Linux ordinary filesystem path | [Code][meta-write] | No durable sync call: power-loss-safe metadata is not established |
| S06. Transaction status | Default CTS/CSN differs from debug CLOG; COMMITTING precedes COMMIT WAL, terminal status follows flush only in the synchronous branch; async supplies an LSN dependency. | C/A | Default ENABLE_DISTRIBUTED_TRANSACTION; debug CLOG off; synchronous/async differ | [Code][csn], [branches][commit] | All snapshot/CTS/CSN concurrency and alternate builds |
| S07. 2PC | PREPARE and finish paths have mandatory XLogFlush; full GXACT recovery is broader. | C/A | Native PREPARE/finish mandatory flush paths | [Code][prepare] | Full GXACT restart and role-change composition |
| S08. DDL / pages | FlushBuffer covered; truncate has a conditional flush; no blanket PGDATA prohibition. | C/O | Permanent-buffer path; truncate flush conditional | [Code][truncate] | Remaining SLRU/checkpoint/bulk/tablespace paths; CTS-page dependency is separately covered by S18 |
| S09. Role loss | Processed downgrade terminates PG children; host pause is not the callback. | C/A | Postmaster processes downgrade notification | [Code][pm], [relay][pg-role-relay] | Missing new leader ID/address can delay PG downgrade; arbitrary SQL-read fencing unproved |
| S10. Recovery / repair | Consensus recovery gates/truncate exist; full ancestry/page undo/install remains unproved. | C/O | Recovery wait and divergence paths invoked | [Code][recovery] | Full ancestry, physical copy validity and interrupted install |
| S11. Membership / bootstrap | Engine commands exist; no complete PGDATA admission proof or Raft-joint equivalence established. | C/O | Admitted engine configuration; normal admin commands | [Code][members] | PGDATA readiness plus interrupted membership protocol |
| S12. Purge / overrides | Normal and forced contracts differ; complete retained physical state must be checked separately. | C/O | Normal purge versus explicit force overrides | [Code][purge] | WAL retention/copy admission proof under forced deletion |
| S13. Client/read/upgrade | No complete SQL authority, lost-reply resolution, endpoint continuity or mixed-version runbook proved. | O | Only inspected public interfaces and source paths | [Code][command] | Deployment endpoint policy, SQL authority and version runbook |
| S14. Current-term certification | Ordinary leader creates kNop; commit guard checks the current term. | C/A | Default synchronous engine; outside commit-dependency recovery | [No-op][engine-leader], [guard][engine-commit] | Metadata durability and special modes remain separate |
| S15. Membership serialization | One pending kConfigureChange; timeout does not roll back the change. | C/A | Ordinary engine configuration path | [Wait/protocol][config-wait] | Full variant-specific interrupted-transition proof and PGDATA admission |
| S16. Sync / cancellation | Descriptor SLRU calls GUC-dependent pg_fsync; flush=true waiting has no ordinary cancel/deadline branch. | C/A | Writable DMA data node; fsync=on for strict storage claim | [SLRU][slru-sync], [GUC][fsync-switch], [wait][core-wait] | New-segment directory durability and operational wait policy |
| S17. Recovery source scope | Streaming gate differs from local/archive and checkpoint/initialization branches. | C/A | DMA data node; selected WAL source | [Caller][recovery-local-entry], [initialization][recovery-local-init] | Complete startup ordering with metadata recovery, promotion and SQL readiness |
| S18. Async CTS persistence | group_lsn reaches XLogFlush before CTS page write. | C/A | Valid LSN dependency; partitioned LRU; writable DMA path | [Setter][cts-lsn-update], [wiring][cts-lru-init], [writer][cts-page-write] | Concurrency of all CTS updates; visibility/read authority does not follow from page persistence |

## Assumptions and proof chains

Only pinned versions and stated modes are covered. Identity/configuration must be correct, no-sync modes excluded from strict claims, and storage must honor write/sync/rename contracts. ACK, publication, failure and restart conditions belong to specific paths rather than method names. Full chains/settings: [commit-barrier-analysis](commit-barrier-analysis.md). Components: [project-overview](project-overview.md); processes/flows: [architecture-overview](architecture-overview.md).

## What this review strengthens

Additional traces cover fast-path XLogFlush, postmaster downgrade, native 2PC and conditional relation truncate. Default fork publishes terminal CTS/CSN while debug CLOG is conditional; COMMITTING precedes COMMIT WAL. Metadata durability gap was rechecked through write/close. [Details](commit-barrier-analysis.md), [core][xlog-fast], [definitions][compile], [CTS][csn], [writer][meta-write].

## Limits and retained evidence

A diagram or twenty Q rows does not close the table's open items. The named cross-store, concurrency, identity, publication or lifecycle proofs are still required. Source alone does not establish numeric latency/throughput/RTO. Existing tests/logs were neither changed nor rerun; Figure 8 is not marked executed. Missing runtime observation does not make an implemented mechanism absent.

## Sources and protocol

Pinned source: [polardb/PolarDB-for-PostgreSQL](https://github.com/polardb/PolarDB-for-PostgreSQL/tree/92b47e57851bb29b58d3b5afb6c44751588122be). Raft.pdf provides comparative obligations (§5–§8), not a reason to rename another protocol Raft. Source inventory is pinned in the shared [manifest](../source-manifest.json).


## Independent audit: changes

Reconfirmed the metadata sync gap through the full chain. Additionally established ordinary kNop/current-term commitment, serialized membership, actual SLRU sync and cancel/deadline behavior. The dossier supports studying core integration, not claiming a complete durable consensus contract: term/vote sync and remaining storage/variant assumptions prevent that.

[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[csn]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L207-L252
[layout]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[prepare]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L1186-L1254
[purge]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1120-L1172
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[truncate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/catalog/storage.c#L266-L291
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[engine-leader]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1065-L1116

[engine-commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2717-L2778

[config-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L636-L735

[slru-sync]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_slru.c#L830-L901

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[pg-role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327

[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329

[commit-lsn-map]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1484-L1508

[cts-lsn-update]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L425-L475

[cts-lru-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L741-L755

[cts-page-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/lru.c#L1136-L1186
