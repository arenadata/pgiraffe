# PolarDB X-Paxos: Deployment and administration

English | [Русский](admin-experience.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## Deployment

Builds the full PolarDB fork and bundled X-Paxos, not a standalone PGXS extension. Configure baseline: PG11.2; engine VERSION: 1.9.9.8. Fix compile flags, data/logger role, DMA addresses, physical replication user/transport and PGDATA. Sample includes `polar_enable_dma`, thread/port/election/pipeline/packet settings; sample defaults are not a tested deployment. [PG][version], [engine][engine], [settings][config].

## Bootstrap and maintenance

Physical copy, recovery boundary, descriptor/meta state and learner eligibility must be coordinated. ADD_LEARNER and learner→follower do not prove completed PGDATA transfer. A logger is not a spare data node holding all relations. [Commands][members], [recovery][recovery].

Source exposes separate consensus term/index, synced LSN/TLI, physical flushed/appended LSN, purge and queue counters. Useful observability coordinates, not proof of quorum authority at SQL-read time. [Status fields][status].

## Roles, purge and errors

Processed data-node downgrade terminates children through postmaster. Physical wait failure may terminate a backend; metadata write failure aborts. Deleting consensus_meta is not a repair procedure. [Postmaster][pm], [wait][wait-fail], [metadata][meta-api].

Normal purge has keep-size/page conditions; forced purge/single mode/match-index overrides have different contracts. No complete runbook joining backup/WAL retention, learner install, term/vote and former-primary return is established. [Purge][purge], [override dispatch][members].

## Upgrades and applicability

Compatibility with newer stock PG formats, mixed X-Paxos/PG rolling upgrade, all tablespaces/logger variants and independent restart outcomes were not validated. Metadata fsync absence is established for the ordinary-filesystem path; abort on detected error does not remove it. Strict service guarantees require resolving this boundary. No performance/RTO measurements.


## Waiting and cancellation conditions

On a writable DMA data node, `flush=true` waiting has no ordinary user deadline: timedwait is polling, and cancel is neither rollback nor release of the wait. This affects availability and operations. Durable descriptor ACK additionally requires `fsync=on`; that does not repair missing term/vote fsync. [Wait][core-wait], [sync wrapper][fsync-switch], [complete chain](commit-barrier-analysis.md).

Session termination belongs to a processed PG downgrade. Engine check-quorum and postmaster relay are separate stages; without a known new leader ID/address, the relay may not send downgrade immediately. This mechanism therefore does not prove arbitrary SELECT freshness on the old node during that interval. [Relay][role-relay].

[config]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/polar_dma.conf.sample#L35-L52
[engine]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/VERSION#L1-L1
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[meta-api]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[purge]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1120-L1172
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[status]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/polar_dma.h#L45-L105
[version]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/configure.in#L18-L34
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327
