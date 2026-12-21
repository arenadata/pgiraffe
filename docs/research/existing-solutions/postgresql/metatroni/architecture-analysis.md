# sealdb/metatroni: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `46b39a64a23dff843337632d52b87d3cbc078d88`; review 2026-12-18. Bounded source analysis; no upstream changes.

## PG fork trace and substantive delta

The embedded Raft adapter still constructs the PySyncObj KV/CAS/TTL DCS with journal/dump and dynamic membership. PG data uses physical streaming; non-PG engine branches are excluded from this review. A control witness remains no data holder. requirements.txt also leaves PySyncObj as a version range; the allowed-minimum restart-vote experiment in [Patroni analysis](../patroni-raft/architecture-analysis.md) is a library boundary, not a test of a deployed Metatroni service. [1](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/dcs/raft.py#L126-L148)

Local source diff of quorum.py establishes a meaningful difference: Metatroni lacks quorum_catchup_required, _stricter_sync and __handle_quorum_catchup from the pinned newer Patroni. It has the older interrupted subset reconciliation, add/remove and replication-factor ordering; its sync_update does not force a restart specifically because a nonempty rule became stricter. The HA caller runs that older resolver and version-CASes /sync. Therefore the newer catch-up proof cannot be imported by citing shared ancestry. [2](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/quorum.py#L200-L280)[3](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/ha.py#L931-L1010)

Conditional transition requiring review: old ANY1(B,C) acknowledged WAL only on B; tighten to ANY2(B,C) while C is behind. Installing the new rule alone does not make old WAL durable at C. Reducing the election interrogation requirement before flush-mark catch-up could admit C without B. This is a source-derived proof obligation for the older readiness/transition combination, not a reproduced data-loss claim: exact sync-confirmed state and caller iteration must satisfy the schedule. The code diff establishes absence of the newer explicit guard, not absence of every possible protection. [2](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/quorum.py#L200-L280)

Control restart restores PySyncObj journal/dump; PG restart/rejoin uses its independent native data history. Stop/watchdog/rewind still need their own successful actions after DCS decisions. Metadata snapshot is not a PG backup, SQL native visibility is not DCS apply, lost COMMIT reply is unknown. No build/runtime/PG tests; full PG-specific ha.py/rewind differences remain partial. Newer Patroni tests were not reported as tests of this fork.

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

1. [`patroni/dcs/raft.py:126–148`](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/dcs/raft.py#L126-L148)
2. [`patroni/quorum.py:200–280`](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/quorum.py#L200-L280)
3. [`patroni/ha.py:931–1010`](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/ha.py#L931-L1010)
