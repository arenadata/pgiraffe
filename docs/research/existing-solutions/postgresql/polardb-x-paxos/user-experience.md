# PolarDB X-Paxos: User experience

English | [Русский](user-experience.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## Connection and SQL

A PostgreSQL data node executes SQL. DMA coordinates storage/roles but does not supply one available client address, credentials distribution or session migration. Those require a particular external deployment and are not attributed to this pinned core. The PG11.2-based CSN/distributed fork is not certified behaviorally identical to vanilla PG18. [Version][version], [default compile][compile], [transaction path][commit].

## COMMIT and lost reply

On the ordinary synchronous path, modified XLogFlush waits for quorum before terminal status. `synchronous_commit=local` does not disable this core gate; `off` may choose an async path. Failed waiting calls `_exit`, so no particular SQLSTATE or safe automatic retry can be promised. Lost response does not imply absent committed WAL. [Core][xlog-fast], [commit branches][commit], [failure][wait-fail].

## Failover and reads

Processed downgrade terminates children; the mechanism does not preserve temporary tables, prepared statements, locks or open transactions in a new session. No general SQL request-ID/result dedup API is established in the inspected DMA wait/command path. [Postmaster][pm], [command interface][command].

Streaming replay gates constrain a physical recovery path; local/archive initialization is separate. These gates protect selected recovery history rather than, by themselves, SQL-snapshot freshness on old/new nodes. Complete SQL ReadIndex/lease authority for existing sessions is unproved here. Driver matrices, poolers and runtime failover were not exercised.

## PGiraffe assessment

An early core wait makes COMMIT conditions more explicit than a late proxy ACK alone. Cost: maintaining a fork, configuring PG streaming/DMA, no established unified endpoint/session model and the metadata-durability boundary. Engine naming alone cannot support user guarantees.


## Waiting and cancellation conditions

On a writable DMA data node, `flush=true` waiting has no ordinary user deadline: timedwait is polling, and cancel is neither rollback nor release of the wait. This affects availability and operations. Durable descriptor ACK additionally requires `fsync=on`; that does not repair missing term/vote fsync. [Wait][core-wait], [sync wrapper][fsync-switch], [complete chain](commit-barrier-analysis.md).

Session termination belongs to a processed PG downgrade. Engine check-quorum and postmaster relay are separate stages; without a known new leader ID/address, the relay may not send downgrade immediately. This mechanism therefore does not prove arbitrary SELECT freshness on the old node during that interval. [Relay][role-relay].

[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[version]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/configure.in#L18-L34
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327
