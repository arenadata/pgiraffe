# polardb/PolarDB-for-PostgreSQL: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `92b47e57851bb29b58d3b5afb6c44751588122be`. Focused source review; complete lifecycle audit remains unfinished.

## Scope and two stores

Public DMA/X-Paxos branch, not closed Parallel Raft. PG WAL holds physical bytes; consensus log holds term/index/operation plus LSN/TLI and optional values. Metadata holds term/vote/configuration/commit/purge. SQL execution is native PG; consensus process appends a flushed WAL descriptor under WAL-term lock after leadership verification. Separate sequential index is not interchangeable with record-end LSN.

Sources: [src/include/polar_dma/consensus_log.h:31–86](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86), [src/backend/polar_dma/consensus_repl.c:1338–1415](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1415).

## Physical byte ACK and PG barrier

Follower walreceiver fsyncs WAL then publishes ConsensusSetXLogFlushedLSN. Batch adapter calls ConsensusLOGAppend(flush=false,check_lsn=true), waits for physical term/LSN/TLI, then ConsensusLOGFlush. Partial append returns actual index and appenderror; failed flush aborts. Leader appendWithCheck actually passes check_lsn=false and depends on flushed-point producer. Core XLogFlush calls polar_dma_xlog_commit in a critical section; failed consensus wait exits, not a successful SQL ACK. In the normal synchronous xact path this barrier precedes CLOG marking, unlike a reply-only wait. Mock-start, cache, duplicate and log-only branches still need complete ancestry/durability proof.

Sources: [src/backend/replication/walreceiver.c:1468–1492](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1492), [src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc:190–273](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L273), [src/backend/polar_dma/consensus_log.c:662–680](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L662-L680), [src/backend/polar_dma/consensus_repl.c:1517–1593](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1593), [src/backend/access/transam/xlog.c:13789–13828](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13828), [src/backend/access/transam/xact.c:1301–1316](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1301-L1316).

## New finding: metadata flush is not durable sync

Paxos onRequestVote sets votedFor_, calls setMetaData(keyVoteFor), then returns granted; the adapter routes term/vote to ConsensusMetaSetInt64(...,true). consensus_meta_flush_internal calculates CRC, opens consensus_meta O_RDWR|O_CREAT, writes and closes. It has no fsync/fdatasync/O_SYNC, temporary replacement or directory sync in this path. Caller ignores setMetaData result, but ConsensusMetaSetInt64 aborts on a detected internal write/close error. This fail-stop policy does not supply missing fsync. Thus durable-before-vote is missing on this inspected ordinary-filesystem path despite the name flush. Independently rechecked by coordinator. This is a source finding, not a power-loss experiment and not a verdict on closed products or special storage guarantees.

Sources: [src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc:1390–1417](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1390-L1417), [src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc:330–366](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L330-L366), [src/backend/polar_dma/consensus_log.c:1763–1828](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828), [src/backend/polar_dma/consensus_log.c:1903–1991](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1991).

## Crash, recovery and serving limits

Derived schedule: grant vote after close, lose host power before page-cache persistence, restart with previous valid metadata, grant another candidate in the same term. A torn in-place update may instead fail CRC and stop startup: fail-stop availability is different from recovering old valid state. Runtime reproduction remains pending. Startup recovery waits on consensus positions, handles received/committed TLI, shuts down receiver and truncates divergent WAL; promotion waits through consensus and aligns minRecoveryPoint. These hooks are real but do not alone prove arbitrary divergent heap undo. Full configuration/learner admission, purge/backup boundary, restart metadata reconciliation, SQL read freshness and client dedup remain incomplete. X-Paxos is assessed by its own variant contract, not automatically by Raft joint-consensus rules.

Sources: [src/backend/access/transam/xlog.c:13335–13471](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471).

## State ownership and recovery

| State and owner | Durability | Mutation / allowed regression | Recovery / snapshot |
| --- | --- | --- | --- |
| consensus_meta; adapter | write+close, no durable sync | Term/vote/config; no justified regression | Read+CRC; old valid state risk |
| Consensus log; adapter | Normal batch flush | Descriptor index/term/LSN/TLI | Separate from physical WAL |
| PG WAL; walreceiver | fsync before published flush | Append then checked descriptors | Startup gates/truncation; ancestry partial |
| PGDATA; PG | Native pages, modified flush | Execution before WAL quorum | Promotion/recovery gates, repair proof partial |

## State and crash windows

Ownership and durability are separate: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state and PGDATA are not one atomic write. Losing volatile cursors is safe only when recovered from authoritative history. The table records the limits of established evidence.

| Requirement → path | Persistence/error/restart → evidence status |
| --- | --- |
| Stable term/vote → metadata flush | No durable sync in inspected path; absent|
| Descriptor ACK → local WAL flush | Established batch path; alternate modes partial|
| SQL commit → core XLogFlush | Established ordinary sync path; other modes partial|
| Restart/promotion → consensus gates | Gates established; physical ancestry/repair partial|

## Q1–Q20 answers

| Q | Mechanism or boundary |
| --- | --- |
| Q1 | Native WAL plus separate descriptors |
| Q2 | Sequential consensus index and LSN/TLI |
| Q3 | Separate consensus term |
| Q4 | Metadata flush lacks durable sync |
| Q5 | Flushed positions, not one-record entries |
| Q6 | X-Paxos term lifecycle; full proof open |
| Q7 | Core DMA rather than Raft rmgr |
| Q8 | Consensus log term/index |
| Q9 | Purge/meta plus PG recovery; full snapshot proof open |
| Q10 | Physical numeric term/LSN/TLI check; ancestry partial |
| Q11 | Core divergence/promotion hooks, page proof partial |
| Q12 | No measured bound |
| Q13 | No repair cost experiment |
| Q14 | Ordinary consensus WAL flush precedes CLOG; all buffer/checkpoint page-persistence paths remain unproved. |
| Q15 | Learner/data bootstrap not fully traced |
| Q16 | Core flush barrier established |
| Q17 | No complete SQL ReadIndex proof |
| Q18 | Publication proof partial |
| Q19 | Lock/conflict proof incomplete |
| Q20 | Recovery consensus gate; term persistence gap |

## Validation and incomplete coverage

No native PostgreSQL/libconsensus build, cluster or power-loss test was run. A meaningful runtime check requires this patched PostgreSQL fork and its native X-Paxos/DMA dependencies; Cargo is irrelevant. Missing metadata fsync is established from the adapter/caller source, while the power-loss schedule remains unexecuted. Alternate append modes and full physical bootstrap/rejoin remain partial.

[Brief dossier and previously checked sources](README.md).
