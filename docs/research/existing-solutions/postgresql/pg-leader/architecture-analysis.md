# extio1/pg_leader: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `14a3e656552ec48bc07114a9d5280ba22d8e4756`. Scope: source trace, not product certification.

Preload installs shared-memory hooks and a RecoveryFinished background worker. It requests a database connection but its leader assignment changes a shared leader_id, not PostgreSQL recovery/promote state. Socket routines exchange election/heartbeat structures; shared term and leader reset on fresh shared-memory initialization. BGW_NEVER_RESTART also distinguishes worker failure from a recoverable durable election service.

Follower votes only for strictly greater terms, updating volatile term before socket write. Candidate increments electorate_size for each ElectionResponse without checking term or distinct sender at that point. Duplicate/stale response and restart schedules therefore need controls; sender IDs and a socket alone are not a durable one-vote-per-term mechanism. No disk-backed vote or log freshness is present. A crash can forget a vote and grant another in the same externally observed term.

This is an election experiment, not a full Raft engine. No log matching, current-term commit, ordered data apply, membership log, FSM snapshot or client result state exists in these routines. Native SQL continues under PostgreSQL's own roles/settings; shared leader_id does not fence SQL on other nodes. PG WAL, MVCC visibility, direct sessions and physical rejoin are unaffected. Its value for PGiraffe is worker/socket plumbing and explicit boundaries, not a safe primary election demonstration. No host scripts or runtime cluster was launched.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Term / leader ID | shared_info_node in PostgreSQL shared memory | Follower raises term before socket response; leader assignment writes shared ID | Fresh shmem initializes term0/leader−1; no durable one-vote promise |
| Role / electorate count / sockets | Election worker process and socket routines | Candidate counts response scalar without term/distinct-sender check there | Worker BGW_NEVER_RESTART; no persisted electorate or recovery of an interrupted election |
| Data log / apply / snapshots | Absent in this election experiment | No user-data entry mutation or FSM apply | No snapshot/replay/member restore path |
| PG SQL authority | Native PG, outside shared leader-ID assignment | No native promote or SQL fence is performed by assignment | Existing PG roles/data are not reconstructed from leader ID |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| Figure2 stable vote | volatile term update before socket response | absent |
| election response identity | scalar increment lacks term/distinct sender check | partial |
| data consensus | no log/apply/commit/snapshot | outside experiment scope |
| native PG authority | leader_id assignment no promote/fence | absent |

Statuses apply to the stated paths, not product certification. Uninspected library behavior is not promoted to an established guarantee.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | No log index in this election-only path. |
| Q3 | Protocol term separate from timeline; native promotion mapping absent. |
| Q4 | Specific stores and durable/volatile boundary traced above. |
| Q5 | Election/heartbeat messages, no replicated entries. |
| Q6 | No native term-start WAL record; library/no-op evidence is separate. |
| Q7 | No dedicated native WAL consensus resource manager established. |
| Q8 | No term-to-native-WAL map supplied. |
| Q9 | Snapshot/config recovery limits above; no native checkpoint certificate. |
| Q10 | No entry-prefix matching in this experiment. |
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

- [src/leader_main.c:48–77](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L48-L77)
- [src/leader_main.c:95–112](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L95-L112)
- [src/node.c:35–41](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/node.c#L35-L41)
- [src/routines.c:192–209](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L192-L209)
- [src/routines.c:220–250](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L220-L250)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| vote response → restart | term only in shared memory | previous promise forgotten |
| stale/duplicate response → electorate count | scalar increments without identity/term guard there | apparent quorum can misrepresent unique current-term voters |
| leader assignment → SQL service | shared ID changed; PG authority unchanged | no promoted/fenced SQL invariant supplied |
