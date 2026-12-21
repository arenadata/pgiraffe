# GeryonProxy/geryon: deep architecture trace

English | [Русский](architecture-analysis.ru.md)

2026-12-18; pinned commit [`b789fa81a9f316b2398701a32925ed1ea27e0356`](https://github.com/GeryonProxy/geryon/tree/b789fa81a9f316b2398701a32925ed1ea27e0356). Source trace and explicitly named checks; conclusions are bounded below.

## Scope and log topology

This is an actual custom Go Raft runtime for proxy configuration, not physical or SQL-command replication of PostgreSQL. Coordinator requests become pool/user/backend/cache commands. The backend PostgreSQL's native WAL, MVCC, synchronous replication, checkpoints, promotion and client transaction outcomes remain outside this consensus object. A committed proxy command cannot certify a PG WAL prefix.

```text
control API -> Coordinator -> Node.Propose -> local Raft WAL + peer messages
 -> quorum commitIndex -> applyCh -> proxy FSM -> configuration callbacks
SQL -> selected backend PostgreSQL -> independent native PG WAL/MVCC
```

## State and recovery contract

| State | Owner/persistence | Reopen consequence |
| --- | --- | --- |
| term, vote, role, peer progress | Atomics/maps in Node; constructor initializes follower, empty vote and term zero | Prior promises do not survive restart. |
| consensus entries | CRC-framed JSON WAL; Append flushes writer and calls file.Sync | Entries survive ordinary reopen, but conflict replacement changes only memory and appends another index to WAL. |
| commit/applied cursors | Node atomics | Constructor does not restore these from the stored log or snapshot boundary. |
| materialized metadata | FSM plus gzip snapshot image | Constructor restores image, logs Restore failure and continues; it restores snapshot index/term fields but not lastApplied/commitIndex. |
| PG data | Backend PG processes/PGDATA | No atomic relationship with proxy log/snapshot is supplied. |

Evidence: [constructor/reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L192-L259); [WAL reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/wal.go#L115-L153); [WAL append](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/wal.go#L189-L237); [snapshot file](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/snapshot.go#L57-L111). File CRC detects some malformed content; it is not a voting promise or an atomic snapshot/WAL generation protocol.

## Normal path, errors and asynchronous boundaries

1. `proposeToRaft` converts a control command. `Node.Propose` checks current leader role, creates `(term,index)`, appends memory, then WAL. WAL failure returns an error after the memory change; success starts peer replication and returns the index. Coordinator immediately reports success. There is no wait for commit or FSM completion at this API boundary. [proposal](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L898-L930); [coordinator response](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/cluster/coordinator.go#L470-L484)
2. A follower checks request term and predecessor, mutates its memory suffix, persists new entries, and computes commitment. A WAL append failure is logged but does not clear success or stop commit handling. Whole-local-tip commitment and response index can include entries not matched by a short request. [follower append](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L505-L555); [in-memory suffix replacement](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L840-L875)
3. The leader derives a majority from match positions and checks the **candidate index's** current term before committing, consistent with the relevant §5.4.2 condition. This positive rule cannot compensate for overclaimed follower match positions or volatile votes. [commit/role](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L594-L663)
4. Commit queues every matching entry between lastApplied and commitIndex. A full channel drops entries. JSON decode failure logs and continues before lastApplied.Store; FSM.Apply failure logs and still advances lastApplied. A later applied entry can move the cursor past failed or malformed work; this is not a successful-effect certificate. An error is not automatically a valid deterministic rejection outcome: it lacks an agreed durable outcome/result contract. [apply queue](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L1099-L1122); [apply](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L981-L998)
5. Role/term updates and vote grants use in-memory state. A granted old-term response is accepted while a later candidacy is active unless its term is higher; equality to the election term is not required. Constructor/reopen does not reconstruct the stable vote. [vote handlers](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L440-L502); [commit/role](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L594-L663); [constructor/reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L192-L259)

## Matching, conflict repair and snapshots

Conflict repair truncates `logEntries` at the conflicting array position, then appends the replacement to WAL. It does not delete the conflicting persisted suffix. Reopen reads both old/new entries for the same index. The snapshot path separately saves the FSM, updates snapshot coordinates and truncates old WAL; snapshot creation is a direct file create/write, not an atomic synced generation switch in that method. Install saves then restores the FSM, sets lastApplied, synthesizes an anchor and truncates WAL. A failed restore can therefore leave a new snapshot file and old runtime state; full restart then tries that file and continues on restore failure. [in-memory suffix replacement](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L840-L875); [follower append](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L505-L555); [snapshot create/install](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L1003-L1089); [snapshot file](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/snapshot.go#L57-L111); [constructor/reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L192-L259)

`InstallSnapshotRequest` has offset/done fields, but the inspected handler constructs and installs a snapshot from this request's Data immediately, without a chunk-assembly state machine. Fixed peer addresses are constructor inputs; these snapshots do not serialize an effective/joint membership. This is not a state-complete §6/§7 membership/install protocol. See `handleInstallSnapshot` in [snapshot receiver](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L1125-L1180).

## Executed boundary checks

Three tests ran against the actual pinned package using an external Go overlay, with Go **1.26.2** downloaded into the research cache. No upstream files were edited and no PG/server listener was started. They observed:

| Schedule | Observation | Relevant requirement |
| --- | --- | --- |
| Grant A in term 7; close/reopen same directory; grant B in term 7 | Both grants execute and the reopened term starts at zero | Durable term/vote before response, Figure 2; Election Safety needs this promise. |
| Local index2/term3; term4 empty AppendEntries matches only index1 and advertises commit2 | Local index2/term3 is committed and queued | Only matched prefix may advance commitment; no divergent command may reach the FSM. |
| Persist term1/index2, replace it in memory by term2/index2, reopen | Live log has two entries; reopened log has three, including both index2 versions | Accepted log replacement must survive restart. |

[Harness](geryon_boundary_test.go), [output](geryon-boundary.log). These passing assertions intentionally confirm the described problematic behavior. They are local protocol/storage checks, not a distributed SQL loss experiment or a power-loss simulation. Command: `GOTOOLCHAIN=go1.26.2 go test -overlay=<external JSON> ./internal/raft -run '^TestPGiraffe' -count=1 -timeout=40s -v`; total package result 0.014 s.

## Client/read contract and PGiraffe questions

Proposal acceptance, quorum durability and applied configuration are three different contracts here. Losing a local-only successful control proposal can affect routing, but does not by itself prove a backend SQL transaction was lost. Configuration callbacks/external PG effects need idempotent reconciliation beyond the FSM snapshot. No SQL read barrier, transaction identity/result dedup or PG primary lease is supplied by this control consensus.

**Q4:** separate metadata WAL exists but does not persist the complete voting state. **Q8–Q10:** log reconstruction fails to preserve conflict replacement; snapshot coordinates cannot repair duplicate history alone. **Q11/Q13–Q15:** proxy snapshot is not PG repair/bootstrap. **Q16/Q17:** native SQL publication is unaffected; metadata apply does not implement a PG commit gate. **Q18–Q20:** SQL publication ordering, standby locks and inherited WAL certification are outside this project's data path. These limits are not evidence against control-plane architecture as a class.

Complete distributed scheduling, resource bounds, every snapshot corruption path and external callback recovery remain unverified. The mechanisms above establish the architecture and concrete local counterexamples; no whole-product correctness claim follows.


## Individual Q1–Q20 dispositions

The table states applicability to PGiraffe's native-WAL design; evidence and qualifications are in the traces above.

| Question | Mechanism / boundary |
| --- | --- |
| Q1 | No consensus changes to native WAL headers; the agreed object is control metadata. |
| Q2 | Control log indexes are separate from native record-end LSN; no shared position mapping. |
| Q3 | Control election terms are not PostgreSQL timelines; no unified branch identity follows. |
| Q4 | CRC-framed fsynced metadata WAL exists; term/vote and progress remain volatile. |
| Q5 | Control-command entry boundaries, not one native WAL record per entry. |
| Q6 | No native term-start WAL record. Control leader authority must be assessed separately. |
| Q7 | No RM_RAFT_ID/native consensus WAL resource manager on the traced path. |
| Q8 | No native term-to-WAL-position map or rebuild procedure for such a map. |
| Q9 | Proxy FSM snapshot exists, but reopen cursors, replacement history and atomic generation are incomplete; no native checkpoint certificate. |
| Q10 | A control entry identity does not prove a PostgreSQL WAL prefix or timeline ancestry. |
| Q11 | Proxy control log supplies no native former-primary stop/rewind policy. |
| Q12 | No measured bound on native speculative WAL/pages or checkpoint divergence cost. |
| Q13 | No measured rewind-versus-rebuild crossover; operational repair is distinct from control recovery. |
| Q14 | Native PG can persist speculative changes; no page-persistence exclusion mechanism is added. |
| Q15 | Proxy snapshot/config recovery is separate from PGDATA backup, remaining WAL and data-voter admission. |
| Q16 | Configuration apply can drop/fail while lastApplied advances; it does not gate native SQL COMMIT/MVCC. |
| Q17 | No SQL ReadIndex-to-MVCC snapshot/replay barrier is implemented by this control path. |
| Q18 | No SQL publication-gap/complete-prefix fresh-read mechanism is added. |
| Q19 | No protocol resolves a SQL ReadIndex wait blocked by its own standby lock. |
| Q20 | Candidate-index current-term commit test exists for control entries; volatile votes/overclaimed matches still matter, and no PG WAL certificate follows. |
