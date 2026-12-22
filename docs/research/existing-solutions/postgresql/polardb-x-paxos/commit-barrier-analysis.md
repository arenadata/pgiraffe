# PolarDB X-Paxos: Consensus barrier, PostgreSQL and recovery

English | [Русский](commit-barrier-analysis.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

<a id="mechanism"></a>
## 1. Conceptual mechanism

**On the writable DMA data-node path, `XLogFlush` waits for the corresponding consensus LSN.** Local WAL flush publishes progress to DMA; under the WAL-term lock, producer checks leadership and appends a flushed-position descriptor. A follower must hold physical WAL before its descriptor counts as durably accepted. PG streaming recovery separately waits for selected history; local/archive and initialization have their own conditions. [Fast path][xlog-fast], [normal return][xlog-end], [producer][producer], [ACK adapter][adapter].

```text
PG SQL → WAL bytes → local WAL flush → flushed LSN/TLI
 → DMA / X-Paxos descriptor → peer physical-WAL check + descriptor flush
 → consensus committed position → XLogFlush returns
 → terminal transaction status → ProcArray exit → client reply
```

This describes the ordinary data-node path with DMA enabled, correct storage and the corresponding synchronous transaction path. Term/vote durability has a separate established gap below; the diagram is not a full safety proof.

## 2. Logs and positions

| State | Contents | Separate obligation |
| --- | --- | --- |
| PG WAL | This fork's physical bytes | LSN/TLI and required-prefix availability |
| Consensus log | term/index/op + LSN/TLI or variable payload | Descriptor must name the right bytes |
| consensus_meta | term/vote/config/commit/purge/mock state | Crash-safe term/vote persistence |
| PGDATA | Pages, CTS/CSN status, control/recovery state | Repair effects of rejected history |

An ordinary entry may describe one flushed position covering many records. Fixed and variable operation types cannot be called one SQL command or full WAL-record payload without checking type. Raft index is not WAL LSN; a numerically higher timeline does not prove ancestry. [Layouts][layout], [byte predicate][byte-check].

## 3. Physical bytes → ACK chain

Walreceiver calls `issue_xlog_fsync` and publishes `ConsensusSetXLogFlushedLSN`. Batch adapter appends with `check_lsn=true`, checks physical term/LSN/TLI and flushes consensus log before return. Partial append returns the actual index; log-flush failure aborts. Leader `appendWithCheck` actually passes `check_lsn=false`, relying on a producer of already-flushed positions. A function name does not describe both paths. [Receiver][wal-flush], [adapter][adapter], [physical check][byte-check], [append check][descriptor-check], [producer][producer].

The predicate numerically compares physical term/LSN/TLI. Identical ancestry and every cache/duplicate/mock/logger branch do not follow from that predicate alone. These modes cannot automatically inherit a strict ACK contract.


**Index → WAL LSN mapping:** the consensus loop reads the entry at the new committed index, writes `CommitIndexMetaKey`, publishes LSN/TLI through `ConsensusSetSyncedLSN`, then wakes PG waiters. This is a separate stage between engine commitment and `XLogFlush` completion. Commit metadata uses the same writer without mandatory sync; mapping does not resolve metadata durability. [Mapping][commit-lsn-map], [waiters][core-wait].


## 4. PG transaction, buffer and special paths

Both the already-flushed fast path and normal `XLogFlush` return invoke consensus waiting on a DMA data node. A local flush cursor alone cannot bypass it. Waiting uses PGPROC queue/condition variables; failure calls `_exit(1)` rather than successful commit or ordinary rollback. Client outcome may remain unknown. [Fast path][xlog-fast], [normal][xlog-end], [wait queue][wait], [failure][wait-fail].

| Path | Established ordering | Limit |
| --- | --- | --- |
| Ordinary synchronous COMMIT | WAL COMMIT → modified XLogFlush → terminal CTS/CSN → ProcArray | `off` can choose async path; debug CLOG differs from default CTS |
| BM_PERMANENT FlushBuffer | XLogFlush(pageLSN) → smgrwrite | Recovery/all non-buffer paths need separate analysis |
| PREPARE | Mandatory XLogFlush → MarkAsPrepared → optional native SyncRep | DMA waits earlier than SyncRep |
| COMMIT PREPARED | Mandatory XLogFlush → terminal status → SyncRep | Full distributed GXACT protocol is not this single caller |
| ABORT PREPARED | Mandatory XLogFlush → abort status → SyncRep | Ordinary SQL abort is not physical undo |
| RelationTruncate | This version conditions XLogFlush on `fsm || vm` | Not universal protection of every truncate |

[COMMIT][commit], [ProcArray][procarray], [buffer][buffer], [prepare][prepare], [finish][finish], [abort][abort-prepared], [truncate][truncate].

Default fork enables `ENABLE_DISTRIBUTED_TRANSACTION` and disables debug CLOG. `CTSLogAssignCommitTs` marks COMMITTING/assigns CSN before COMMIT insertion. In the synchronous branch terminal CTS follows `XLogFlush`. The asynchronous branch instead calls `CTSLogSetCommitTs` with `XactLastRecEnd` as an LSN dependency without that wait; it cannot be included in a “terminal status only after quorum” contract. [Both branches][commit]. Thus transaction metadata can change before the barrier. No blanket proof covers all SLRU/checkpoint/bulk/table-AM, temporary/unlogged or external-tablespace paths from one FlushBuffer trace. [Definitions][compile], [early caller][commit-early], [CTS][csn].

**The async CTS LSN dependency reaches the page writer.** `CTSLogSetCSN` retains the commit LSN in `group_lsn`; `CTSLOGShmemInit` wires these groups into the partitioned LRU. Its `LruPhysicalWritePage` finds the page maximum valid LSN and calls `XLogFlush` before the file write. On a writable DMA data node that call re-enters consensus waiting. This establishes a persistence dependency for this CTS-page path, not delayed SQL visibility/reply for async COMMIT or a blanket proof for all SLRUs/concurrent updates. [Setter][cts-lsn-update], [wiring][cts-lru-init], [page writer][cts-page-write].

## 5. Term/vote metadata: established boundary

`onRequestVote` sets votedFor and invokes setMetaData before replying. Adapter passes flush=true to `ConsensusMetaSetInt64`. Actual `consensus_meta_flush_internal` computes CRC, opens O_RDWR|O_CREAT, writes and closes; this chain contains no mandatory fsync/fdatasync/O_SYNC, temporary replacement or directory sync. Detected write/close failure aborts. Fail-stop on a detected error does not supply stable-before-vote. [Vote][vote], [adapter][meta-adapter], [API][meta-api], [writer][meta-write].

This is a source-derived ordinary-filesystem limit. Power loss may leave old valid state or a torn CRC-invalid file; actual outcomes were not exercised. Other local guards cannot become a complete Raft/X-Paxos safety proof under this assumption.

## Clarification: current-term certification and membership

Ordinary `becameLeader_` creates `kNop`; the adapter supplies a zero position payload and `replicateLog_` assigns the current term. A zero LSN inherits the preceding log position. `tryUpdateCommitIndex_` chooses a quorum match index and, in ordinary mode, requires `entry.term == currentTerm_`. A committed current-term no-op can therefore commit an inherited prefix indirectly: a concrete Figure 8 analogue. Commit-dependency recovery takes a separate branch, which this statement does not certify. This is a consensus-log record, not a native PG WAL term record. [Leader][engine-leader], [empty entry][engine-empty], [term assignment][engine-replicate], [commit guard][engine-commit].

Membership uses a serialized `kConfigureChange`, not an established implementation of the paper's old/new joint-majority protocol. One pending change retains its prepared index; timeout leaves an unknown outcome rather than rolling it back. Ordinary commitment uses the current `StableConfiguration`, then applies the membership change. `CCAddLearnerAutoChange` first adds a learner and triggers a separate member addition after catch-up. Its match-index threshold does not prove PGDATA readiness. [Pending/wait][config-wait], [quorum][config-quorum], [apply][config-apply], [learner stages][config-add], [catch-up trigger][config-catchup].

## Clarification: actual sync chain and waiting

`ConsensusLOGFlush` calls consensus SLRU flush, which writes pages and calls `pg_fsync` on segment fds. With `fsync=off`, `pg_fsync` returns success without a system fsync. Strict ACK therefore assumes `fsync=on`, durable WAL transport and the storage contract; the flush name alone is insufficient. New-segment directory durability does not follow from file fsync alone and remains a separate boundary. This supplies no hidden sync for term/vote metadata: that writer follows a different open/write/close path, and the open redirection macro in `port.h` applies to WIN32. [Flush caller][log-sync], [SLRU][slru-sync], [segment write][slru-write], [GUC wrapper][fsync-switch], [platform wrapper][posix-open].

`ConsensusWaitForLSN(..., true)` repeats timed condition waits, but the interval is not an operation deadline. While postmaster is alive, this branch does not end waiting on ordinary QueryCancelPending/ProcDiePending. False after detected postmaster death leads to `_exit` in the core caller. Ordinary SyncRep-style cancellation of COMMIT cannot be promised. [Wait loop][core-wait], [caller failure][wait-fail].

## 6. Recovery, fencing and Figure 8 analogue

Streaming recovery calls consensus waiting before reading the permitted region; leader/log switch stops receiver, may truncate WAL and changes source. Promotion checks consensus boundary and minRecoveryPoint/backup state. These gates cover a specific path, not universal page undo or every archive/local alternative. [Caller][recovery-caller], [wait][recovery-wait], [state changes][recovery].

On a processed data-node downgrade, postmaster invokes TerminateChildren(SIGQUIT), moving towards restart. This acts on PG rather than merely setting engine role. It does not imply immediate reaction during host pause or before event delivery. [Postmaster][pm].

Figure 8 analogue: an old-term descriptor and physical bytes must be considered together; copies of an old position do not arbitrarily authorize publication. New consensus history must agree with received/committed/recovery state before promotion. Ordinary no-op/current-term guards are established above; a complete variant-specific safety proof with the metadata gap and special modes remains open. WAL-suffix deletion does not prove repair of already modified PGDATA.


Recovery gating depends on the WAL source: streaming waits for commit; local/archive separately permits checkpoint fetching and an invalid-synced-LSN initialization path. This is not a universal prohibition of all redo before consensus. [Local caller][recovery-local-entry], [initialization][recovery-local-init].


## 7. Membership, bootstrap and purge

Commands distinguish learner/follower, conversions, weight, vote request, normal/forced purge and single-node overrides. These are real APIs, not a complete physical bootstrap for a new data node. WAL alone does not turn a logger into a full candidate. [Dispatch][members], [command entry][command].

Ordinary forward truncation respects page/keep-size restrictions; forced paths bypass some limits. Descriptor retention, actual WAL, base copy and independent election state must be coordinated separately. A purge command does not prove recoverability of old/new members after deletion. [Purge][purge].


## Quorum loss and role delivery to PG

The engine has periodic check-quorum: when current epoch exceeds the quorum ACK epoch, it enters newTerm/stepdown, except under the debug override. Engine role and cached DMA/PG state are distinct. `consensus_maybe_transit_state` need not immediately send downgrade while no new leader ID/address is known: the ordinary follower branch requires a known new leader or the smart-shutdown condition. Only a published state change reaches postmaster through `polar_signal_pm_state_change`. Processed downgrade is established; “every quorum loss immediately stops all old SQL sessions/reads” is not. [Engine timer][engine-check-quorum], [relay conditions][pg-role-relay], [signal][role-signal], [postmaster][pm].


[abort-prepared]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L2668-L2695
[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[buffer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/buffer/bufmgr.c#L2714-L2755
[byte-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1595
[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386
[commit-early]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1220-L1255
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[csn]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L207-L252
[descriptor-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L654-L690
[finish]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L2580-L2628
[layout]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[meta-adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L330-L366
[meta-api]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828
[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[prepare]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L1186-L1254
[procarray]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L2080-L2104
[producer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1418
[purge]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1120-L1172
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[recovery-caller]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12978-L13020
[recovery-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13491-L13545
[truncate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/catalog/storage.c#L266-L291
[vote]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1390-L1418
[wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[wal-flush]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1495
[xlog-end]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L3090-L3108
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[engine-leader]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1065-L1116

[engine-empty]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L166-L178

[engine-replicate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1182-L1247

[engine-commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2717-L2778

[config-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L636-L735

[config-add]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L854-L885

[config-apply]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L180-L285

[config-quorum]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/configuration.cc#L40-L63

[config-catchup]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2158-L2168

[log-sync]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L755-L792

[slru-sync]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_slru.c#L830-L901

[slru-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_slru.c#L640-L705

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[posix-open]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/port.h#L247-L256

[engine-check-quorum]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L3144-L3178

[pg-role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327

[role-signal]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13564-L13629

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329

[commit-lsn-map]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1484-L1508

[cts-lsn-update]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L425-L475

[cts-lru-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L741-L755

[cts-page-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/lru.c#L1136-L1186
