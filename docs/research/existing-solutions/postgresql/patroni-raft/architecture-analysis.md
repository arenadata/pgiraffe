# patroni/patroni: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Data eligibility is independent of DCS elections

The optional Raft DCS is a PySyncObj TTL/CAS map. Leader-key owner, PySyncObj leader and PG primary differ. /sync CAS commits candidate policy; user transactions use stock physical streaming. Witnesses may vote without holding WAL. [1](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L199)

`QuorumStateResolver` models PG (S,n) and DCS (V,q). The invariant includes leader identities and requires election interrogations to intersect every possible ACK set; it is not majority-of-all-PG by definition. Increasing n precedes decreasing q; increasing q precedes decreasing n. A nonempty set expansion adds election voters before PG ACK choices; shrinking removes ACK choices before election voters. Empty-set edges reverse ordering. Nonsteady subset states reconstruct interrupted transitions. [2](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)

A stricter PG rule cannot retroactively replicate older acknowledged WAL. `quorum_catchup_required` tests `max(old_n−|old_S−new_S|,0)<new_n`. A stricter sync update yields restart before q relaxation; SyncHandler captures a flush mark, invalidates readiness, waits for appropriate physical feedback, and keeps catch-up pending until the DCS rule reflects the stronger guarantee. The HA caller rereads PG after restart, bounds loop time, uses version CAS for /sync, and exits on timeout/CAS failure. Strict mode keeps old eligible voters or a placeholder to block commits; nonstrict mode can intentionally become async. [2](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)[3](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L240-L515)[4](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1115)

## Dependency is a real evidence boundary

requirements.txt permits PySyncObj >=0.3.8 without an exact lock. We downloaded and inspected the allowed minimum 0.3.8, not an asserted deployed version. Its constructor initializes currentTerm=0 and votedFor=None; request_vote updates those fields and sends a vote without writing either to journal. Journal persists command/index/term and delayed commit-index metadata. Application snapshots exclude constructor-owned fields. Its leader commit loop counts replicated entries without the Figure 8 current-term condition. These conclusions apply to this exact library artifact and must not be silently transferred to every newer release. [5](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/requirements.txt#L1-L18)

Executed isolated source harness: vote for B in term 7; another candidate C in the same process gets no vote; destroy/reopen the same real journal; currentTerm is 0; C receives a vote in term 7. Capturing Transport replaces networking, not the library vote handler or file journal. This demonstrates loss of stable vote across object/process reconstruction, violating Figure 2's stable-term/vote requirement in that allowed dependency. It is not a running Patroni cluster split-brain test or power-loss test. Archive SHA256: b1762334f51b77b8e2b072c8d2ee30a6552ce800f2e88a2a5fe311dc8a98832a. Harness: external `deep-2026-12-17/ha-tests/pysyncobj_restart_vote.py`.

## Failure/restart/client chain

DCS lock renewal gates watchdog keepalive. Demotion distinguishes immediate/fast/offline stop modes, and native rewind/basebackup reconciles a former primary. DCS snapshots do not install PGDATA. A stopped/paused agent cannot execute a future demotion until it runs; hardware watchdog and routing restrictions are deployment assumptions. An old direct connection is not revoked by a successful CAS elsewhere. Async mode, session synchronous_commit overrides and canceled native sync waits weaken data guarantees independently of DCS log correctness. SQL ReadIndex and durable request-result dedup are absent from this control FSM. [6](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1904-L1985)[7](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/sync.py#L427-L478)

Executed pinned author test_quorum.py: 19 tests pass, including interrupted transition recursion. This validates those unit cases, not the entire distributed protocol. Exact PySyncObj membership/snapshot behavior for all allowed newer versions, whole-host fencing and full PG failure schedules remain incomplete.

## PostgreSQL and protocol boundaries

WAL insert/write/flush, buffer eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks and redo remain native PG in the traced paths; orchestration reconfigures synchronous settings and invokes promote/rewind/clone. No per-record Raft hook or custom resource manager was established. Normal synchronous primary COMMIT waits before ProcArray removal; page changes/local commit status, visibility, follower replay and successful client reply are distinct. Cancellation/settings overrides/restart require separate handling. See [native boundary trace](../pg-integration-boundaries.md). Existing transaction snapshots are not refreshed by a metadata read barrier.

| Requirement → implementation | Evidence status |
|---|---|
| Figure 2 stable vote/log before response | Control adapter/library boundary above; not a PG data certificate |
| §5.4/§5.4.2 election and current-term commit | Control-log property only; physical-history admission is separate |
| §6 membership | Control voters, synchronous ACK participants and PG eligibility are distinct |
| §7 snapshot/install | Control snapshot does not contain PGDATA or repair speculative pages |
| §8 reads/retries | No general SQL ReadIndex, durable request/result dedup or transaction migration established |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | Control progress is not a complete-record WAL end LSN |
| Q3 | Control election/lease generation separate from PG timeline |
| Q4 | Separate durable control state plus PG WAL/data, as traced above |
| Q5 | Control command/rule boundary, not each native WAL record |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | Control snapshot progress/configuration; PG checkpoint separate |
| Q10 | Physical prefix relies on PG history/eligibility, not equal control index |
| Q11 | Offline rewind/rebuild or external rejoin policy; control truncation insufficient |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | Physical clone/catch-up separate from control snapshot/admission |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | Control metadata barrier does not filter speculative SQL snapshots |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | No native inherited-WAL current-term certification established |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`patroni/dcs/raft.py:135–199`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L199)
2. [`patroni/quorum.py:37–194`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)
3. [`patroni/quorum.py:240–515`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L240-L515)
4. [`patroni/ha.py:1039–1115`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1115)
5. [`requirements.txt:1–18`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/requirements.txt#L1-L18)
6. [`patroni/ha.py:1904–1985`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1904-L1985)
7. [`patroni/postgresql/sync.py:427–478`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/sync.py#L427-L478)

Exact allowed-floor library source (archive files byte-match tag): [initialization](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L155-L174), [vote handler](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L798-L827), [commit loop](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L576-L589), [journal](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/journal.py#L196-L252), [dump/reload](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L1300-L1358).


[Portable allowed-floor harness, source hashes and rerun procedure](experiments/README.md).
