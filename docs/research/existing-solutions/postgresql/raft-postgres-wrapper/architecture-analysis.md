# tarunannapareddy/raft-postgres-wrapper: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `3977d25f93559bf5e33a0ff994dfed72670bda93`. Scope: source trace, not product certification.

Flask handles HTTP calls to one in-memory Node; timer/heartbeat threads mutate role/term. handle_put stages a payload, sends log messages asynchronously and waits for enough boolean confirmations. spread_update marks any truthy response as confirmation without inspecting term or success. There is no durable votedFor, predecessor index/term check, stable log or current-term commit test. An HTTP response rejecting a stale leader can count toward its apparent quorum. The role is not revalidated after waiting before commit.

commit increments commitIdx and appends staged data before DAO execution. Only status LEADER calls CartDAO; follower commit changes volatile log/progress without changing PostgreSQL rows. Thus even a successful broadcast is not a replicated PostgreSQL FSM. If DAO raises, log/progress have already advanced and staged cleanup has not run. If it commits but the HTTP reply is lost, retry create_cart has no durable request/result identity. DAO uses native local psycopg2 transactions; that does not persist Node term/log/commitIdx.

Restart reconstructs empty protocol memory. Initial catch-up sends only the last log payload, not a complete suffix or database snapshot. Static peers have no durable reconfiguration. handle_get reads a separate in-memory DB map, not an authority-checked PG snapshot. Direct SQL, native WAL replay, prepared transactions, promotion, rewind and sessions are outside this wrapper. All-node restart and a later leader cannot recover a shared application history from the protocol's memory. These are prototype boundaries, not claims about production PostgreSQL.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| term / role / log / commitIdx / staged | Python Node process memory; heartbeat/timer threads | Direct field/list mutation; commit advances log/cursor before DAO | All reset on process reconstruction; no durable vote/log or snapshot |
| Confirmation array / peers | handle_put list; configured fellow addresses | Any truthy HTTP response sets a boolean; no term/success validation | Per-request memory only; no durable membership or matched-prefix evidence |
| Cart rows | Leader-only CartDAO/psycopg2 PostgreSQL | Native local SQL transaction; follower commit never invokes DAO | PG preserves local rows independently of Node reset; no replicated FSM restore |
| Client result / request identity | Function return only; no durable request ledger | DAO exception occurs after protocol progress; lost reply leaves outcome unknown | No saved-result snapshot/dedup; create_cart retry may repeat effect |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| durable vote/log | memory only; reset on restart | absent |
| matching/quorum | truthy HTTP count no success/term validation | absent |
| replicated effect | DAO only leader; progress before effect | absent |
| §7/§8 | no full catchup, snapshot or durable request/result | absent |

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

- [node.py:12–25](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L12-L25)
- [node.py:60–101](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L60-L101)
- [node.py:117–129](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L117-L129)
- [node.py:234–301](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L234-L301)
- [CartDAO.py:23–32](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/CartDAO.py#L23-L32)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Executed source harness

AST extraction ran actual commit/spread_update without import-time timers. Fake transport/DAO distinguish three cases: truthy rejection counted; follower advanced log without DAO while leader invoked DAO; DAO exception left advanced cursor/log. [Harness](experiments/wrapper_harness.py), [output](experiments/wrapper-result.txt). This is source-level execution with doubles, not an actual HTTP/PG cluster.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| HTTP rejection → confirmation count | truthy response counted without validation | apparent majority does not prove a matching durable prefix |
| progress advance → DAO exception | log/commitIdx already changed | no rollback of protocol state in commit |
| DAO COMMIT → HTTP reply lost | local SQL effect may survive, protocol volatile | retry create_cart can repeat effect; no durable identity |

Reproduce with `python3 experiments/wrapper_harness.py --source /path/to/raft-postgres-wrapper`. The harness verifies the pinned `node.py` SHA-256 before extracting methods; it does not fall back to an installed package.
