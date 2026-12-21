# patroni/patroni: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab`; review 2026-12-18. Bounded source analysis; no upstream changes.

The built-in Raft DCS commits and applies [control commands](#6-exact-log-unit-and-application). Its indexes are separate from [WAL progress](#1-raft-log-and-postgresql-wal). General Patroni coordinates [client-visible role changes](#2-client-operation-during-primary-change), [physical recovery](#3-bootstrap-catch-up-and-rejoin), [standby eligibility](#4-live-membership) and [native synchronous wait](#5-replication-modes-and-acknowledgements). See the [architecture overview](architecture-overview.md) for the paths and the [original study](../../patroni.md) for the general Patroni baseline.

## 1. Raft log and PostgreSQL WAL

| Boundary | Built-in Raft DCS | PostgreSQL |
|---|---|---|
| Received / log head | Last control entry appended at the node | Native receive and write positions |
| Commit barrier | PySyncObj commit index permits control apply | Local WAL flush and optional SyncRep wait use LSNs; neither consults a DCS index |
| Apply barrier | PySyncObj last applied marks applied control commands | Native redo advances replay LSN; no DCS apply limit |

**Verified source.** At the allowed PySyncObj floor, the follower [accepts entries after matching the preceding index and term](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L860-L892). The leader [advances commit from match indexes](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L576-L588). The [apply loop](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L618-L635) executes the committed prefix and reports the result to matching subscribers. Receipt is not evidence of durable storage after power loss. See the [dependency boundary](#dependency-is-a-real-evidence-boundary).

The [Patroni adapter reads the locally applied map](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L315-L318) when it [loads a cluster](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L437-L448). This path does not perform a quorum read. Comparing or updating the leader key is distinct from reading that map. PostgreSQL does not consult the map on WAL delivery, flush, redo or COMMIT. The HA loop can change which standbys must reply, but cannot undo SQL effects by truncating the DCS log. A locally visible, missing WAL suffix can survive on the old timeline; the [repair path](#3-bootstrap-catch-up-and-rejoin) reconciles the data directory.

**Sources:** pinned adapter and PySyncObj code above; [original analysis of the three commit decisions](../../patroni.md#3-three-decisions-about-one-commit); [native PostgreSQL boundary trace](../pg-integration-boundaries.md).

## 2. Client operation during primary change

**Verified source and documentation.** General Patroni evaluates candidate eligibility, gets the leader lock and then enforces the primary role. Returning a successful lock update does not close an old SQL connection. PostgreSQL stop, watchdog reset and route changes have separate completion points. `/primary` and `/read-write` are routing checks for a primary with the lock; `/leader` can also identify a standby leader.

An application or router reconnects after failure. The target starts a new PostgreSQL backend. The old backend's unfinished transaction aborts when it exits. A transaction that crossed local commit can have a different outcome, including a committed result without a received reply. Patroni does not supply a durable SQL request-result registry or a session migration protocol. See [specific failure cases](user-experience.md#3-transactions-and-retry).

**Sources:** [original client and authority traces](../../patroni.md#5-four-architecture-questions), [DCS failure and fencing](../../patroni.md#2-authority-and-fencing), [native retry contract](../../postgresql-synchronous-replication.md#client-retry-contract).

## 3. Bootstrap, catch-up and rejoin

**Verified source.** The Raft adapter configures a `.journal` and a `.dump`. The reviewed library dump contains application state, boundary entries and the control voter set. The leader can [send serialized snapshot chunks](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L1161-L1179) in `append_entries`. When the transfer completes, the follower [loads the dump and resets its journal](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L894-L901). Dump load restores state and applied position; subsequent log apply brings the map forward. This does not install PGDATA. Startup can return when the voting node's local committed prefix is applied, before readiness for writes. The [startup comparison](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L110-L117) is:

```python
        if self.__early_apply_local_log and not self.applied_local_log and self.raftLastApplied == self.raftCommitIndex:
            self.applied_local_log = True
```

The [constructor wait](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L345-L360) also accepts the library ready event. Neither condition certifies PostgreSQL readiness or recent DCS state on all voters.

**General Patroni.** A new standby uses `pg_basebackup -X stream` from the primary or a suitable `clonefrom` replica, or a configured restore. Native recovery starts from the backup checkpoint's redo LSN and uses the required WAL through the backup end and onward on the selected timeline. Patroni refreshes the follow target after the copy. A slot or archive can supply required WAL across the handoff; check actual coverage. A former primary follows the selected history after a timeline check and, when needed and possible, native `pg_rewind`. If the source cannot supply required history or rewind cannot work, reinitialize from a valid copy. No DCS snapshot repairs speculative PostgreSQL pages. Promotion does not impose an exact consensus-certified WAL fork point.

**Sources:** [adapter storage](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L149-L168), [allowed-floor dump and load](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L1307-L1355), [original bootstrap trace](../../patroni.md#5-four-architecture-questions), [promotion and repair trace](../../patroni.md#4-promotion-recovery-and-failure-test).

## 4. Live membership

**Control voters.** The [adapter queries peers for members and requests `add` asynchronously](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L85-L108). Without a discovered list it uses configured peers. The [operator FAQ](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L227-L247) documents status, removal of an unavailable address, nonvoting nodes and a witness. This is separate from changing the PostgreSQL standby population.

**Verified for PySyncObj 0.3.8.** The leader [checks for a pending configuration change](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L1208-L1221) and changes its set [before appending](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L446-L456). Addition changes the peer set immediately and initializes the match index to zero. Removal drops the peer locally; the processing leader rejects removing itself in this branch. The [follower changes its set on receipt and reverses replaced suffix changes](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L869-L892). The [majority check](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L576-L587) uses the local set. **Limit:** these paths establish neither joint consensus nor a caught-up learner gate. Interruption safety and a live leader removal procedure are unverified. A PostgreSQL switchover does not transfer PySyncObj leadership.

**PostgreSQL sets.** The `/sync` policy controls which data nodes can win promotion. `synchronous_standby_names` controls which responders can release a native wait. For steady native quorum mode with `n` active standbys and `k` required replies, `/sync.quorum` is `n-k`. The ordinary automatic candidate in that set needs `n-k` qualifying peer LSN reports; one outside the set needs one more. The [original study](../../patroni.md#5-four-architecture-questions) identifies former-leader and named manual-candidate exceptions. These conditions do not establish fencing.

The [resolver and catch-up mechanism](#data-eligibility-is-independent-of-dcs-elections) order updates to preserve the intersection during normal policy changes. Admission after an empty list checks that PostgreSQL adopted the setting and that the observed walsender reached its target LSN. A successful physical copy does not satisfy those checks alone. Removal of an inactive standby does not require that standby's agreement. After interruption the HA loop reads both policies again. A failed CAS stops the attempt. Plan a PostgreSQL switchover before planned primary retirement; treat built-in DCS voter retirement as a separate task.

**Sources:** pinned adapter, library and project documentation above; [exact peer-set update](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L1226-L1265); [first admission](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/sync.py#L497-L547); [original membership trace](../../patroni.md#5-four-architecture-questions).

## 5. Replication modes and acknowledgements

**General Patroni.** All rows use native physical WAL transport, native PostgreSQL file I/O and native redo. Logical replication is not part of this HA path. The built-in DCS uses PySyncObj TCP for its own commands.

| Policy | Normal PostgreSQL COMMIT wait | Eligibility and limits |
|---|---|---|
| Default asynchronous | No remote wait | An eligible standby can lack acknowledged WAL |
| Manually configured SyncRep with Patroni synchronous policy off | Native wait for configured standbys | The manual wait alone does not bind Patroni promotion to the ACK holder |
| `synchronous_mode: on` | Priority synchronous standbys, normally `FIRST k` | `/sync` records known synchronous nodes. Without strict mode, Patroni can allow standalone commits and restrict promotion |
| `synchronous_mode: quorum` on PostgreSQL 10+ | Native `ANY k` of eligible standbys | An LSN report intersection conditions automatic failover. It does not count DCS voters |
| Strict with either managed synchronous mode | Keep eligible previous names or a blocking placeholder if needed | Favors blocking over standalone writes. An override or canceled wait can still expose unreplicated effects |

With `fsync=on`, `synchronous_commit=on` normally waits for the selected standby flush. `remote_write` can acknowledge before standby flush; `remote_apply` waits for replay. `local` skips the remote wait; `off` can return before local flush. These settings apply at transaction scope. Native sync wait normally delays removal from the primary's active transaction array. Cancellation can end the wait after local commit, and independent standby replay remains possible without a DCS certificate. None of the modes guarantees that every read starts on a current, fully applied history.

**Sources:** [project replication mode documentation](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L7-L36), [strict behavior and cancellation](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L44-L109), [priority and quorum modes](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L149-L191), [PostgreSQL ACK and visibility analysis](../../patroni.md#3-three-decisions-about-one-commit).

## 6. Exact log unit and application

**Verified source and library format at the allowed floor.** The HA loop produces operations such as set-if-absent for the leader or versioned updates to `/sync`. The [adapter constructs the value](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L249-L266) with the key's value and timestamps, including expiry for a TTL. The replicated call includes the key, value and comparison arguments. PySyncObj serializes a method identifier and its arguments, prepends a command-type byte and appends `(command, index, term)`. This is one record per replicated method invocation, not one record per changed key: recursive delete can remove several keys. No-op and membership entries are separate command types.

On apply, the adapter [checks the condition again and sets the key](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L234-L247):

```python
        value['index'] = self.raftLastApplied + 1

        self.__data[key] = value
```

A conditional rejection can leave the map unchanged even though the entry applies. A control leader proposes expiry, and apply deletes only when the old value still matches. Map updates can wake the HA loop. An LSN in status is a sampled number; WAL bytes, SQL commands, rows and pages never enter this log.

**Sources:** [leader and sync writes](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L479-L521), [conditional checks](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L198-L202), [delete and expiry](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L268-L313), [leader-only expiry](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L320-L326), [status and HA event](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L362-L372), [reported LSN](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L405-L407), PySyncObj [serialization](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L1427-L1443), [type and append](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L420-L456) and [membership commands](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L352-L372).

## Data eligibility is independent of DCS elections

The optional Raft DCS is a PySyncObj TTL/CAS map. Leader-key owner, PySyncObj leader and PG primary differ. /sync CAS commits candidate policy; user transactions use stock physical streaming. Witnesses may vote without holding WAL. [1](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L199)

`QuorumStateResolver` models PG (S,n) and DCS (V,q). The invariant includes leader identities and requires election interrogations to intersect every possible ACK set. This can differ from a majority of PostgreSQL nodes. When only the replication factor changes, increasing n precedes decreasing q; increasing q precedes decreasing n. [Factor change](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L446-L467). Interrupted transitions can resume from nonsteady subset states. [2](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)

- **Add active standbys.** If the additions raise the replication factor, update PostgreSQL first and then register those voters. For remaining additions, register voters first and then expand the PostgreSQL list. [Addition branches](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L424-L444).
- **Remove inactive standbys.** While there is room to reduce `/sync.quorum`, the resolver can remove standbys from PostgreSQL first, then from `/sync`. When `/sync.quorum` reaches zero and removals remain, it updates `/sync` first. If all standbys on the current PostgreSQL list become inactive, the resolver clears the voter list before clearing the PostgreSQL list. [Removal branches](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L384-L417). The HA loop can retain a blocking standby setting in strict mode, as described below.

A stricter PG rule cannot retroactively replicate older acknowledged WAL. `quorum_catchup_required` tests `max(old_n−|old_S−new_S|,0)<new_n`. A stricter sync update yields restart before q relaxation; SyncHandler captures a flush mark, invalidates readiness, waits for appropriate physical feedback, and keeps catch-up pending until the DCS rule reflects the stronger guarantee. The HA caller rereads PG after restart, bounds loop time, uses version CAS for /sync, and exits on timeout/CAS failure. Strict mode keeps old eligible voters or a placeholder to block commits; nonstrict mode can intentionally become async. [2](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)[3](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L240-L515)[4](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1115)

## Dependency is a real evidence boundary

requirements.txt permits PySyncObj >=0.3.8 without an exact lock. We downloaded and inspected the allowed minimum 0.3.8, not an asserted deployed version. Its constructor initializes currentTerm=0 and votedFor=None; request_vote updates those fields and sends a vote without writing either to journal. Journal persists command/index/term and delayed commit-index metadata. Application snapshots exclude constructor-owned fields. Its leader commit loop counts replicated entries without the Figure 8 current-term condition. These conclusions apply to this exact library artifact and must not be silently transferred to every newer release. [5](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/requirements.txt#L1-L18)

Executed isolated source harness: vote for B in term 7; another candidate C in the same process gets no vote; destroy/reopen the same real journal; currentTerm is 0; C receives a vote in term 7. Capturing Transport replaces networking, not the library vote handler or file journal. This demonstrates loss of stable vote across object reconstruction, violating Figure 2's stable-term/vote requirement in that allowed dependency. It is not a running Patroni cluster split-brain test or power-loss test. Archive SHA256: b1762334f51b77b8e2b072c8d2ee30a6552ce800f2e88a2a5fe311dc8a98832a. See the [portable harness](experiments/README.md).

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
