# polardb/PolarDB-for-PostgreSQL: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `92b47e57851bb29b58d3b5afb6c44751588122be`. Focused source review; complete lifecycle audit remains unfinished.

The [architecture map](architecture-overview.md) shows the two streams. The [six-question analysis](#six-question-analysis) connects them to SQL, recovery and operations. The existing [durability trace](#new-finding-metadata-flush-is-not-durable-sync) records a separate term and vote storage gap.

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

## Six-question analysis

These are source findings unless marked as vendor documentation, inference or unknown. The [brief](analysis-brief.md) gives shorter answers. The [experiments](experiments.md) test limits of the findings.

### 1. Consensus and WAL

The [two streams](architecture-overview.md#1-two-streams) can advance independently. Physical WAL receipt or write does not prove flush. On the follower, `issue_xlog_fsync` precedes publication of flush progress. The normal descriptor append checks that progress before writing its log entry. The batch flush precedes its reply. The result gives the last appended index and flags an incomplete append. The [prior byte ACK trace](#physical-byte-ack-and-pg-barrier) identifies the alternate paths that still need proof.

The leader uses the quorum match index, subject to forced synchronization and the default current-term check. The follower bounds advertised commitment by its local log head. The [advance thread](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1489-L1507) obtains the LSN and timeline at the committed index. It writes commit metadata and publishes the valid position for the PostgreSQL waiters. The metadata write has the [durability limit described above](#new-finding-metadata-flush-is-not-durable-sync). An index is not an LSN. Acknowledgement of a descriptor is not physical redo.

The ordinary synchronous branch calls `XLogFlush` before it changes commit status. The [local flush path](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L3094-L3103) wakes WAL senders after lock release and before the DMA wait. The [already-flushed branch](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2973-L2982) still checks consensus. The [DMA helper](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13797-L13827) waits or exits the process on failure. In the [commit branch](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1303-L1307), the condition and wait are:

```c
	if ((wrote_xlog && markXidCommitted &&
		 synchronous_commit > SYNCHRONOUS_COMMIT_OFF) ||
		forceSyncCommit || nrels > 0)
	{
		XLogFlush(XactLastRecEnd);
```

Permanent buffer writes use the page LSN. A transaction can have a page whose WAL has reached agreement while its later commit record has not. This protects the WAL needed by the page. It does not publish the transaction. Conversely, a committed WAL position alone cannot prove a fresh snapshot is authoritative or that all local commit publication is complete. Native SyncRep can run later; see [replication modes](#5-replication-and-wait-modes).

On the follower, the [streaming recovery wait](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13509-L13517) continues while `consensusCommittedUpto <= RecPtr`. Received WAL alone does not permit that read. Recovery can change source on a role change. Startup loads the saved consensus position and checks replay and backup completion before promotion. Consensus suffix truncation and WAL reset can discard divergent log data. They do not undo arbitrary changes to relation files. **Unknown:** a complete proof of pre-promotion ancestry, all page writers and bounded rejoin after an archive outage.

**Sources:** [From follower disk to committed WAL](../../polardb.md#2-from-follower-disk-to-committed-wal), [SQL and pages](../../polardb.md#3-sql-visibility-and-page-writes), [replay and rejoin](../../polardb.md#6-replay-and-rejoin).

### 2. Client failover

X-Paxos elects from consensus log history. The role adapter signals PostgreSQL, which can terminate old backends on demotion. Election, cessation of SQL service on the old primary, and first successful write on the new primary are separate events. The inspected path supplies no per-snapshot authority proof during that interval.

Bundled libpq can test `transaction_read_only` on a new connection and try the next host for `target_session_attrs=read-write`. The driver or pool must open the connection again. An existing backend, its open transaction and its session state do not move. A failed DMA wait can end the process without a normal abort or success reply. A dropped connection after COMMIT can also hide a successful result. The application must resolve an unknown outcome before it repeats a non-idempotent operation.

**Sources:** [Role transition](../../polardb.md#4-election-and-leadership-change), [bundled libpq and unknown outcome trace](../../polardb.md#9-four-architecture-questions), [user experience](user-experience.md).

### 3. Initial state and catch-up

The cluster tool copies a primary's physical base backup to a data follower. The backup includes consensus files after `pg_control`; the tool initializes DMA metadata before startup. A remote tool path streams WAL into a separate tar file with the base image. A separate empty learner initialization uses `initdb` and does not copy user data. That path is not a data-follower restore.

Redo uses the checkpoint redo pointer or the record after the checkpoint, as applicable. A DMA data node looks for the initial checkpoint in local WAL. For catch-up it starts streaming from the greater of the received position and the requested record position. It selects a timeline from history, adjusts at a switch, and rounds the request down to a segment start. It still applies the [streaming replay barrier](#1-consensus-and-wal).

**Unknown:** whether the copied consensus files and physical backup always describe a compatible prefix across changes of term or timeline. The fragments do not prove that the slot, archive and descriptor purge policy retain all required history during interrupted installation. If required WAL is already recycled, the sender reports an error. Use a matching archived copy or a newer valid base image and its WAL. Do not equate backup completion with voting eligibility.

**Sources:** [Initial state and catch-up trace](../../polardb.md#9-four-architecture-questions), [recovery path](../../polardb.md#6-replay-and-rejoin), [administrator recovery](admin-experience.md#3-recovery-and-manual-work).

### 4. Live membership

The automatic add path first adds a learner. It allows one automatic promotion at a time. The leader requests promotion when match-index lag is within half the configured limit. The add check rejects a missing learner or lag beyond the full limit. This threshold concerns descriptors, not replay or SQL availability.

The leader replicates a configuration entry and waits for application. The leader and follower apply the change as commit progress reaches the entry. A promoted learner starts its election timer after installing the configuration. The inspected quorum code uses one voter set. It does not show simultaneous old and new majorities. With default rules, two available voters in a three-voter set can remove the failed voter. The resulting two-voter quorum requires both. An offline removed voter cannot observe its removal immediately. Forced synchronization can block a change. For planned leader removal, transfer leadership first; the separate transfer path checks catch-up. Removal alone does not establish a safe transfer.

An administrative timeout can leave an entry pending. Promotion can finish after the automatic-add caller times out. Startup scans for pending entries, and a conflicting suffix can abort one. Read the actual set and pending progress before retrying. **Unknown:** the complete transition safety contract under partition and power loss, including whether every stale member is denied service.

**Sources:** [Membership implementation](../../polardb.md#5-membership), [failure during reconfiguration and leader transfer](../../polardb.md#9-four-architecture-questions), [metadata sync gap](#new-finding-metadata-flush-is-not-durable-sync).

### 5. Replication and wait modes

| Mode or configuration | WAL transfer | Acknowledgement and wait |
| --- | --- | --- |
| DMA data nodes, ordinary synchronous XID commit | Modified PostgreSQL physical walsender and walreceiver; X-Paxos sends descriptors separately. No logical replication or SQL shipping in this mode. | Receiver flush precedes normal descriptor ACK. X-Paxos publishes a quorum position. Primary `XLogFlush` waits before commit status. A configured native SyncRep wait is separate and later. |
| DMA data nodes, SQL `synchronous_commit=off` | Same two transports. The WAL writer can trigger agreement after local flush. | Unless a condition forces a synchronous flush, the backend uses its asynchronous transaction-status path. Native SyncRep returns early. Early client success is an inference from this path; build-specific visibility needs a runtime check. |
| Library `consensusAsync_` enabled | A distinct X-Paxos library option. SQL `synchronous_commit` does not select it in the traced paths. | A leader wait can use the local synced index. The current-term commit check is skipped. The inspected integration does not establish that DMA enables this option. |
| Forced synchronization | Same streams. | A configured forced match index can lower the quorum candidate when the leader's force-sync condition is active. Ordinary majority availability does not establish progress in this case. |
| Logger | Vendor-documented physical WAL receipt without application to data pages. | A logger does not prove another data copy or SQL readiness. The library startup receives its mock start index. Normal data-voter ancestry and ACK findings do not cover every logger/mock path. |
| DMA off | No DMA-specific wait from the data-node branch. | Native PostgreSQL replication is separately configurable. The native baseline does not provide a DMA barrier. |

**Sources:** [SQL, native SyncRep and library async branches](../../polardb.md#3-sql-visibility-and-page-writes), [forced commit index and current-term check](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2724-L2745), [logger definition](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/doc/polardb/ha_paxos.md#L9-L11), [logger startup argument](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L896-L908), [DMA default](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/utils/misc/guc.c#L987-L1002), [native baseline](../../postgresql-synchronous-replication.md#1-what-the-baseline-provides).

### 6. Log unit, producer and apply

The descriptor has a consensus term, index and operation. It holds a WAL end position and timeline, optional variable payload size and offset, reserved space and a CRC. Normal entries and no-ops use fixed payloads. Configuration data can use the variable payload. A no-op or a configuration entry can preserve the last WAL position. Thus the index can advance without a higher LSN. An entry need not represent one WAL record or one transaction.

SQL runs on the primary first. PostgreSQL generates physical WAL. The DMA append thread checks the role and WAL term and uses a newly flushed position to produce a normal entry. The leader adapter relies on this producer. The normal follower adapter makes an explicit local WAL check before it appends the entry. The [numeric term, LSN and timeline test](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1535-L1546) is evidence of a gate, not a byte-for-byte history comparison.

Agreement selects a WAL prefix through the separate position log. It therefore affects the authoritative data history as well as control state, though the consensus payload does not contain WAL bytes. Applying a position publishes progress for waiters and recovery; applying a configuration entry changes X-Paxos state. PostgreSQL then performs physical redo from its WAL files. It does not materialize WAL from the descriptor or execute the original SQL again. See [progress positions](architecture-overview.md#2-progress-positions).

**Sources:** [Producer and format](../../polardb.md#1-from-wal-to-a-consensus-entry), [byte check and publication](../../polardb.md#2-from-follower-disk-to-committed-wal), [configuration apply](../../polardb.md#5-membership).
