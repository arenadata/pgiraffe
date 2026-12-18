# aravindgopall/libraft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `ac6776a17aa87c7f7f2701af99972ff08cc28dea`. Scope: source trace, not product certification.

RaftPostgresT implements log read/insert/delete. It lifts persistent term/vote and the application state machine into an enclosing monad: those states are not supplied by this PG adapter. Entries store sequential index, term, command, issuer and hashes. Physical WAL, timeline and native SQL are not the authoritative replicated history.

Event transition computes actions, persists changed term/vote and throws on returned persistence failure before actions, then applies committed entries. This establishes ordering only if the enclosing persistence monad is truly stable. PostgreSQL range reads lack ORDER BY, although suffix transport expects entry order; insert/delete are separate operations without an explicit surrounding transaction in this module. A crash between deleting conflict and appending replacement needs reconciliation from remaining peers, not an assumed atomic suffix exchange.

Follower predecessor check and lexicographic freshness exist. Empty AppendEntries does not update follower commit in the inspected path, so idle followers can lag commitment. Leader incrCommitIndex advances N=commitIndex+1 using term of the tip rather than term at N. Source-derived §5.4.2 schedule: inherited old-term N on a majority, current-term tip on leader alone → tip-term test passes and commits N without a current-term quorum. This recreates the reason for Figure8's restriction. It is not a distributed runtime test.

applyLogEntries increments volatile lastApplied before reading/applying; missing log or failed apply panics. The FSM is generic and its persistence is outside the SQL log module. The increment itself is not a durable skipped-progress proof: a panic stops execution, and restart semantics depend on the enclosing monad. Client serial/result caches and heartbeat-confirmed reads in the library are not native PostgreSQL ReadIndex/MVCC. No complete database snapshot, durable cache restoration or dynamic membership protocol is implemented by this adapter. Static node configuration and generic library execution must not be presented as native PG failover.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Term / vote | PersistentState supplied by enclosing monad, lifted by RaftPostgresT | Event loop writes changed state before actions and throws on returned failure | PG adapter does not provide this storage; durability/restart contract external |
| Entries index/term/command/issuer/hashes | PostgreSQL entries table | INSERT/DELETE through separate adapter calls; range SELECT lacks ORDER BY | No explicit atomic delete-plus-replace; restart sees whatever PG committed; transport cannot assume row order |
| commitIndex / lastApplied / FSM / client cache | Generic Raft event state and enclosing application monad | Volatile lastApplied increments before read/apply; failures panic | No atomic PG effect/progress/cache recovery established; cannot infer durable skipped effect from volatile increment |
| Configuration / snapshots | Static node configuration; generic library interfaces | No PGDATA snapshot/install in this adapter | Term/log table persistence alone is not data/member/client-cache bootstrap |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| stable vote | event loop writes before actions; storage monad external | partial |
| §5.4.2 current-term rule | tip term used for candidate N | absent correct candidate test |
| ordered prefix | range query no ORDER BY; empty AE commit unchanged | partial |
| effect/progress | generic monad; volatile cursor before apply; panic on failure | partial |
| §6/§7/§8 | static config; generic reads/cache; no PG state snapshot | partial |

Statuses apply to the stated paths, not product certification. Uninspected library behavior is not promoted to an established guarantee.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | Sequential API indexes, not record-end LSN. |
| Q3 | Protocol term separate from timeline; native promotion mapping absent. |
| Q4 | Specific stores and durable/volatile boundary traced above. |
| Q5 | API command/decision boundaries, not complete native WAL records. |
| Q6 | No native term-start WAL record; library/no-op evidence is separate. |
| Q7 | No dedicated native WAL consensus resource manager established. |
| Q8 | No term-to-native-WAL map supplied. |
| Q9 | Snapshot/config recovery limits above; no native checkpoint certificate. |
| Q10 | Prefix identity is protocol entry identity, not (term,endLSN). |
| Q11 | No native divergent-primary rewind policy in this path. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Data-complete install absent/unavailable as specified above. |
| Q16 | Effect/progress coupling is explicit only where traced; ordinary MVCC is separate. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [src/Raft/Log/PostgreSQL.hs:139–195](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs#L139-L195)
- [src/Raft.hs:304–324](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L304-L324)
- [src/Raft.hs:548–605](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L548-L605)
- [src/Raft/Follower.hs:43–95](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L43-L95)
- [src/Raft/Follower.hs:105–135](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L105-L135)
- [src/Raft/Leader.hs:188–219](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Leader.hs#L188-L219)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| delete suffix → replacement append | SQL calls separate; suffix may be removed | restart/peer reconciliation required; no atomic replacement shown |
| old-term majority → commit test | tip current-term, N old-term | wrong term tested; source Figure8 schedule |
| volatile lastApplied → failed effect | cursor raised then error/panic | not durable skip proof; enclosing monad recovery unknown |
