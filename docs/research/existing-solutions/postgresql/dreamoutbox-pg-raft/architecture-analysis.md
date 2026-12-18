# dreamoutbox/postgresql-raft-extension: deep architecture trace

English | [Русский](architecture-analysis.ru.md)

2026-12-18; pinned commit [`0e0731eabe2f772bdf086367491f5bf04bccf6d2`](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2). Source trace and explicitly named checks; conclusions are bounded below.

## Runtime and two histories

The PG18 worker runs an actual custom C Raft engine, file storage callbacks, transport and a PostgreSQL role reconciler. Entries encode SET_PRIMARY(node,term), not SQL/WAL. A control majority commits the designation; native physical streaming and configured SyncRep carry user data separately. Raft leader and chosen PG primary are connected by a current-term control command, not by sharing an LSN/index.

```text
worker tick / RPC -> Raft core -> meta.dat + log.dat -> commit/apply PRIMARY
 -> reconcile_pg_role -> configure sync -> pg_promote(false) -> later role check
SQL -> native execution/WAL/SyncRep/MVCC independently of control apply
```

## State and durable/restart semantics

| State | Storage/ordering | Recovery meaning |
| --- | --- | --- |
| currentTerm/votedFor | meta.dat replaced via temp write/fsync/rename | Core requests save before vote; callback result is discarded. |
| accepted control log | log.dat whole-log replacement | Core mutates memory then saves; failed callback does not stop success. |
| commitIndex/lastApplied/control PRIMARY | Core/glue memory | Recovered log is not automatically an applied SQL or known committed history; future protocol/apply must establish current authority. |
| PG data/timeline | Native PGDATA/WAL | Control file restore does not repair relation pages or establish latest acknowledged WAL. |
| status.json | Observability projection | Not a safety certificate or database snapshot. |

Detected file-write/fsync/rename failures are returned by storage and logged by glue, but `persist_meta/persist_log` explicitly cast callback results to void. `fsync_dir` itself ignores fsync failure. On corrupt/load-failed state glue logs and calls restore with initial/empty values, rather than excluding the old voter identity. A restart can therefore forget a granted vote; durable-before-response Figure 2 cannot be inferred from function names. [persistence/apply contract](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L159-L187); [startup restore](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L435-L481); [file replacement](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/storage.c#L94-L158)

## Elections, append, commit and apply

Campaign increments term, self-votes, saves metadata and sends votes. Freshness is term-first; current-term commitment counts matching progress at the candidate index. In the integration, a leader proposes a current-term PRIMARY entry before promotion, which can certify the previous control prefix indirectly. These positive rules do not certify PG WAL or resolve ignored persistence errors. [campaign](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L298-L335); [current-term commitment](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L390-L417); [lease/promotion reconciler](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L740)

Append checks predecessor and replaces conflicting entries. It caps leaderCommit and reports match against the **whole local tail** instead of the request's matched end. A local harness reproduced applying/reporting a divergent suffix for a short request. However the native sender fills entries up to its batch limit and initially probes its own tip; the artificial empty-request harness by itself is **not proof that this exact packet arises from the native sender or that SQL data is lost**. It proves a receiver contract violation; a distributed reachable schedule needs the sender/probe/batch interleaving checked too. [follower AppendEntries](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L704-L782); [sender/leader initialization](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L222-L295)

Successful responses monotonically advance match/next; matching current-term response also updates contact time. Apply increments lastApplied before invoking its void callback. Here that callback decodes/publishes PRIMARY metadata; it is not PostgreSQL redo/execution. A shared control cursor does not prove that the local PG action completed. [persistence/apply contract](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L159-L187); [response processing](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L785-L830)

## Data eligibility and permission to serve

Additional vote eligibility advertises native primary flush versus standby received/flushed/replay positions according to sync mode. Comparator prioritizes higher numeric TLI; on equal TLI an existing primary wins against a standby regardless of LSN, then same-role LSN is compared. This is a policy, not proof of ancestry or containment of all acknowledged data. A TLI number alone is neither a Raft term nor a branch identity. [data eligibility](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/wal_position.c#L6-L24); [native WAL positions](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L302-L340)

The reconciler checks recent control quorum contact, steps down/fences on expiry, proposes PRIMARY once per term and waits until that current-term decision applies. On standby it configures native synchronous names and calls `pg_promote(false)` so the worker continues protocol progress while startup promotes. Configuration failure emits WARNING but promotion continues; later role reconciliation may retry settings. Consequently the intended 'never open async before quorum config' comment is not enforced by every error path. [lease/promotion reconciler](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L740); [configuration/promotion](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/pg_actions.c#L168-L246)

Default fencing writes a read-only managed config then sends SIGINT to the postmaster. Success means signal sent, not confirmed shutdown. Optional read-only mode reloads default_transaction_read_only and terminates client backends. Those mechanisms have different existing-transaction, timing and privileged/direct-client assumptions. The reconciler marks its local fence before acting, so action failure needs explicit observation/retry analysis. A paused worker/host can delay expiry handling. [physical fencing](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/fence.c#L17-L113); [lease/promotion reconciler](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L740)

Native SyncRep normally delays primary ProcArray removal but can be cancelled or bypassed; native standby can publish ahead of that wait and local restart can expose its own committed WAL. See the [executed PG baseline](../experiments/native-syncrep-boundaries.md). No SQL-side request generation token, data Raft replay gate or §8 SQL read authority check is added by SET_PRIMARY alone.

## Membership, backup/rejoin and clients

Peers are a fixed configured identity list in the core. No dynamic joint/learner/snapshot-install engine was established; log grows rather than transferring a compacted FSM generation. Rejoin uses the separate offline pg_rewind/basebackup operational path. This can repair physical divergence, but the control voter identity/term must not be overwritten from a donor or reset after a load error. Control-state files, native backup and membership are three contracts.

A shutdown breaks client sockets/transactions; a lost COMMIT reply stays unknown and no general SQL serial/result dedup is supplied. Stop signal, PG readiness, control decision and SQL success are distinct observable events.

## Evidence, failure schedules and questions

Previously executed upstream core simulation and [two-case harness](boundary-test.c)/[output](boundary-test.log) are retained; they test ignored persistence failure and short-request tail handling, not an actual PG18 failover. No new PG18 extension build or power-loss experiment was run here. Further discriminating schedules are failing save then voter reopen, bounded append with divergent remaining suffix, failed sync-config before promotion, restart with native locally committed WAL and paused-worker fencing.

**Q4/Q8/Q9:** separate control stores; load/reset and no complete snapshot lifecycle are consequential. **Q10:** native TLI/LSN comparator is not PG prefix proof. **Q11/Q13/Q15:** rewind/basebackup is separate physical recovery/admission. **Q16/Q17:** native SQL visibility/replay remains independent. **Q20:** current-term PRIMARY certifies control state, not inherited PG WAL. Q1–Q3/Q5–Q7 native-WAL entry encoding and Q18/Q19 publication-prefix/standby-lock changes are not implemented. Architecture is traced; whole deployment safety is not certified.


## Individual Q1–Q20 dispositions

The table states applicability to PGiraffe's native-WAL design; evidence and qualifications are in the traces above.

| Question | Mechanism / boundary |
| --- | --- |
| Q1 | No consensus changes to native WAL headers; the agreed object is control metadata. |
| Q2 | Control log indexes are separate from native record-end LSN; no shared position mapping. |
| Q3 | Control election terms are not PostgreSQL timelines; no unified branch identity follows. |
| Q4 | Separate meta.dat/log.dat callbacks exist; ignored persistence errors and reset-on-load-error weaken stable-state contract. |
| Q5 | Control-command entry boundaries, not one native WAL record per entry. |
| Q6 | Current-term SET_PRIMARY control entry applies before promotion; it is not a native WAL term-start record. |
| Q7 | No RM_RAFT_ID/native consensus WAL resource manager on the traced path. |
| Q8 | Separate control log indexes/terms; no native term-to-WAL-position reconstruction. |
| Q9 | No complete snapshot/compaction install lifecycle; fixed peers and volatile committed/applied designation remain separate from PG checkpoints. |
| Q10 | Control predecessor identity is separate; whole-local-tail ACK/commit gap is reproduced locally. TLI/LSN ranking is not ancestry proof. |
| Q11 | Offline rewind/basebackup rejoin exists; control voter term/vote must survive separately and fence signal is not confirmed stop. |
| Q12 | No measured bound on native speculative WAL/pages or checkpoint divergence cost. |
| Q13 | No measured rewind-versus-rebuild crossover; operational repair is distinct from control recovery. |
| Q14 | Native PG can persist speculative changes; no page-persistence exclusion mechanism is added. |
| Q15 | Native backup/remaining WAL bootstrap is operational, not a Raft state-complete snapshot/learner protocol. |
| Q16 | Native SyncRep/MVCC persist independently of SET_PRIMARY; failed sync configuration may still proceed to promotion. |
| Q17 | No SQL ReadIndex-to-MVCC snapshot/replay barrier is implemented by this control path. |
| Q18 | No SQL publication-gap/complete-prefix fresh-read mechanism is added. |
| Q19 | No protocol resolves a SQL ReadIndex wait blocked by its own standby lock. |
| Q20 | Current-term PRIMARY can indirectly certify the inherited control prefix, not PG WAL; numeric TLI/role/LSN preference does not prove acknowledged history. |
