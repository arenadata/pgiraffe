# PolarDB X-Paxos: Architectural takeaways for PGiraffe

English | [Русский](design-takeaways.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## 💡 Embed consensus dependency in an existing core flush

On the writable DMA data-node path, fast and normal XLogFlush returns both check consensus; ordinary permanent buffers and synchronous COMMIT inherit that gate. This explicitly joins local-durable and cluster-accepted frontiers. Cost: a core fork and availability constraints without quorum. [Fast][xlog-fast], [normal][xlog-end], [buffer][buffer].

## 💡 Descriptor logs need proof of named bytes

LSN/TLI entries avoid duplicating the whole payload. Storage savings require cross-stream ordering: a follower must durably hold the right bytes before acknowledging the descriptor. Numeric LSN/TLI alone is not full ancestry proof. [Adapter][adapter], [predicate][byte-check].

## 💡 Recovery belongs to role transitions

Core recovery/postmaster join role selection with WAL streams and terminating old backends. Stronger than a role flag, but not generic physical undo. [Recovery][recovery], [postmaster][pm].

## ⚠️ A function called flush does not prove fsync

Term/vote path ends in write/close without mandatory durable sync. PGiraffe must trace stable-before-reply contracts to syscalls/directory boundaries and error policy. This is a source-established limit, not a power-loss run. [Vote][vote], [writer][meta-write], [error policy][meta-api].

## ⚠️ Native PG assumptions do not transfer across forks

Default CTS/CSN, early COMMITTING, conditional DDL flush and special DMA modes need their own traces. PostgreSQL ancestry does not imply identical CLOG/MVCC/SQL semantics. [Default][compile], [CSN][csn], [truncate][truncate].

## ❓ Remaining obligations

Variant-specific election/membership, all physical install/rejoin, SQL-read authority and operational endpoint/upgrade contracts remain insufficiently proved. Normal/forced APIs must stay separate. [Register](source-verification.md).


## Waiting and cancellation conditions

On a writable DMA data node, `flush=true` waiting has no ordinary user deadline: timedwait is polling, and cancel is neither rollback nor release of the wait. This affects availability and operations. Durable descriptor ACK additionally requires `fsync=on`; that does not repair missing term/vote fsync. [Wait][core-wait], [sync wrapper][fsync-switch], [complete chain](commit-barrier-analysis.md).

Session termination belongs to a processed PG downgrade. Engine check-quorum and postmaster relay are separate stages; without a known new leader ID/address, the relay may not send downgrade immediately. This mechanism therefore does not prove arbitrary SELECT freshness on the old node during that interval. [Relay][role-relay].

[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[buffer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/buffer/bufmgr.c#L2714-L2755
[byte-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1595
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[csn]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L207-L252
[meta-api]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828
[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[truncate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/catalog/storage.c#L266-L291
[vote]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1390-L1418
[xlog-end]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L3090-L3108
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327


**Addition:** page persistence and SQL publication require separate proofs. Async CTS retains an LSN dependency that makes its LRU page writer call core flush; this is not equivalent to waiting for async COMMIT in the SQL backend. Recovery likewise needs source-specific checks with explicit checkpoint/initialization exceptions. [CTS writer][cts-page-write], [local recovery][recovery-local-init].

[cts-page-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/lru.c#L1136-L1186

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329
