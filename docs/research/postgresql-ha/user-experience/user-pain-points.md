# PostgreSQL-cluster client pain points: priorities for PGiraffe

[Русский](user-pain-points.ru.md) · [Registry](README.md) · [Comparison](comparison.md)

**Result:** 17 problems distilled from 18 topologies and 36 scenario classes. Main consequences concern acknowledged-history loss, uncertain outcomes and incorrect context/freshness assumptions, followed by unavailability and recovery obligations. This is a static summary of pinned mechanisms, not incident frequency or deployed-cluster results.

## 1. Reading guide and prioritization

**P0 — correctness:** acknowledged-change loss, duplicate operations or incorrect results under stated conditions. **P1 — availability/recovery:** work stops, awaits external conditions or needs session/Tx recovery. **P2 — compatibility/latency:** extra contracts, queues, lifecycles and application configuration. **P3 — diagnosis:** harder cause identification and action selection. Levels rank architectural attention, not SLA, affected-user counts or probability.

Within P0, acknowledged-history loss comes first, then retry/cancel errors and correctness dependence on context/reads. P1 starts with application recovery and ACK waiting, followed by manual/control dependencies. This is a qualitative order under comparable requirements, not a universal workload scale. **P0** (*) applies where business correctness depends on state/freshness; predictable unsupported prepared/temp failures usually belong to P2, while permitted stale reads are not inherently defects. P2 assumes bounded waits or recoverable incompatibility; prolonged widespread unavailability raises severity to P1. P3 ranks cause identification without lowering the underlying failure severity.

All cards inherit [versions/settings](settings.md): PG/libpq 18.7, Patroni 5.0.0, etcd 3.6.0 or Consul 1.22.0, an Odyssey RC snapshot and PgBouncer 1.26.2; PG ×3 and baseline ASYNC; poolers use S, chains S/S, and direct access uses native PG sessions without pooling. T, SYNC/strict and RO are labeled variants. Summary condition codes expand in the matrix; no condition is implicit. Linking a dossier does not imply the problem occurs on every request.

**Evidence:** K/D denotes local code/documented mechanisms linked under Evidence; A denotes client consequences under stated conditions; priorities/requirements are design judgments. Complete binary-chain compatibility and every combined failure are unproved; O items are separate. COMMIT ambiguity and session loss already exist with [single PG](baseline.md), rather than being unique HA-product faults. Requirements refine [product principles](../../../project-principles.md) and are not implemented PGiraffe guarantees.

## 2. Summary in descending priority

| Priority | Problem | Consequence | Where and under which condition | PGiraffe requirement |
| --- | --- | --- | --- | --- |
| P0 | [UX01](#ux01) — An acknowledged write can disappear after failover | An acknowledged change disappears. | [ASYNC](#conditions), [All 18](#ux01) | For a stated failure class, successful ACK must mean the operation survives failover; weaker guarantees must be explicit. |
| P0 | [UX02](#ux02) — A disconnect leaves the outcome unknown; retry can duplicate the operation | Retry can create a duplicate. | [RESP](#conditions), [All 18](#ux02) | Define an outcome-lookup and safe-retry contract, including an honest unknown status; Raft alone must not imply exactly-once. |
| P0 | [UX03](#ux03) — Cancellation or timeout does not mean the write was undone | The write survives a cancellation report. | [CXL](#conditions), [All 18](#ux03) | Distinguish operation outcome from cancellation outcome; cancelling a wait must not silently mean no write or satisfaction of required cross-node durability. |
| P0* | [UX04](#ux04) — The next query can receive a different SQL-session context | Feature failure or incorrect SQL context. | [STATE](#conditions), [With pooler](#ux04) | Preserve declared session semantics for supported features; explicitly reject or document unsupported combinations rather than imply silent compatibility. |
| P0* | [UX05](#ux05) — A read can show old data after a successful write | Old state is mistaken for the latest. | [RO](#conditions), [All 18](#ux05) | Define observable read guarantees, including read-your-writes, and copy-selection conditions; one address must not substitute for a freshness contract. |
| P1 | [UX06](#ux06) — Failover requires recreating the session and restarting work | Tx/streams stop; session state is lost. | [LOSS](#conditions), [All 18](#ux06) | Provide predictable reconnection and explicit connection/session/Tx/stream preservation boundaries; a new endpoint must not imply continuation of the old Tx. |
| P1 | [UX07](#ux07) — A live primary can stop acknowledging writes because of replicas | COMMIT waits on a live primary. | [SYNC](#conditions), [All 18](#ux07) | Make the durability/availability trade-off explicit; expose agreement waiting and avoid silently weakening the guarantee. |
| P1 | [UX08](#ux08) — Primary failure leaves work waiting for an administrator | Work awaits manual promotion. | [MAN](#conditions), [X0, D1–D5](#ux08) | With an eligible candidate, normal switching should not require manual promotion; inability to switch needs a clear reason. |
| P1 | [UX09](#ux09) — The new primary is ready while the client route still targets the old one | The role changed but the write path is not ready. | [M](#conditions), [B route: D2/D3, G/I1, H2/H3](#ux09) | Coordinate role changes with client-route recovery without a mandatory manual step in supported scenarios. |
| P1 | [UX10](#ux10) — Control-layer failure can interrupt access to an otherwise healthy database | Control unavailability affects SQL. | [CTL](#conditions), [Patroni + DCS](#ux10) | Specify availability dependence on leader authority and expose the recovery stage; continued-operation modes need explicit conditions. |
| P1 | [UX11](#ux11) — A healthy PG cluster becomes unreachable through its client infrastructure | Healthy PG instances cannot be reached. | [HOP](#conditions), [With pooler](#ux11) | A surviving data copy needs a reachable client path within stated failure domains; entry-point redundancy must be explicit. |
| P2 | [UX12](#ux12) — Infrastructure maintenance can interrupt sessions without a PG failure | Planned maintenance needs reconnect. | [MAINT](#conditions), [With pooler](#ux12) | Specify upgrade/drain client guarantees, covering new connections, existing sessions and open Tx. |
| P2 | [UX13](#ux13) — A request waits for a connection before PostgreSQL starts executing it | Queueing consumes budget before SQL execution. | [QUEUE](#conditions), [With pooler](#ux13) | Expose queue/admission stages, bound waiting and explain rejection; assess efficiency alongside user latency. |
| P2 | [UX14](#ux14) — Multiple timeouts do not form a clear operation deadline | Wait bounds and retry timing are unclear. | [TIME](#conditions), [All 18](#ux14) | Provide a clear budget/wait stage and expiry behavior; settings must not be presented as an absolute recovery deadline. |
| P2 | [UX15](#ux15) — Two entry points to one cluster behave differently | One cluster exposes different client contracts. | [BRANCH](#conditions), [D3, I1, H3](#ux15) | Provide one understandable client contract; if multiple entries exist, specify equivalence or differences. |
| P2 | [UX16](#ux16) — The application must know multiple PostgreSQL addresses | Topology enters application configuration. | [DSN](#conditions), [X0, E, H0](#ux16) | Where possible hide membership/primary changes behind a stable client address, retaining explicit routing and availability guarantees. |
| P3 | [UX17](#ux17) — Similar-looking errors require fundamentally different actions | Choosing rollback/reconnect/retry is harder. | [DIAG](#conditions), [All 18](#ux17) | Provide diagnosable errors with stage and known outcome, retaining unknown explicitly; document permitted application actions. |

## 3. Problem cards

<a id="ux01"></a>

### UX01 · P0 — An acknowledged write can disappear after failover

**The application received a successful COMMIT, but the new primary lacks the changes. A user sees a vanished order, payment record or other completed operation.**

**Mechanism and conditions:** Baseline ASYNC ACK means local durability: the standby selected for promotion may not yet have received the WAL. Switching selects one history; former-primary follow/rewind/reinitialize does not automatically merge lost writes into it. This is a permitted ASYNC trade-off, not an established implementation defect. [ASYNC](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Agree on acceptable data loss; if necessary select stronger ACK and candidate-eligibility policies. Reconcile business state after divergence; external effects may remain.

**Difference from single PG:** Single PG does not select a lagging failover copy. Physical loss of its disk is a different scenario and remains possible.

**PGiraffe requirement:** For a stated failure class, successful ACK must mean the operation survives failover; weaker guarantees must be explicit.

**Evidence:** [F01](scenario-catalog.md#f01), [F10](scenario-catalog.md#f10), [F14](scenario-catalog.md#f14), [C03](scenario-catalog.md#c03). K/D: [PG-COMMIT](sources.md#pg-commit) [PG-WAL](sources.md#pg-wal) [PAT-CANDIDATE](sources.md#pat-candidate) [PAT-REJOIN](sources.md#pat-rejoin). The consequence is A under the stated conditions.

<a id="ux02"></a>

### UX02 · P0 — A disconnect leaves the outcome unknown; retry can duplicate the operation

**The client did not receive the COMMIT response and cannot tell whether changes were saved. Retrying can create a second business operation; not retrying can leave the user without a clear result.**

**Mechanism and conditions:** A response can be lost before the PG decision, during sync wait or after commit; EOF alone cannot distinguish these windows. Poolers and libpq reset add no universal deduplication. Under ASYNC, an absent result on the new primary does not prove the former primary never executed it (UX01). [RESP](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Store the operation identifier/result atomically with the business change where the application supports this; establish the outcome before retrying. Specify external effects and identifier retention separately.

**Difference from single PG:** Lost-response ambiguity already exists with single PG. Clustering adds disconnect points and history selection, not the underlying ambiguity.

**PGiraffe requirement:** Define an outcome-lookup and safe-retry contract, including an honest unknown status; Raft alone must not imply exactly-once.

**Evidence:** [C01](scenario-catalog.md#c01), [C02](scenario-catalog.md#c02), [C03](scenario-catalog.md#c03), [C05](scenario-catalog.md#c05), [F08](scenario-catalog.md#f08), [F09](scenario-catalog.md#f09). K/D: [PG-COMMIT](sources.md#pg-commit) [PG-RESET](sources.md#pg-reset) [PG-RESULT](sources.md#pg-result). The consequence is A under the stated conditions.

<a id="ux03"></a>

### UX03 · P0 — Cancellation or timeout does not mean the write was undone

**The application reports cancellation although the operation may have completed and changed data. Synchronous waiting is especially surprising: cancellation ends the wait while local commit remains.**

**Mechanism and conditions:** A client deadline does not roll back; successful libpq Cancel dispatch does not acknowledge cancellation outcome. In `SyncRepWaitForLSN`, `QueryCancelPending` emits WARNING and ends waiting without undo. Ordinary SQL cancellation with `57014` is a different path; read the final result and warnings. [CXL](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Distinguish execution cancellation, ending ACK waiting and a lost response. Check outcomes under UX02 before retrying; an exception is not proven rollback.

**Difference from single PG:** Ordinary cancellation/deadlines already have this boundary with single PG; the sync-wait window appears when synchronous replication is enabled.

**PGiraffe requirement:** Distinguish operation outcome from cancellation outcome; cancelling a wait must not silently mean no write or satisfaction of required cross-node durability.

**Evidence:** [U07](scenario-catalog.md#u07), [C02](scenario-catalog.md#c02), [C04](scenario-catalog.md#c04), [F08](scenario-catalog.md#f08). K/D: [PG-CANCEL](sources.md#pg-cancel) [PG-SYNC](sources.md#pg-sync) [PG-RESULT](sources.md#pg-result). The consequence is A under the stated conditions.

<a id="ux04"></a>

### UX04 · P0* — The next query can receive a different SQL-session context

**The application expects its previous session settings/objects, but a backend change causes an error or different context. State-dependent business logic can produce an incorrect result.**

**Mechanism and conditions:** T can change backends between transactions; any T hop removes a general one-PG-session affinity promise. Arbitrary state, session advisory locks, temp tables and held cursors are not generally portable; SQL PREPARE differs from protocol Parse/Bind. Tracked GUCs and protocol prepared statements do have support: for example, PgBouncer 1.26.2 with PG18 tracks search_path. This is not a blanket SET/prepared prohibition. [STATE](#conditions).

**Where:** [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Check application features against the compatibility matrix; choose S or Tx-local state and supported virtualization. LISTEN needs separate pinning/lifetime consideration; evaluate P restrictions separately.

**Difference from single PG:** A stable direct PG session keeps its backend across Tx. This is a pooling-mode condition; S without backend loss does not introduce that change.

**PGiraffe requirement:** Preserve declared session semantics for supported features; explicitly reject or document unsupported combinations rather than imply silent compatibility.

**Evidence:** [U04](scenario-catalog.md#u04), [U05](scenario-catalog.md#u05), [U10](scenario-catalog.md#u10), [U11](scenario-catalog.md#u11), [U12](scenario-catalog.md#u12), [U13](scenario-catalog.md#u13), [X02](scenario-catalog.md#x02). K/D: [OD-DETACH](sources.md#od-detach) [OD-GUC](sources.md#od-guc) [OD-PREP](sources.md#od-prep) [OD-PREP-SQL](sources.md#od-prep-sql) [PB-POOL](sources.md#pb-pool) [PB-GUC](sources.md#pb-guc) [PB-PREP](sources.md#pb-prep) [PG-LOCK](sources.md#pg-lock) [PG-CURSOR](sources.md#pg-cursor) [PG-LISTEN](sources.md#pg-listen). The consequence is A under the stated conditions.

[Session-feature matrix and P restrictions](session-compatibility.md) · [Unverified O2/O6 variants](#open-questions)

<a id="ux05"></a>

### UX05 · P0* — A read can show old data after a successful write

**A user saves a change, refreshes the screen and does not see it through the RO route. Treating that response as the latest state can lead to an incorrect business decision.**

**Mechanism and conditions:** Standby replay can lag; RO role and balancing do not establish read-your-writes. `remote_apply` concerns the selected sync replica, not every replica. Snapshot rules also apply: replay does not refresh an already-held snapshot; READ COMMITTED can obtain a fresh one for a new query. [RO](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** For critical reads, choose the primary with a suitable snapshot or establish an explicit causal/LSN condition on the selected copy. Make permitted staleness explicit.

**Difference from single PG:** Snapshot constraints also exist with single PG; inter-node lag is added by replication. The baseline RW route is not classified as a lagging RO read.

**PGiraffe requirement:** Define observable read guarantees, including read-your-writes, and copy-selection conditions; one address must not substitute for a freshness contract.

**Evidence:** [U14](scenario-catalog.md#u14), [F03](scenario-catalog.md#f03), [F10](scenario-catalog.md#f10). K/D: [PG-WAL](sources.md#pg-wal) [PG-SYNC](sources.md#pg-sync) [PG-SNAPSHOT](sources.md#pg-snapshot) [OD-TSA](sources.md#od-tsa) [PB-HOST](sources.md#pb-host). The consequence is A under the stated conditions.

<a id="ux06"></a>

### UX06 · P1 — Failover requires recreating the session and restarting work

**A primary change does not move an executing query or open transaction to the new server. The application must reconnect, restore context and resolve interrupted work.**

**Mechanism and conditions:** Losing the used PG backend destroys its session resources; active-backend failure can also disconnect its linked pooler client. `PQreset` creates a new connection. COPY/partial results do not resume automatically; LISTEN and locks need a new lifecycle. Detached clients on other pools need not disconnect. [LOSS](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Reconnect, restore required state, establish COMMIT outcome and retry the whole operation where permitted. Long streams need application checkpointing/deduplication; after LISTEN reconnect, reread durable state.

**Difference from single PG:** Single-PG backend loss also ends the session. A cluster can provide another copy, but it does not contain the former session memory.

**PGiraffe requirement:** Provide predictable reconnection and explicit connection/session/Tx/stream preservation boundaries; a new endpoint must not imply continuation of the old Tx.

**Evidence:** [U05](scenario-catalog.md#u05), [U08](scenario-catalog.md#u08), [U10](scenario-catalog.md#u10), [U11](scenario-catalog.md#u11), [U12](scenario-catalog.md#u12), [U13](scenario-catalog.md#u13), [F01](scenario-catalog.md#f01), [F02](scenario-catalog.md#f02), [F08](scenario-catalog.md#f08), [F09](scenario-catalog.md#f09), [F14](scenario-catalog.md#f14), [C05](scenario-catalog.md#c05). K/D: [PG-RESET](sources.md#pg-reset) [PG-LISTEN](sources.md#pg-listen) [PG-CURSOR](sources.md#pg-cursor) [OD-FAIL](sources.md#od-fail) [PB-FAIL](sources.md#pb-fail) [PAT-SWITCH](sources.md#pat-switch). The consequence is A under the stated conditions.

<a id="ux07"></a>

### UX07 · P1 — A live primary can stop acknowledging writes because of replicas

**The primary connection is healthy but COMMIT keeps waiting for acknowledgements. The system appears stuck to the user although SQL may already have committed locally.**

**Mechanism and conditions:** With SYNC and `synchronous_commit=on`, ACK depends on a required sync copy; strict policy does not remove that requirement when none is available. One standby failure does not always block progress: another eligible copy can be selected. Pool queueing and DCS quorum are different waits. [SYNC](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Bound waiting, distinguish sync stalls from primary loss and track outcomes. Do not automatically replay a stuck COMMIT: see UX02–UX03.

**Difference from single PG:** Single PG has no remote ACK, though local I/O and lock waits can also delay operations.

**PGiraffe requirement:** Make the durability/availability trade-off explicit; expose agreement waiting and avoid silently weakening the guarantee.

**Evidence:** [F03](scenario-catalog.md#f03), [F10](scenario-catalog.md#f10), [C02](scenario-catalog.md#c02), [C04](scenario-catalog.md#c04). K/D: [PG-COMMIT](sources.md#pg-commit) [PG-SYNC](sources.md#pg-sync) [PAT-CANDIDATE](sources.md#pat-candidate). The consequence is A under the stated conditions.

<a id="ux08"></a>

### UX08 · P1 — Primary failure leaves work waiting for an administrator

**A healthy replica exists but no new primary is appointed automatically. Users wait for manual history selection and promotion; connection pooling does not remove that pause.**

**Mechanism and conditions:** X0/D1–D5 have no HA controller; X0 does not consume etcd for management. An operator must select an eligible copy, end old writable authority, promote and arrange node rejoining. TSA only discovers an existing role. [MAN](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md).

**Application action:** Wait for the procedure, then reconnect using the normal route. Do not make the application appoint a primary or write to arbitrary reachable PG.

**Difference from single PG:** Single PG likewise has no automatic replacement. Here another copy exists, but without management it does not automatically become an available primary.

**PGiraffe requirement:** With an eligible candidate, normal switching should not require manual promotion; inability to switch needs a clear reason.

**Evidence:** [F01](scenario-catalog.md#f01), [F02](scenario-catalog.md#f02), [F14](scenario-catalog.md#f14). K/D: [PG-PROMOTE](sources.md#pg-promote) [PAT-DCS](sources.md#pat-dcs) [ETCD-KV](sources.md#etcd-kv) [OD-TSA](sources.md#od-tsa) [PB-HOST](sources.md#pb-host). The consequence is A under the stated conditions.

<a id="ux09"></a>

### UX09 · P1 — The new primary is ready while the client route still targets the old one

**A new primary has been selected, yet the application still fails through PgBouncer. In the selected profile, access recovers only after a separate destination update.**

**Mechanism and conditions:** Route M means an operator host update and RELOAD; S can retain old connections until release, while earlier closure disconnects clients. In parallel it concerns the B branch. This does not describe every PgBouncer deployment: additional integration can automate routing. Odyssey selects PG in both serial layouts, so M is not attributed to them here. [M](#conditions).

**Where:** [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md).

**Application action:** Wait for route update, create a new session and resolve earlier outcomes. Distinguish PG readiness from pooler-path readiness.

**Difference from single PG:** Single PG has no switch between copies; changing its server address likewise needs a route update.

**PGiraffe requirement:** Coordinate role changes with client-route recovery without a mandatory manual step in supported scenarios.

**Evidence:** [U02](scenario-catalog.md#u02), [F01](scenario-catalog.md#f01), [F02](scenario-catalog.md#f02), [F13](scenario-catalog.md#f13). K/D: [PB-HOST](sources.md#pb-host) [PB-RELOAD](sources.md#pb-reload) [PB-FAST](sources.md#pb-fast) [PAT-ROLE](sources.md#pat-role). The consequence is A under the stated conditions.

<a id="ux10"></a>

### UX10 · P1 — Control-layer failure can interrupt access to an otherwise healthy database

**PG hosts can remain reachable while writes stop or no new primary is appointed because of control dependencies. TCP or SELECT success is insufficient evidence of usable primary authority.**

**Mechanism and conditions:** With DCS unavailable, baseline Patroni (`failsafe_mode=false`, not paused) demotes the primary. Peer REST affects candidate evaluation and failsafe; one REST error need not immediately close SQL. Failsafe continues an existing leader only under its conditions, rather than electing a new leader without DCS. [CTL](#conditions).

**Where:** [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Use the agreed client route, await eligible recovery within a deadline and distinguish control unavailability from SQL errors. Do not bypass role selection.

**Difference from single PG:** Single PG has no external coordination layer. Unconsumed etcd in X0 does not introduce this dependency.

**PGiraffe requirement:** Specify availability dependence on leader authority and expose the recovery stage; continued-operation modes need explicit conditions.

**Evidence:** [F06](scenario-catalog.md#f06), [F07](scenario-catalog.md#f07), [F11](scenario-catalog.md#f11), [F12](scenario-catalog.md#f12). K/D: [PAT-DCSError](sources.md#pat-dcserror) [PAT-DEMO](sources.md#pat-demo) [PAT-PEER](sources.md#pat-peer) [PAT-FAILSAFE](sources.md#pat-failsafe) [PAT-CONSUL-LOCK](sources.md#pat-consul-lock) [PAT-ETCD](sources.md#pat-etcd). The consequence is A under the stated conditions.

<a id="ux11"></a>

### UX11 · P1 — A healthy PG cluster becomes unreachable through its client infrastructure

**The database keeps running, but a pooler or used network hop fails and blocks application access. Multiple PG nodes do not automatically make the client entry point redundant.**

**Mechanism and conditions:** Baseline has one entry of each used type without additional frontend HA. Serial paths need both hops; a parallel-branch failure need not affect the other branch. A live frontend during downstream failure does not preserve Tx either. [HOP](#conditions).

**Where:** [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Reconnect after recovery or through a preconfigured alternate entry; check sent-write outcomes. Switching branches creates a new session.

**Difference from single PG:** Direct single PG has no added pooler hop; its own network and endpoint can still fail.

**PGiraffe requirement:** A surviving data copy needs a reachable client path within stated failure domains; entry-point redundancy must be explicit.

**Evidence:** [F04](scenario-catalog.md#f04), [F08](scenario-catalog.md#f08), [F09](scenario-catalog.md#f09), [X02](scenario-catalog.md#x02). K/D: [OD-FAIL](sources.md#od-fail) [PB-FAIL](sources.md#pb-fail) [PG-COMMIT](sources.md#pg-commit). The consequence is A under the stated conditions.

<a id="ux12"></a>

### UX12 · P2 — Infrastructure maintenance can interrupt sessions without a PG failure

**The application loses a connection during pooler maintenance even though the PG cluster did not switch. Reconnection/session recovery are therefore needed for planned work too.**

**Mechanism and conditions:** The examined Odyssey online restart gradually drops old connections between Tx by default. PgBouncer WAIT_FOR_CLIENTS waits for clients to leave; forced termination can disconnect them, while rolling procedures need extra conditions. An arbitrary RELOAD is not claimed to drop every connection. [MAINT](#conditions).

**Where:** [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Support reconnection/session restoration and account for maintenance. Graceful must not be interpreted as session preservation or active-Tx migration.

**Difference from single PG:** PG restart also interrupts sessions; a separate pooler adds another independent maintenance lifecycle.

**PGiraffe requirement:** Specify upgrade/drain client guarantees, covering new connections, existing sessions and open Tx.

**Evidence:** [F05](scenario-catalog.md#f05), [C05](scenario-catalog.md#c05). K/D: [OD-RESTART](sources.md#od-restart) [PB-RESTART](sources.md#pb-restart) [PB-RELOAD](sources.md#pb-reload) [PB-FAST](sources.md#pb-fast). The consequence is A under the stated conditions.

<a id="ux13"></a>

### UX13 · P2 — A request waits for a connection before PostgreSQL starts executing it

**The user sees a slow operation or timeout caused by backend acquisition. Long transactions/streams retain scarce connections and delay other clients.**

**Mechanism and conditions:** The selected pool cap is 20 backends per examined db/user/endpoint pair and its wait budget is 10s; this is not a global PG cap. T does not release a backend inside open Tx; S retains it longer. In serial an outer slot can await the inner pool; parallel branches have independent queues. [QUEUE](#conditions).

**Where:** [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Bound concurrency/Tx duration, distinguish acquisition from SQL execution and use bounded retries. A pool timeout is not necessarily a slow PG query.

**Difference from single PG:** Direct PG also has resource/max_connections limits but lacks this external pool queue.

**PGiraffe requirement:** Expose queue/admission stages, bound waiting and explain rejection; assess efficiency alongside user latency.

**Evidence:** [U03](scenario-catalog.md#u03), [U08](scenario-catalog.md#u08), [U09](scenario-catalog.md#u09), [F15](scenario-catalog.md#f15), [X02](scenario-catalog.md#x02). K/D: [OD-ATTACH](sources.md#od-attach) [OD-DETACH](sources.md#od-detach) [PB-TIMEOUT](sources.md#pb-timeout) [PB-POOL](sources.md#pb-pool). The consequence is A under the stated conditions.

<a id="ux14"></a>

### UX14 · P2 — Multiple timeouts do not form a clear operation deadline

**The application bounded one stage but keeps waiting on another: connect, backend acquisition, SQL or failover. Users cannot easily tell how long to wait or whether retry is safe.**

**Mechanism and conditions:** libpq connect_timeout bounds individual attempts, not all recovery; pool waits and PG statement_timeout are separate timers. DCS, detection, promotion, routing and session restoration add stages. Their settings do not prove an RTO; a local deadline does not end server execution (UX03). [TIME](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Maintain an overall operation budget and bounded reconnect/retry using remaining time. Resolve write outcomes separately after the budget expires.

**Difference from single PG:** Single PG also has multiple timers; clustering adds role/routing/control recovery, while poolers add waits.

**PGiraffe requirement:** Provide a clear budget/wait stage and expiry behavior; settings must not be presented as an absolute recovery deadline.

**Evidence:** [U01](scenario-catalog.md#u01), [U03](scenario-catalog.md#u03), [U07](scenario-catalog.md#u07), [F01](scenario-catalog.md#f01), [F13](scenario-catalog.md#f13), [F15](scenario-catalog.md#f15), [C05](scenario-catalog.md#c05). K/D: [PG-CONNECT](sources.md#pg-connect) [OD-CONFIG](sources.md#od-config) [PB-TIMEOUT](sources.md#pb-timeout) [PB-RETRY](sources.md#pb-retry) [PAT-ROLE](sources.md#pat-role). The consequence is A under the stated conditions.

<a id="ux15"></a>

### UX15 · P2 — Two entry points to one cluster behave differently

**One application has recovered through Odyssey while another still cannot work through PgBouncer. Changing addresses does not continue the former session or transaction.**

**Mechanism and conditions:** In the selected parallel profile, O uses TSA and B uses M routing; queues and modes are independent. There is no shared atomic endpoint switch or automatic client migration between products. This does not describe a serial path. [BRANCH](#conditions).

**Where:** [D3](pg-parallel-manual/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [H3](patroni-consul-parallel/user-experience.md).

**Application action:** Know the chosen entry contract and repeat connect/session setup when switching branches. Define address selection and outcome checks in advance.

**Difference from single PG:** Direct single PG has no two different client layers to the same system.

**PGiraffe requirement:** Provide one understandable client contract; if multiple entries exist, specify equivalence or differences.

**Evidence:** [U01](scenario-catalog.md#u01), [U02](scenario-catalog.md#u02), [F04](scenario-catalog.md#f04), [F13](scenario-catalog.md#f13), [X02](scenario-catalog.md#x02). K/D: [OD-TSA](sources.md#od-tsa) [PB-HOST](sources.md#pb-host) [PB-RELOAD](sources.md#pb-reload) [PG-RESET](sources.md#pg-reset). The consequence is A under the stated conditions.

<a id="ux16"></a>

### UX16 · P2 — The application must know multiple PostgreSQL addresses

**Instead of one server address, the application receives a PG-host list and primary-selection rules. Membership changes or a stale DSN can complicate new connections.**

**Mechanism and conditions:** In selected direct access, libpq tries pg1/pg2/pg3 with `target_session_attrs=read-write` on a new connect. Selection is already automatic, but the host list remains application configuration; an existing socket does not follow a new primary. No separate service endpoint was added here. [DSN](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [H0](patroni-consul-direct/user-experience.md).

**Application action:** Maintain the DSN/selection parameters and create a new connection after failure. Do not implement application leader elections instead of libpq/controller selection.

**Difference from single PG:** Single PG also needs an address, but not a list of interchangeable copies and role selection.

**PGiraffe requirement:** Where possible hide membership/primary changes behind a stable client address, retaining explicit routing and availability guarantees.

**Evidence:** [U01](scenario-catalog.md#u01), [U02](scenario-catalog.md#u02), [F01](scenario-catalog.md#f01), [F13](scenario-catalog.md#f13), [C05](scenario-catalog.md#c05). K/D: [PG-CONNECT](sources.md#pg-connect) [PG-RESET](sources.md#pg-reset). The consequence is A under the stated conditions.

<a id="ux17"></a>

### UX17 · P3 — Similar-looking errors require fundamentally different actions

**The application sees ERROR, timeout or disconnect, yet one case needs rollback, another reconnect and another COMMIT lookup. Misclassification delays recovery or leads to unsafe retry.**

**Mechanism and conditions:** PG SQLSTATE, pooler messages and local libpq errors have different origins; disconnects may carry no SQLSTATE. `25P02` denotes an aborted Tx; `40001`/`40P01` need whole-Tx retry policy; PgBouncer can use `08P01` for its own errors. Poolers add frontend auth, downstream auth and queueing stages. [DIAG](#conditions).

**Where:** [X0](pg-etcd-unconsumed/user-experience.md), [D1](pg-odyssey-manual/user-experience.md), [D2](pg-pgbouncer-manual/user-experience.md), [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md), [E](patroni-etcd-direct/user-experience.md), [F](patroni-etcd-odyssey/user-experience.md), [G](patroni-etcd-pgbouncer/user-experience.md), [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md), [H0](patroni-consul-direct/user-experience.md), [H1](patroni-consul-odyssey/user-experience.md), [H2](patroni-consul-pgbouncer/user-experience.md), [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md).

**Application action:** Classify origin, stage and outcome certainty; read PGresult/warnings and choose rollback/reconnect/retry by cause. Do not describe C libpq errors as specific Java/Python exceptions.

**Difference from single PG:** Single PG also needs error classification. Clusters/poolers add origins and stages; P3 ranks the diagnostic burden, while unsafe-retry consequences are covered by UX02–UX03.

**PGiraffe requirement:** Provide diagnosable errors with stage and known outcome, retaining unknown explicitly; document permitted application actions.

**Evidence:** [U01](scenario-catalog.md#u01), [U03](scenario-catalog.md#u03), [U06](scenario-catalog.md#u06), [U07](scenario-catalog.md#u07), [U09](scenario-catalog.md#u09), [F08](scenario-catalog.md#f08), [F09](scenario-catalog.md#f09), [F15](scenario-catalog.md#f15). K/D: [PG-CODES](sources.md#pg-codes) [PG-ERROR](sources.md#pg-error) [PG-RESULT](sources.md#pg-result) [PB-ERROR](sources.md#pb-error) [PB-TIMEOUT](sources.md#pb-timeout) [OD-FAIL](sources.md#od-fail) [PB-AUTH](sources.md#pb-auth) [OD-AUTH](sources.md#od-auth). The consequence is A under the stated conditions.

## 4. Configuration applicability

<a id="conditions"></a>

### Conditions and notation

A cell code denotes conditional applicability; “—” means this mechanism is absent from the selected profile, not that no failures exist. `(branch)` means the used parallel branch, B only for M; `(chain)` refers to one/both serial hops. Codes qualify each card: LOSS does not mean data loss, and RESP does not prove rollback.

| Code | Required condition / exclusions |
| --- | --- |
| ASYNC | ASYNC + primary loss/isolation + promotion of a copy lacking an acknowledged write. Not generalized to SYNC with all conditions met; forced promotion, cancelled sync waits and loss of all ACK holders are separate boundaries. |
| RESP | Request/COMMIT sent but final response missing; any replication/pool mode. Normal uninterrupted success is not classified as uncertain. |
| CXL | Deadline or Cancel during execution; special C04 applies only during SYNC wait after local commit. Effective ordinary SQL cancellation with ERROR has a different outcome. |
| STATE | T on the used branch or an examined serial hop + unsupported cross-Tx state dependence. In O→B the fixed-host inner B stays S; T concerns outer O; O1 remains for both serial orders. Stable S/S excluded. PB/P rejects transaction blocks; the full Odyssey/P contract remains O6. |
| RO | Separately configured RO route + a freshness requirement it does not ensure. Baseline is RW-only, so RO is a variant, not a claim about every SELECT. ASYNC lag, remote_apply and isolation/snapshot are distinct. |
| LOSS | Loss/role-transition shutdown of the used PG backend/session; concerns affected work, not every client in every pool. T does not migrate open Tx. |
| SYNC | SYNC variant, synchronous_commit=on and missing required ACK. Patroni strict=true; manual uses specified FIRST 1. ASYNC without that wait is excluded. |
| MAN | Manual X0/D1–D5: no additional HA controller, primary lost or role changing. Unconsumed etcd does not appoint primary. |
| M | Selected M routing only. D3/I1/H3: B branch; O uses TSA. Odyssey selects PG in both O→B and B→O serial layouts: M is not assigned to those rows. |
| CTL | Patroni + consumed etcd/Consul with inadequate authority/candidate connectivity; baseline failsafe=false, paused off, watchdog off. Not every REST event stops PG; a global safety verdict remains O4. |
| HOP | Used pooler/hop failure with the selected sole entry of that type. Parallel: affected branch only; serial: any required hop. Additional frontend HA is not assumed. |
| MAINT | Restart/upgrade or route changes closing connections, not every RELOAD. Parallel: maintained branch; serial: any used pooler. Exact cross-product handoff remains unproved. |
| QUEUE | Saturated pool/slow downstream: work awaits admission or long Tx retains capacity. Parallel: selected-branch queue; serial: potentially nested queues. Direct PG lacks this queue. |
| TIME | Multiple connect/recovery/execution attempts or stages; the application owns the overall deadline. This does not claim every operation misses its deadline. |
| BRANCH | Parallel only, with independent endpoints and selected O/TSA versus B/M. Does not apply to either serial order. |
| DSN | Selected direct libpq multi-host profile without a separate stable service endpoint; concerns DSN membership/new connects, not application-led leader elections. |
| DIAG | An error/wait has occurred and its cause must be classified. Poolers add origins; direct access retains PG/libpq and role-recovery stages. P3 ranks diagnosis, not every underlying failure severity. |

Compositions/exact connection paths are in the dossier headers, using the [registry](README.md) IDs. All 18 profiles appear below. Manual/unconsumed-etcd overlays retain the registry conditions; unconfigured Patroni without a selected DCS is not turned into an operational nineteenth configuration.

### Manual control / unconsumed etcd

| Problem | [X0](pg-etcd-unconsumed/user-experience.md) | [D1](pg-odyssey-manual/user-experience.md) | [D2](pg-pgbouncer-manual/user-experience.md) | [D3](pg-parallel-manual/user-experience.md) | [D4](pg-odyssey-pgbouncer-manual/user-experience.md) | [D5](pg-pgbouncer-odyssey-manual/user-experience.md) |
| --- | --- | --- | --- | --- | --- | --- |
| <a id="matrix-ux01"></a> [UX01](#ux01) | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC |
| <a id="matrix-ux02"></a> [UX02](#ux02) | RESP | RESP | RESP | RESP | RESP | RESP |
| <a id="matrix-ux03"></a> [UX03](#ux03) | CXL | CXL | CXL | CXL | CXL | CXL |
| <a id="matrix-ux04"></a> [UX04](#ux04) | — | STATE | STATE | STATE(branch) | STATE(chain) | STATE(chain) |
| <a id="matrix-ux05"></a> [UX05](#ux05) | RO | RO | RO | RO | RO | RO |
| <a id="matrix-ux06"></a> [UX06](#ux06) | LOSS | LOSS | LOSS | LOSS | LOSS | LOSS |
| <a id="matrix-ux07"></a> [UX07](#ux07) | SYNC | SYNC | SYNC | SYNC | SYNC | SYNC |
| <a id="matrix-ux08"></a> [UX08](#ux08) | MAN | MAN | MAN | MAN | MAN | MAN |
| <a id="matrix-ux09"></a> [UX09](#ux09) | — | — | M | M(branch) | — | — |
| <a id="matrix-ux10"></a> [UX10](#ux10) | — | — | — | — | — | — |
| <a id="matrix-ux11"></a> [UX11](#ux11) | — | HOP | HOP | HOP(branch) | HOP(chain) | HOP(chain) |
| <a id="matrix-ux12"></a> [UX12](#ux12) | — | MAINT | MAINT | MAINT(branch) | MAINT(chain) | MAINT(chain) |
| <a id="matrix-ux13"></a> [UX13](#ux13) | — | QUEUE | QUEUE | QUEUE(branch) | QUEUE(chain) | QUEUE(chain) |
| <a id="matrix-ux14"></a> [UX14](#ux14) | TIME | TIME | TIME | TIME | TIME | TIME |
| <a id="matrix-ux15"></a> [UX15](#ux15) | — | — | — | BRANCH | — | — |
| <a id="matrix-ux16"></a> [UX16](#ux16) | DSN | — | — | — | — | — |
| <a id="matrix-ux17"></a> [UX17](#ux17) | DIAG | DIAG | DIAG | DIAG | DIAG | DIAG |

### Patroni + etcd

| Problem | [E](patroni-etcd-direct/user-experience.md) | [F](patroni-etcd-odyssey/user-experience.md) | [G](patroni-etcd-pgbouncer/user-experience.md) | [I1](patroni-etcd-parallel/user-experience.md) | [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md) | [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [UX01](#ux01) | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC |
| [UX02](#ux02) | RESP | RESP | RESP | RESP | RESP | RESP |
| [UX03](#ux03) | CXL | CXL | CXL | CXL | CXL | CXL |
| [UX04](#ux04) | — | STATE | STATE | STATE(branch) | STATE(chain) | STATE(chain) |
| [UX05](#ux05) | RO | RO | RO | RO | RO | RO |
| [UX06](#ux06) | LOSS | LOSS | LOSS | LOSS | LOSS | LOSS |
| [UX07](#ux07) | SYNC | SYNC | SYNC | SYNC | SYNC | SYNC |
| [UX08](#ux08) | — | — | — | — | — | — |
| [UX09](#ux09) | — | — | M | M(branch) | — | — |
| [UX10](#ux10) | CTL | CTL | CTL | CTL | CTL | CTL |
| [UX11](#ux11) | — | HOP | HOP | HOP(branch) | HOP(chain) | HOP(chain) |
| [UX12](#ux12) | — | MAINT | MAINT | MAINT(branch) | MAINT(chain) | MAINT(chain) |
| [UX13](#ux13) | — | QUEUE | QUEUE | QUEUE(branch) | QUEUE(chain) | QUEUE(chain) |
| [UX14](#ux14) | TIME | TIME | TIME | TIME | TIME | TIME |
| [UX15](#ux15) | — | — | — | BRANCH | — | — |
| [UX16](#ux16) | DSN | — | — | — | — | — |
| [UX17](#ux17) | DIAG | DIAG | DIAG | DIAG | DIAG | DIAG |

### Patroni + Consul

| Problem | [H0](patroni-consul-direct/user-experience.md) | [H1](patroni-consul-odyssey/user-experience.md) | [H2](patroni-consul-pgbouncer/user-experience.md) | [H3](patroni-consul-parallel/user-experience.md) | [H4](patroni-consul-odyssey-pgbouncer/user-experience.md) | [H5](patroni-consul-pgbouncer-odyssey/user-experience.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [UX01](#ux01) | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC | ASYNC |
| [UX02](#ux02) | RESP | RESP | RESP | RESP | RESP | RESP |
| [UX03](#ux03) | CXL | CXL | CXL | CXL | CXL | CXL |
| [UX04](#ux04) | — | STATE | STATE | STATE(branch) | STATE(chain) | STATE(chain) |
| [UX05](#ux05) | RO | RO | RO | RO | RO | RO |
| [UX06](#ux06) | LOSS | LOSS | LOSS | LOSS | LOSS | LOSS |
| [UX07](#ux07) | SYNC | SYNC | SYNC | SYNC | SYNC | SYNC |
| [UX08](#ux08) | — | — | — | — | — | — |
| [UX09](#ux09) | — | — | M | M(branch) | — | — |
| [UX10](#ux10) | CTL | CTL | CTL | CTL | CTL | CTL |
| [UX11](#ux11) | — | HOP | HOP | HOP(branch) | HOP(chain) | HOP(chain) |
| [UX12](#ux12) | — | MAINT | MAINT | MAINT(branch) | MAINT(chain) | MAINT(chain) |
| [UX13](#ux13) | — | QUEUE | QUEUE | QUEUE(branch) | QUEUE(chain) | QUEUE(chain) |
| [UX14](#ux14) | TIME | TIME | TIME | TIME | TIME | TIME |
| [UX15](#ux15) | — | — | — | BRANCH | — | — |
| [UX16](#ux16) | DSN | — | — | — | — | — |
| [UX17](#ux17) | DIAG | DIAG | DIAG | DIAG | DIAG | DIAG |

### Scenario review without manufacturing problems

This traces all 36 classes rather than labeling every normal scenario defective. Supported S handles U04/U05 normally; links show where an extra restriction arises. Original coverage-matrix nonapplicability remains in force. X01 stays O4; established X02 structural consequences are separated from O1.

| Scenario | Related problems / boundary |
| --- | --- |
| [U01](scenario-catalog.md#u01) | [UX14](#ux14), [UX16](#ux16), [UX17](#ux17) |
| [U02](scenario-catalog.md#u02) | [UX08](#ux08), [UX09](#ux09), [UX15](#ux15), [UX16](#ux16) |
| [U03](scenario-catalog.md#u03) | [UX13](#ux13), [UX14](#ux14), [UX17](#ux17) |
| [U04](scenario-catalog.md#u04) | [UX04](#ux04) |
| [U05](scenario-catalog.md#u05) | [UX04](#ux04), [UX06](#ux06) |
| [U06](scenario-catalog.md#u06) | [UX17](#ux17) |
| [U07](scenario-catalog.md#u07) | [UX03](#ux03), [UX14](#ux14), [UX17](#ux17) |
| [U08](scenario-catalog.md#u08) | [UX06](#ux06), [UX13](#ux13) |
| [U09](scenario-catalog.md#u09) | [UX13](#ux13), [UX17](#ux17) |
| [U10](scenario-catalog.md#u10) | [UX04](#ux04), [UX06](#ux06) |
| [U11](scenario-catalog.md#u11) | [UX04](#ux04), [UX06](#ux06) |
| [U12](scenario-catalog.md#u12) | [UX04](#ux04), [UX06](#ux06) |
| [U13](scenario-catalog.md#u13) | [UX04](#ux04), [UX06](#ux06) |
| [U14](scenario-catalog.md#u14) | [UX05](#ux05) |
| [F01](scenario-catalog.md#f01) | [UX01](#ux01), [UX02](#ux02), [UX06](#ux06), [UX08](#ux08), [UX09](#ux09), [UX14](#ux14), [UX16](#ux16) |
| [F02](scenario-catalog.md#f02) | [UX06](#ux06), [UX08](#ux08), [UX09](#ux09) |
| [F03](scenario-catalog.md#f03) | [UX05](#ux05), [UX07](#ux07) |
| [F04](scenario-catalog.md#f04) | [UX11](#ux11), [UX15](#ux15) |
| [F05](scenario-catalog.md#f05) | [UX12](#ux12) |
| [F06](scenario-catalog.md#f06) | [UX10](#ux10) |
| [F07](scenario-catalog.md#f07) | [UX10](#ux10) |
| [F08](scenario-catalog.md#f08) | [UX02](#ux02), [UX03](#ux03), [UX06](#ux06), [UX11](#ux11), [UX17](#ux17) |
| [F09](scenario-catalog.md#f09) | [UX02](#ux02), [UX06](#ux06), [UX11](#ux11), [UX17](#ux17) |
| [F10](scenario-catalog.md#f10) | [UX01](#ux01), [UX05](#ux05), [UX07](#ux07) |
| [F11](scenario-catalog.md#f11) | [UX10](#ux10) |
| [F12](scenario-catalog.md#f12) | [UX10](#ux10) |
| [F13](scenario-catalog.md#f13) | [UX09](#ux09), [UX14](#ux14), [UX15](#ux15), [UX16](#ux16) |
| [F14](scenario-catalog.md#f14) | [UX01](#ux01), [UX06](#ux06), [UX08](#ux08) |
| [F15](scenario-catalog.md#f15) | [UX13](#ux13), [UX14](#ux14), [UX17](#ux17) |
| [C01](scenario-catalog.md#c01) | [UX02](#ux02) |
| [C02](scenario-catalog.md#c02) | [UX02](#ux02), [UX03](#ux03), [UX07](#ux07) |
| [C03](scenario-catalog.md#c03) | [UX01](#ux01), [UX02](#ux02) |
| [C04](scenario-catalog.md#c04) | [UX03](#ux03), [UX07](#ux07) |
| [C05](scenario-catalog.md#c05) | [UX02](#ux02), [UX06](#ux06), [UX12](#ux12), [UX14](#ux14), [UX16](#ux16) |
| [X01](scenario-catalog.md#x01) | [O4](#open-questions) |
| [X02](scenario-catalog.md#x02) | [UX04](#ux04), [UX11](#ux11), [UX13](#ux13), [UX15](#ux15); [O1](#open-questions) |

<a id="open-questions"></a>

## 5. What is not yet an established problem

Retain [O1–O6 from original coverage](coverage-matrix.md#open-questions-and-closure-evidence). These receive no established-defect priority: absent compatibility evidence does not establish incompatibility.

| O | Established part | Missing evidence |
| --- | --- | --- |
| O1 | Two hops/queues exist; S/S affinity follows from two bindings. | Full exact auth/TLS, Cancel, startup/GUC, prepared and COPY compatibility across both binary products is unestablished. They are not claimed necessarily broken. |
| O2 | Tracked GUCs/protocol caches and known backend-local resources exist. | No full proof covers all GUC/SET ROLE/savepoint/extension combinations; arbitrary SET is not declared to cause established context mixing. |
| O3 | Individual timers/message origins are known. | No measured RTO/latency, issue frequencies, every driver transport error or speed ranking. C libpq is not replaced by an imagined ORM. |
| O4 | Authority, WAL ACK and routing were studied separately. | No global proof covers all partial connectivity/combined failures; watchdog=off is not declared proven split-brain. One health check proves neither linearizability nor its violation. |
| O5 | The alternative DCS here is Consul. | Other DCS, deprecated Raft DCS, managed services and additional HAProxy/VIP compositions need their own conditions; M routing is not generalized to them. |
| O6 | Odyssey parser accepts P; PgBouncer documents rejection of transaction blocks in P. | Complete Odyssey/P versus PgBouncer/P equivalence and the entire pipeline/error-recovery cross-product are unproved. |

Separate recurring symptoms: UX01 is selected-history durability; UX02 outcome knowledge; UX03 cancellation semantics; UX06 backend lifetime; UX08 creating a primary; UX09 routing to it; UX11 client-layer availability; UX13 queueing; UX14 overall budget; UX17 cause identification. One incident can involve multiple items without being counted as multiple independent data-loss events.

Requirements describe behavior/guarantees for subsequent design. This document selects neither a separate WAL, two logs, proxy type nor a particular Raft implementation. Addressing one problem does not establish that the others are solved.
