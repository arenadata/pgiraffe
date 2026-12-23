# Stop and rewind a divergent former primary

**Accepted for divergent former primaries (Q11).**

After failover, fence the former primary A and stop its PostgreSQL instance, even if only the network failed.
Use **`pg_rewind` from the new primary B to repair A** when their histories diverged and repair is safe.
Restart A as a standby. If repair is unsafe or fails, rebuild A from a trusted base backup.

This is the design baseline for Q11, not a claim that the Raft integration exists.
PostgreSQL can [persist a page before quorum, even during clean shutdown](../research/postgresql-internals/speculative-pages.md#4-what-survives-a-partition).
Neither terminating sessions nor replacing A's WAL suffix undoes those writes. Rewind can reuse unchanged blocks without requiring online physical undo.

The separate PostgreSQL 18.7 [source study](../research/postgresql-internals/pre-raft-commit-state.md) ([RU](../research/postgresql-internals/pre-raft-commit-state.ru.md)) distinguishes MVCC visibility from physical reconciliation. Preventing persistent divergence remains an alternative to investigate under Q14; it does not replace this accepted rejoin baseline.

## Failure cases

Assume three full voters. A was primary. B and C retain a majority and elect B.

| What happened to A? | Required action |
| --- | --- |
| Network partition only; PostgreSQL is still running | Enforce loss of write authority locally. Do not depend on B reaching A. On reconnection, keep A out of client service, stop it and assess its files. Do not turn the running primary directly into a standby. |
| Clean shutdown, crash or power loss | Start fenced. Establish the current term and selected history before opening A to clients. A clean shutdown does not prove that the files match B. After a crash, permit only isolated recovery needed for repair. |
| No promotion occurred while A was unavailable | Revalidate authority and history. A network interruption or restart alone does not require rewind. |

B and C need not wait for A's repair to serve writes once B meets the promotion and commit requirements.
Measure failover time separately from the time to restore a third replica.

## Election, promotion and timeline identity

Only the elected standby B is promoted. C stays in recovery. Verify B's selected WAL prefix and enforce its replay limit through the final promotion read.
Use [native PostgreSQL promotion](../research/postgresql-internals/speculative-pages.md#5-what-postgresql-promotion-does) to end recovery on B and record the fork. A restart of B is unnecessary.
Require [current-term commitment and valid authority](../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin) before admitting client writes.

**Native promotion provides the branch and fork point, not cluster-wide uniqueness.**
For a single promotion from timeline 1 to 2, A stays on 1 and B creates 2. This gives `pg_rewind` distinct histories to compare.
PostgreSQL [probes visible history files](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/timeline.c#L256-L283) and [selects the next ID](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5987-L5999).
If B fails before its history reaches C or the archive, a later promotion of C can reuse that ID.
Stock `pg_rewind` [skips equal IDs without comparing the WAL bytes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L373-L378).

**Required invariant:** Never reuse a timeline ID for another branch of the same database system.
Keep Raft terms independent of timeline IDs. Promotion must establish a unique ID and recoverable parent history before publishing the branch.
If it cannot, block promotion. How to reserve IDs across lost promotions and archive outages remains open.

## Rejoin procedure

1. **Preserve evidence before overwriting WAL.** Keep both timeline histories, A's WAL from the last checkpoint before the fork and B's WAL for subsequent recovery.
   Protect A's [voter identity, durable term and vote](../architecture/replication-reliability.md#8-can-wal-serve-as-the-raft-log) across rewind, rebuild and interrupted repair. Never copy B's identity onto A.
2. **Check ancestry.** If A is a verified compatible ancestor and the required WAL is available, follow B and replay the missing WAL.
   [Different timeline IDs alone do not require rewind](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L431-L446).
   If a supposedly rejected suffix contains an acknowledged commit, stop reconciliation and investigate a safety violation before discarding evidence.
3. **Check rewind prerequisites.** B is the source. A is the stopped target. Verify [matching system identifiers, compatible versions and target shutdown state](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L739-L770).
   Require [data checksums or `wal_log_hints=on` on A, plus `full_page_writes=on`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_rewind.sgml#L96-L103) throughout the relevant history.
   After an unclean stop, account for [single-user crash recovery before rewind](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L321-L341). Keep it isolated from clients and voting.
4. **Repair or rebuild.** Run [rewind and source WAL replay](../research/postgresql-internals/commit-replication.md#what-pg_rewind-repairs) for a supported fork. Retrieve missing WAL from a trusted archive if available.
   Rebuild if required WAL is unavailable, the fork is ambiguous, voter state cannot be protected during rewind, or repair fails. If safe voter state cannot be established, keep A offline.
5. **Readmit A.** Configure A to follow B before startup. Verify recovery on the selected history, catch-up and membership before restoring service.
   An interrupted repair must restart fenced. A successful tool exit alone does not authorize votes or writes.

## Consequences

The design accepts local page writes and the cost of restarting A. [Q12–Q14](../open-questions.md) cover limiting divergence, choosing a cheaper rebuild and preventing speculative persistence.
The [implementation precedents](../research/postgresql-internals/commit-replication.md#6-when-the-leader-loses-its-history) explain why heartbeat-only trimming, compute bootstrap and page-write checks do not replace this procedure.
Any required `pg_rewind` changes must be documented. Until they are available, use the rebuild fallback for affected cases.
