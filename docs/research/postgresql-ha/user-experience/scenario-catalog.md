# User-scenario catalogue

[Русский](scenario-catalog.ru.md) · [Registry](README.md)

**Reading contract:** each scenario supplies nine required fields. Each dossier substitutes its controller, route, endpoints and settings mode, then provides a row for every ID; local overrides take precedence. States/events below are analytical, not executed experiments. K/D qualify individual mechanisms; composed user behavior is A, and identified gaps are O.

<a id="u01"></a>

## U01: First connection and authentication

**1. Initial state:** A new client selects an RW endpoint; no PG session exists yet.

**2. Interactions:** libpq performs TCP/TLS and Startup; a pooler separately performs frontend auth, backend acquisition and PG auth. Chains have multiple independent hops.

**3. Client observation:** Success yields a usable PGconn; credentials, certificates, db/user routing, admission limits or deadlines can fail before SQL.

**4. Session, Tx and data:** A failed login implies no established transaction. Frontend identity and backend role can differ with forced-user configuration.

**5. Automatic recovery:** Components perform handshakes; they do not automatically repair incorrect routes or credentials.

**6. Application action:** Check PQstatus/PQerrorMessage; distinguish pooler admission from pooler-to-PG connection failure.

**7. Difference from single PG:** Single PG has one server boundary; a pooler adds admission/auth states.

**8. Benefit/cost and cause:** Benefit: a stable entry point and backend reuse. Cost: more login failure causes and two/three TLS boundaries.

**9. Evidence and status:** K → A; [PG-CONNECT](sources.md#pg-connect) [OD-ATTACH](sources.md#od-attach) [PB-RETRY](sources.md#pb-retry)

<a id="u02"></a>

## U02: Primary selection and a new connection

**1. Initial state:** Several PG nodes are reachable; roles can change between attempts.

**2. Interactions:** Direct libpq checks read-write; Odyssey checks cached recovery role; PgBouncer selects its configured destination. The dossier controller appoints the role.

**3. Client observation:** Possible outcomes are connection to the primary, no suitable host, or a reachable standby under unsuitable policy.

**4. Session, Tx and data:** Successful TCP/login does not prove a writable role or fresh route; an existing socket does not move.

**5. Automatic recovery:** The driver/router selects according to its contract; DCS does not rewrite the client DSN.

**6. Application action:** Use the correct selector; reconnect through admission again, then restore session state.

**7. Difference from single PG:** Single PG needs no role selection but likewise cannot connect while its sole server is unavailable.

**8. Benefit/cost and cause:** Automatic discovery is useful; an incorrect configuration offers one address without correct semantics.

**9. Evidence and status:** K → A; [PG-CONNECT](sources.md#pg-connect) [OD-TSA](sources.md#od-tsa) [PB-HOST](sources.md#pb-host) [PAT-ROLE](sources.md#pat-role)

<a id="u03"></a>

## U03: Waiting for a backend

**1. Initial state:** A db/user/endpoint limit is exhausted; the client is not yet executing SQL on PG.

**2. Interactions:** The pooler queues work; pooling mode governs backend release, followed by attach/deploy. Chain queues are nested.

**3. Client observation:** The client waits, is admitted or times out. PgBouncer query_wait_timeout disconnects the waiting client.

**4. Session, Tx and data:** Before PG receives SQL the new operation has not run; an outer backend may be occupied waiting for the inner pool.

**5. Automatic recovery:** A released backend is reused automatically; timeout does not add capacity.

**6. Application action:** Keep an acquisition deadline and bounded retry/backoff; do not treat queue time as SQL execution time.

**7. Difference from single PG:** Direct PG lacks this external queue but can reject at max_connections.

**8. Benefit/cost and cause:** Benefit: a PG-backend cap. Cost: hidden waiting and head-of-line blocking.

**9. Evidence and status:** K → A; [OD-ATTACH](sources.md#od-attach) [PB-TIMEOUT](sources.md#pb-timeout) [PB-POOL](sources.md#pb-pool)

<a id="u04"></a>

## U04: SQL, autocommit and extended protocol

**1. Initial state:** A backend is admitted; the query targets the primary; baseline mode is S.

**2. Interactions:** Proxies forward protocol packets; PG executes SQL and returns ErrorResponse/CommandComplete/ReadyForQuery.

**3. Client observation:** Normal PG results; T can change backend after autocommit. Partial rows do not establish successful completion.

**4. Session, Tx and data:** Autocommit defines PG transaction boundaries, not pooler commitment. Backend identity/local values may change under T.

**5. Automatic recovery:** Forwarding/T release are automatic; no universal SQL retry is implied.

**6. Application action:** Read the final PGresult; do not replay writes merely because a response is incomplete.

**7. Difference from single PG:** S is closer to native PG; T changes client/backend binding across Tx.

**8. Benefit/cost and cause:** The PG SQL engine remains; added protocol state machines require version/mode qualification.

**9. Evidence and status:** K → A; [PG-RESULT](sources.md#pg-result) [PB-POOL](sources.md#pb-pool) [OD-DETACH](sources.md#od-detach)

<a id="u05"></a>

## U05: Explicit transaction, COMMIT and ROLLBACK

**1. Initial state:** The client issues BEGIN, multiple statements and Tx completion.

**2. Interactions:** S/T retains one final backend until transaction idle; PG decides COMMIT/ROLLBACK, then a pooler may release.

**3. Client observation:** Normal PG transaction responses; COMMIT success is not an etcd acknowledgement.

**4. Session, Tx and data:** Locks and the transaction snapshot belong to one backend. An in-flight S/S or T/T chain transaction does not migrate across PG nodes.

**5. Automatic recovery:** The pooler tracks ReadyForQuery; PG decides data changes.

**6. Application action:** Finish Tx explicitly; do not resume halfway on a new connection after disconnection.

**7. Difference from single PG:** T primarily releases backends between transactions, not inside an open Tx.

**8. Benefit/cost and cause:** T retains basic transaction affinity, not the complete session contract.

**9. Evidence and status:** K → A; [PB-POOL](sources.md#pb-pool) [OD-DETACH](sources.md#od-detach) [PG-COMMIT](sources.md#pg-commit)

<a id="u06"></a>

## U06: SQL error and an aborted transaction

**1. Initial state:** PG returned ERROR inside an explicit Tx; the connection remains available.

**2. Interactions:** Proxies forward the error; PG keeps aborted state until ROLLBACK or a permitted rollback to savepoint.

**3. Client observation:** The original SQLSTATE (for example 40001 on serialization failure or 40P01 on deadlock), then possibly 25P02 for the next inappropriate statement.

**4. Session, Tx and data:** A pooler must not hand an aborted backend to another client as idle. SQL and transport failure have different outcomes.

**5. Automatic recovery:** Pool state follows ReadyForQuery; the application owns rollback.

**6. Application action:** Handle the original cause and clear Tx state. Serialization failures/deadlocks require whole-Tx retries under a bounded policy, not just replaying the last SQL.

**7. Difference from single PG:** This is native PG behavior; clustering does not turn every SQL error into failover.

**8. Benefit/cost and cause:** Benefit: familiar PG semantics. A cost arises if the application misclassifies errors as reconnectable.

**9. Evidence and status:** K → A; [PG-ERROR](sources.md#pg-error) [PG-CODES](sources.md#pg-codes) [PB-POOL](sources.md#pb-pool) [OD-DETACH](sources.md#od-detach)

<a id="u07"></a>

## U07: Query cancellation and statement timeout

**1. Initial state:** A query runs on an attached backend, excluding the COMMIT-sync window (C04).

**2. Interactions:** libpq sends Cancel separately; poolers map it to their backend. Alternatively PG statement_timeout fires.

**3. Client observation:** An effective SQL cancel returns PG 57014; Cancel delivery may occur after query completion.

**4. Session, Tx and data:** An explicit Tx generally requires rollback. Undelivered cancellation does not rule out continued query execution.

**5. Automatic recovery:** A proxy forwards cancel; it does not turn a client timeout into guaranteed PG cancellation.

**6. Application action:** Await the original result; do not use Cancel-send success as evidence that no write occurred.

**7. Difference from single PG:** Direct PG has one Cancel path; proxies/chains add mappings and network hops.

**8. Benefit/cost and cause:** Server timeout remains useful; the Cancel path is not a general transactional-outcome API.

**9. Evidence and status:** K → A; [PG-CANCEL](sources.md#pg-cancel) [PG-ERROR](sources.md#pg-error) [OD-CANCEL](sources.md#od-cancel) [PB-CANCEL](sources.md#pb-cancel)

<a id="u08"></a>

## U08: Long query, COPY and partial results

**1. Initial state:** Execution or COPY/result streaming is long-running.

**2. Interactions:** The backend remains occupied until protocol exchange ends; other clients may queue.

**3. Client observation:** Rows, backpressure, server timeout or transport error; the last chunk received does not prove COPY success.

**4. Session, Tx and data:** An unfinished stream does not migrate to the new primary. Outcome depends on PG Tx/commit and disconnect timing.

**5. Automatic recovery:** No universal automatic stream resume/replay.

**6. Application action:** Check completion and bound backend ownership; resumption needs application checkpoint/deduplication.

**7. Difference from single PG:** Stream loss also occurs with single PG; pooling adds effects on other clients.

**8. Benefit/cost and cause:** Backend reuse saves connections, but a long stream reduces available pool capacity.

**9. Evidence and status:** K → A; [PG-RESULT](sources.md#pg-result) [PB-POOL](sources.md#pb-pool) [OD-DETACH](sources.md#od-detach)

<a id="u09"></a>

## U09: Idle-in-transaction and lock waits

**1. Initial state:** An open Tx is unfinished: the client is idle or PG waits for a lock.

**2. Interactions:** S/T retains the backend; PG applies its timeouts. The pooler may have its own idle/login/wait timers.

**3. Client observation:** Waiting or error/closure; PG idle-in-transaction reports 25P03, not a generic pool timeout.

**4. Session, Tx and data:** Tx/locks end on actual PG events; frontend idleness does not mean no Tx exists.

**5. Automatic recovery:** Multiplexing does not release an open-Tx backend.

**6. Application action:** Shorten Tx, handle abort/disconnect correctly and distinguish lock waits from pool acquisition.

**7. Difference from single PG:** Single PG also retains locks; pooling amplifies one Tx effects within a bounded backend group.

**8. Benefit/cost and cause:** T does not automatically cure idle-in-transaction; retaining affinity is necessary for correctness.

**9. Evidence and status:** K → A; [PG-ERROR](sources.md#pg-error) [OD-DETACH](sources.md#od-detach) [PB-TIMEOUT](sources.md#pb-timeout)

<a id="u10"></a>

## U10: SET, search_path and SET ROLE

**1. Initial state:** A live session; S and T are compared with the same endpoints.

**2. Interactions:** The final PG backend creates the resource; a pooler can retain affinity or virtualize only a supported state class.

**3. Client observation:** S generally retains native behavior until backend loss; T requires checking the particular state kind.

**4. Session, Tx and data:** The full SET-LOCAL, GUC, ROLE contracts are in session-compatibility. A live frontend socket does not migrate PG resources.

**5. Automatic recovery:** Only explicitly tracked/virtualized state is automatically restored; arbitrary session replay is not implied.

**6. Application action:** Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context.

**7. Difference from single PG:** For single PG one client retains its backend until disconnect; T adds cross-Tx boundaries.

**8. Benefit/cost and cause:** Supported caches reduce application work; partial virtualization is not full session compatibility.

**9. Evidence and status:** K → A; [OD-GUC](sources.md#od-guc) [PB-GUC](sources.md#pb-guc) [OD-PREP](sources.md#od-prep) [PB-PREP](sources.md#pb-prep) [PG-LISTEN](sources.md#pg-listen) [PG-LOCK](sources.md#pg-lock) [PG-CURSOR](sources.md#pg-cursor)

<a id="u11"></a>

## U11: Prepared statements: protocol and SQL

**1. Initial state:** A live session; S and T are compared with the same endpoints.

**2. Interactions:** The final PG backend creates the resource; a pooler can retain affinity or virtualize only a supported state class.

**3. Client observation:** S generally retains native behavior until backend loss; T requires checking the particular state kind.

**4. Session, Tx and data:** The full PREP-PROTO, PREP-SQL contracts are in session-compatibility. A live frontend socket does not migrate PG resources.

**5. Automatic recovery:** Only explicitly tracked/virtualized state is automatically restored; arbitrary session replay is not implied.

**6. Application action:** Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context.

**7. Difference from single PG:** For single PG one client retains its backend until disconnect; T adds cross-Tx boundaries.

**8. Benefit/cost and cause:** Supported caches reduce application work; partial virtualization is not full session compatibility.

**9. Evidence and status:** K → A; [OD-GUC](sources.md#od-guc) [PB-GUC](sources.md#pb-guc) [OD-PREP](sources.md#od-prep) [PB-PREP](sources.md#pb-prep) [PG-LISTEN](sources.md#pg-listen) [PG-LOCK](sources.md#pg-lock) [PG-CURSOR](sources.md#pg-cursor)

<a id="u12"></a>

## U12: Temporary tables and cursors

**1. Initial state:** A live session; S and T are compared with the same endpoints.

**2. Interactions:** The final PG backend creates the resource; a pooler can retain affinity or virtualize only a supported state class.

**3. Client observation:** S generally retains native behavior until backend loss; T requires checking the particular state kind.

**4. Session, Tx and data:** The full TEMP-TX, TEMP-SESSION, CURSOR, CURSOR-HOLD contracts are in session-compatibility. A live frontend socket does not migrate PG resources.

**5. Automatic recovery:** Only explicitly tracked/virtualized state is automatically restored; arbitrary session replay is not implied.

**6. Application action:** Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context.

**7. Difference from single PG:** For single PG one client retains its backend until disconnect; T adds cross-Tx boundaries.

**8. Benefit/cost and cause:** Supported caches reduce application work; partial virtualization is not full session compatibility.

**9. Evidence and status:** K → A; [OD-GUC](sources.md#od-guc) [PB-GUC](sources.md#pb-guc) [OD-PREP](sources.md#od-prep) [PB-PREP](sources.md#pb-prep) [PG-LISTEN](sources.md#pg-listen) [PG-LOCK](sources.md#pg-lock) [PG-CURSOR](sources.md#pg-cursor)

<a id="u13"></a>

## U13: LISTEN/NOTIFY and advisory locks

**1. Initial state:** A live session; S and T are compared with the same endpoints.

**2. Interactions:** The final PG backend creates the resource; a pooler can retain affinity or virtualize only a supported state class.

**3. Client observation:** S generally retains native behavior until backend loss; T requires checking the particular state kind.

**4. Session, Tx and data:** The full LISTEN, NOTIFY, LOCK-TX, LOCK-SESSION contracts are in session-compatibility. A live frontend socket does not migrate PG resources.

**5. Automatic recovery:** Only explicitly tracked/virtualized state is automatically restored; arbitrary session replay is not implied.

**6. Application action:** Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context.

**7. Difference from single PG:** For single PG one client retains its backend until disconnect; T adds cross-Tx boundaries.

**8. Benefit/cost and cause:** Supported caches reduce application work; partial virtualization is not full session compatibility.

**9. Evidence and status:** K → A; [OD-GUC](sources.md#od-guc) [PB-GUC](sources.md#pb-guc) [OD-PREP](sources.md#od-prep) [PB-PREP](sources.md#pb-prep) [PG-LISTEN](sources.md#pg-listen) [PG-LOCK](sources.md#pg-lock) [PG-CURSOR](sources.md#pg-cursor)

<a id="u14"></a>

## U14: Replica reads and read-your-writes

**1. Initial state:** An explicit RO endpoint exists; primary commit may lead standby replay.

**2. Interactions:** RW/RO routes are selected separately. An async replica receives/replays WAL independently of a client read.

**3. Client observation:** A successful SELECT can return older state; standby does not execute ordinary writes.

**4. Session, Tx and data:** Freshness depends on the selected standby, replay and read snapshot; remote_apply concerns the selected sync replica, not every node. Further replay does not refresh the held query snapshot, or the Tx snapshot in REPEATABLE READ; READ COMMITTED can obtain a fresh snapshot for the next query.

**5. Automatic recovery:** Neither load balancing nor RO role alone provides a causal barrier.

**6. Application action:** Send critical post-write reads to the primary or use an explicit LSN/causal contract.

**7. Difference from single PG:** Single PG has no inter-node replication lag; isolation/snapshot rules still apply.

**8. Benefit/cost and cause:** Benefit: read offload. Cost: explicit freshness policy and RO-route recovery.

**9. Evidence and status:** K → A; [PG-WAL](sources.md#pg-wal) [PG-SYNC](sources.md#pg-sync) [PG-SNAPSHOT](sources.md#pg-snapshot) [OD-TSA](sources.md#od-tsa) [PB-HOST](sources.md#pb-host)

<a id="f01"></a>

## F01: Primary failure

**1. Initial state:** The primary is unavailable; standbys may have different progress.

**2. Interactions:** The controller identifies an eligible candidate and promotes it; routes then change and new sessions are created. Manual controller means an operator.

**3. Client observation:** Queries may wait until detection or receive EOF/ERROR; new connections wait for a suitable primary or fail.

**4. Session, Tx and data:** The old PG session/open Tx do not migrate. ASYNC permits loss of previously acknowledged writes on the new primary.

**5. Automatic recovery:** Controller and route automation are separate; poolers do not re-execute unfinished SQL.

**6. Application action:** Reconnect, restore session state, establish outcomes and retry whole operations according to contract.

**7. Difference from single PG:** Single PG recovers itself or remains unavailable; a cluster can continue on another copy.

**8. Benefit/cost and cause:** Benefit: potentially less downtime. Cost: routes, ACK policy and a new session.

**9. Evidence and status:** K → A; [PAT-ROLE](sources.md#pat-role) [PAT-DEMO](sources.md#pat-demo) [PG-RESET](sources.md#pg-reset) [PG-COMMIT](sources.md#pg-commit) [OD-FAIL](sources.md#od-fail) [PB-FAIL](sources.md#pb-fail)

<a id="f02"></a>

## F02: Planned switchover

**1. Initial state:** The system is healthy; a primary transition is planned.

**2. Interactions:** Patroni checks transition eligibility and invokes demote(graceful): fast stop with checkpoint, leader-key release and selection/promotion of the next PG. Pre-draining is a separate external procedure. The manual profile requires operator action.

**3. Client observation:** Planned switching disconnects PG sessions; unfinished Tx do not continue after fast stop. Only separately arranged draining can wait for long Tx.

**4. Session, Tx and data:** Backend memory/portals/temp state are not automatically serialized to the new primary.

**5. Automatic recovery:** Patroni automates coordination; manual PgBouncer host updates remain a separate M-profile step.

**6. Application action:** Prepare reconnect/session setup; do not assume long-running Tx preservation.

**7. Difference from single PG:** Single-PG restart also interrupts sessions; clustering adds destination changes and temporary old-socket coexistence.

**8. Benefit/cost and cause:** Planning reduces uncertainty but does not make switchover fully transparent.

**9. Evidence and status:** K → A; [PAT-DEMO](sources.md#pat-demo) [PAT-SWITCH](sources.md#pat-switch) [PAT-ROLE](sources.md#pat-role) [PG-PROMOTE](sources.md#pg-promote) [PG-RESET](sources.md#pg-reset) [PB-RELOAD](sources.md#pb-reload) [PB-FAST](sources.md#pb-fast)

<a id="f03"></a>

## F03: Standby failure

**1. Initial state:** The primary is available; a standby stops acknowledging or receiving WAL.

**2. Interactions:** ASYNC RW can continue; SYNC/strict waits for required ACKs or changes the eligible sync set under controller rules.

**3. Client observation:** Without an RW-role change COMMIT latency can rise/writes can block; clients on the failed RO standby lose sessions.

**4. Session, Tx and data:** An already locally committed transaction in sync wait does not become rolled back because a replica is unavailable.

**5. Automatic recovery:** Choosing another sync replica depends on readiness/policy; strict guarantees can mean write unavailability.

**6. Application action:** Distinguish primary loss from sync stalls; track deadlines and sent-COMMIT outcomes.

**7. Difference from single PG:** Single PG has no external ACK-replica wait.

**8. Benefit/cost and cause:** Durability adds conditions to write availability.

**9. Evidence and status:** K → A; [PG-SYNC](sources.md#pg-sync) [PAT-ROLE](sources.md#pat-role) [PG-WAL](sources.md#pg-wal)

<a id="f04"></a>

## F04: Client-pooler failure

**1. Initial state:** PG/controller are healthy; the selected pooler is unavailable.

**2. Interactions:** The client loses its first proxy hop. Another independent endpoint does not automatically move an existing socket.

**3. Client observation:** EOF/connect failure/timeout despite a healthy database.

**4. Session, Tx and data:** PG may already have accepted a write/COMMIT; pooler loss does not prove rejection.

**5. Automatic recovery:** Baseline has one endpoint; automatic frontend redundancy is not implied.

**6. Application action:** Reconnect after recovery or through a preconfigured alternate entry; establish outcomes separately.

**7. Difference from single PG:** Direct PG lacks this added failure domain.

**8. Benefit/cost and cause:** One entry point is convenient but itself requires availability.

**9. Evidence and status:** K → A; [PG-RESET](sources.md#pg-reset) [OD-FAIL](sources.md#od-fail) [PB-FAIL](sources.md#pb-fail)

<a id="f05"></a>

## F05: Pooler restart, reload and upgrade

**1. Initial state:** Configuration/binary changes while some clients are active.

**2. Interactions:** Reload can affect future bindings; draining waits for release; forced closure disconnects active clients.

**3. Client observation:** Not every reload disconnects and not every online restart preserves sessions under all conditions.

**4. Session, Tx and data:** Caches/backend affinity can reset. In-flight SQL does not migrate to another PG.

**5. Automatic recovery:** Supported mechanisms preserve only their explicitly stated connection/state set.

**6. Application action:** Handle possible reconnect, include drain in deadlines and do not promise zero interruption without a concrete procedure.

**7. Difference from single PG:** Direct PG has no independent pooler lifecycle.

**8. Benefit/cost and cause:** Benefit: configuration can change separately from PG. Cost: another lifecycle and route-transition state.

**9. Evidence and status:** K → A; [PB-RELOAD](sources.md#pb-reload) [PB-FAST](sources.md#pb-fast) [OD-FAIL](sources.md#od-fail)

<a id="f06"></a>

## F06: Patroni-agent unavailability

**1. Initial state:** PG may be alive while its management agent stops looping or becomes REST-unreachable.

**2. Interactions:** Graceful shutdown differs from a stalled/lost process. DCS authority expiry, watchdog and peer actions determine subsequent roles.

**3. Client observation:** Existing SQL sockets need not close immediately when REST is lost; later demotion/reconnect may occur.

**4. Session, Tx and data:** PG SQL reachability and authority to remain primary are distinct.

**5. Automatic recovery:** Response depends on HA-loop/watchdog and candidates, not pooling.

**6. Application action:** Do not write to arbitrary reachable PG just because a controller endpoint failed.

**7. Difference from single PG:** Single PG lacks this additional authority lifecycle.

**8. Benefit/cost and cause:** Benefit: automated management. Cost: client availability indirectly depends on agents.

**9. Evidence and status:** K → A; [PAT-ROLE](sources.md#pat-role) [PAT-DEMO](sources.md#pat-demo) [PAT-DCSError](sources.md#pat-dcserror) [PAT-PEER](sources.md#pat-peer)

<a id="f07"></a>

## F07: DCS unavailability or quorum loss

**1. Initial state:** Primary/replicas may be available while DCS cannot serve required requests.

**2. Interactions:** Patroni cannot renew authority; baseline failsafe=false demotes. failsafe=true separately checks all peers.

**3. Client observation:** Writes may become unavailable without a PG-host failure; stopping PG disconnects clients.

**4. Session, Tx and data:** DCS quorum does not acknowledge WAL. Updating the leader key does not commit every local PG record.

**5. Automatic recovery:** Only an existing primary can continue in an eligible failsafe branch; new leadership without DCS is not guaranteed.

**6. Application action:** Reconnect/retry within deadlines/outcome contracts; read-only degradation is not preservation of the old PG session.

**7. Difference from single PG:** Single PG has no DCS; unconsumed etcd adds no such dependency.

**8. Benefit/cost and cause:** Authority coordination protects role consistency but adds a write-availability condition.

**9. Evidence and status:** K → A; [PAT-DCSError](sources.md#pat-dcserror) [PAT-FAILSAFE](sources.md#pat-failsafe) [PAT-DEMO](sources.md#pat-demo) [ETCD-KV](sources.md#etcd-kv) [CONSUL-KV](sources.md#consul-kv)

<a id="f08"></a>

## F08: Client network-hop loss

**1. Initial state:** The client loses its first endpoint link; the server side may continue.

**2. Interactions:** TCP/driver may detect loss later than the application deadline.

**3. Client observation:** Waiting, EOF or local libpq error; server SQLSTATE may be absent.

**4. Session, Tx and data:** PG outcome depends on requests actually delivered; a local timeout does not prove server abort.

**5. Automatic recovery:** An open TCP socket does not move; reconnect creates a new session boundary.

**6. Application action:** Determine write/COMMIT outcomes, restore necessary session state and retry safely.

**7. Difference from single PG:** This fundamental uncertainty also exists with single PG.

**8. Benefit/cost and cause:** A general distributed-failure property is not a unique pooler defect.

**9. Evidence and status:** K → A; [PG-RESET](sources.md#pg-reset) [PG-RESULT](sources.md#pg-result) [PG-COMMIT](sources.md#pg-commit)

<a id="f09"></a>

## F09: Proxy/backend or inter-proxy link loss

**1. Initial state:** The client sees a live frontend while the proxy loses downstream connectivity.

**2. Interactions:** The proxy handles backend read/write errors; active attachments have client-disconnection paths. Chain errors propagate outward.

**3. Client observation:** The frontend may wait, then report connection failure and close despite initially live client TCP.

**4. Session, Tx and data:** A live frontend alone neither preserves Tx nor determines downstream COMMIT outcome.

**5. Automatic recovery:** A new attach may find an available backend; that does not resume the old Tx.

**6. Application action:** Handle the outer-hop error/outcome rather than treating a proxy connection as a preserved PG session.

**7. Difference from single PG:** Direct PG has one network hop instead of several.

**8. Benefit/cost and cause:** Additional connections add independent failure/diagnostic windows.

**9. Evidence and status:** K → A; [OD-FAIL](sources.md#od-fail) [PB-FAIL](sources.md#pb-fail) [PG-COMMIT](sources.md#pg-commit)

<a id="f10"></a>

## F10: PG replication network disruption

**1. Initial state:** The client path to primary is live while WAL/ACK traffic to standbys is delayed or unavailable.

**2. Interactions:** ASYNC primary continues local commits; SYNC waits for required ACKs; the controller separately evaluates candidates.

**3. Client observation:** COMMIT latency, durability and RO freshness can change without client disconnection.

**4. Session, Tx and data:** Three PG nodes do not mean every ACK is already stored by a majority.

**5. Automatic recovery:** Native streaming catches up after recovery if required WAL exists; a controller does not create missing data.

**6. Application action:** Choose the permitted consistency/availability trade-off and read-after-write routes explicitly.

**7. Difference from single PG:** Single PG has no inter-node delivery or ACK wait.

**8. Benefit/cost and cause:** Replication adds data redundancy and makes guarantees depend on delivery.

**9. Evidence and status:** K → A; [PG-WAL](sources.md#pg-wal) [PG-SYNC](sources.md#pg-sync) [PAT-ROLE](sources.md#pat-role)

<a id="f11"></a>

## F11: Patroni/DCS link disruption

**1. Initial state:** Agents may see different DCS reachability while PG SQL remains reachable.

**2. Interactions:** Each agent follows its HA state and DCS-operation results; primary/DCS loss can trigger demotion.

**3. Client observation:** A client cannot infer authority from one successful SELECT or health endpoint.

**4. Session, Tx and data:** Transactions on the old session depend on PG stop/commit timing, not the client waiting state.

**5. Automatic recovery:** Failsafe applies only under its conditions; there is no general rule that primary always continues without DCS.

**6. Application action:** Use the normal route/role contract; do not bypass the controller when finding a writable node.

**7. Difference from single PG:** This adds a control-plane network path compared with single PG.

**8. Benefit/cost and cause:** User availability depends on the control plane even outside SQL traffic.

**9. Evidence and status:** K → A; [PAT-ETCD](sources.md#pat-etcd) [PAT-CONSUL-LOCK](sources.md#pat-consul-lock) [PAT-DCSError](sources.md#pat-dcserror)

<a id="f12"></a>

## F12: Patroni peer-REST disruption

**1. Initial state:** DCS is available but some candidate/failsafe-peer status cannot be fetched.

**2. Interactions:** REST is used for candidate assessment and all-members failsafe; missing responses affect promotion eligibility.

**3. Client observation:** An existing primary with normal DCS can continue; a transition may lack a confirmed candidate.

**4. Session, Tx and data:** Not every REST event immediately disconnects SQL, but it changes recovery conditions.

**5. Automatic recovery:** DCS quorum does not guarantee completion of every failover stage.

**6. Application action:** Use an overall deadline and distinguish no-primary state from pooler-connect failure.

**7. Difference from single PG:** Single PG does not query HA-peer status.

**8. Benefit/cost and cause:** Benefit: candidate-health assessment. Cost: another recovery-path dependency.

**9. Evidence and status:** K → A; [PAT-PEER](sources.md#pat-peer) [PAT-FAILSAFE](sources.md#pat-failsafe) [PAT-ROLE](sources.md#pat-role)

<a id="f13"></a>

## F13: Stale DNS, host or role cache

**1. Initial state:** The primary has changed; some connections/metadata still reference the former endpoint.

**2. Interactions:** New DNS lookup, TSA-role cache and old-backend release update at different times.

**3. Client observation:** Successful new connections, old sockets, read-only errors and connect failures can coexist.

**4. Session, Tx and data:** Address changes do not migrate session state. A role cache does not prove current cluster authority.

**5. Automatic recovery:** TSA rechecks/reselects; PgBouncer reload marks connections but S may retain them until release.

**6. Application action:** Account for propagation budgets, bound connect retries and do not blindly repeat uncertain writes.

**7. Difference from single PG:** A direct single address can also have DNS caching, but no multiple PG roles.

**8. Benefit/cost and cause:** One endpoint hides topology without eliminating transition states.

**9. Evidence and status:** K → A; [OD-TSA](sources.md#od-tsa) [PB-HOST](sources.md#pb-host) [PB-RELOAD](sources.md#pb-reload) [PB-FAST](sources.md#pb-fast) [PAT-API](sources.md#pat-api)

<a id="f14"></a>

## F14: Former-primary return

**1. Initial state:** A new primary serves the cluster; old PG returns with its local history.

**2. Interactions:** The controller must prevent old writable authority and reconcile through rewind/reinitialize/follow.

**3. Client observation:** An old client connection is not restored as its former PG session; an endpoint can remain unavailable until recovery finishes.

**4. Session, Tx and data:** Discarded unacknowledged or ASYNC-lost writes do not appear on the new primary merely through rejoin.

**5. Automatic recovery:** Patroni can arrange an eligible recovery path subject to prerequisites; manual configurations require an operator procedure.

**6. Application action:** Do not reconnect to old PG merely because TCP responds; establish outcomes in the selected history.

**7. Difference from single PG:** Single PG recovery continues its own history; a cluster must reconcile the changed upstream.

**8. Benefit/cost and cause:** Benefit: restored redundancy. Cost: recovery time and divergent-history management.

**9. Evidence and status:** K → A; [PAT-REJOIN](sources.md#pat-rejoin) [PAT-DEMO](sources.md#pat-demo) [PG-WAL](sources.md#pg-wal)

<a id="f15"></a>

## F15: Resource exhaustion and slow backends

**1. Initial state:** PG, a pool or the network slows; queries compete for finite resources.

**2. Interactions:** Pools apply db/user/endpoint limits; missing backends queue work while PG can reject at max_connections.

**3. Client observation:** Waiting, pool timeout, PG resource error or client deadline; two poolers add two waiting locations.

**4. Session, Tx and data:** A timed-out write is not proven unexecuted once sent downstream.

**5. Automatic recovery:** The pool reuses released capacity; it does not automatically increase PG throughput.

**6. Application action:** Bound requests/retries, identify wait cause/stage and avoid unbounded retry storms.

**7. Difference from single PG:** Single PG has its limits; pooling adds admission control/queueing rather than immediate backend creation.

**8. Benefit/cost and cause:** Benefit: controlled consumption. Cost: latency and new failure causes. Performance was not measured.

**9. Evidence and status:** K → A; [OD-ATTACH](sources.md#od-attach) [PB-TIMEOUT](sources.md#pb-timeout) [PB-RETRY](sources.md#pb-retry) [PG-CODES](sources.md#pg-codes)

<a id="c01"></a>

## C01: Connection loss before a COMMIT decision

**1. Initial state:** An analytical pre-decision window is specified; the client usually cannot prove that timing.

**2. Interactions:** Disconnection can prevent COMMIT delivery or be detected after processing.

**3. Client observation:** No final response; a client trace alone cannot establish rejection.

**4. Session, Tx and data:** If nonarrival at decision is proven, cleanup rolls back; otherwise C02/C03 apply.

**5. Automatic recovery:** Components do not return universal request-ID outcomes after reconnect.

**6. Application action:** Use outcome checks/idempotency; do not move unfinished Tx to a new socket.

**7. Difference from single PG:** The same uncertainty exists with direct single PG.

**8. Benefit/cost and cause:** Proxies add disconnect locations but do not create the fundamental uncertainty.

**9. Evidence and status:** K → A; [PG-COMMIT](sources.md#pg-commit) [PG-RESET](sources.md#pg-reset) [PG-RESULT](sources.md#pg-result)

<a id="c02"></a>

## C02: COMMIT waits for synchronous ACKs

**1. Initial state:** SYNC variant; PG has committed locally and is in SyncRepWaitForLSN.

**2. Interactions:** Primary waits for selected standbys; client/proxy timeout can end the outer path independently of PG waiting.

**3. Client observation:** No final successful ACK yet, although local commit already exists.

**4. Session, Tx and data:** This is not unfinished SQL execution or an ordinary rollbackable tail; data is locally committed while cross-node durability still awaits acknowledgements.

**5. Automatic recovery:** Normally continues after required ACKs; connection loss needs separate outcome handling.

**6. Application action:** Do not replay as certainly rejected; distinguish local status, cluster policy and client ACK.

**7. Difference from single PG:** Baseline single PG lacks remote ACK waiting; local commit/reply loss remain.

**8. Benefit/cost and cause:** Synchrony strengthens conditional durability but adds a waiting window.

**9. Evidence and status:** K → A; [PG-COMMIT](sources.md#pg-commit) [PG-SYNC](sources.md#pg-sync)

<a id="c03"></a>

## C03: COMMIT executed, response lost

**1. Initial state:** PG decided commit; the application did not receive the response.

**2. Interactions:** The response can be lost on PG/proxy, inter-proxy or client links.

**3. Client observation:** The client sees timeout/EOF, not proven rollback.

**4. Session, Tx and data:** After ASYNC failover the selected history may also lack local commit; SYNC depends on its conditions/candidate policy.

**5. Automatic recovery:** Retry is not automatically deduplicated by client command ID.

**6. Application action:** Check the business key/result on the current primary; use an idempotent application contract for retry.

**7. Difference from single PG:** Single PG also has lost-response ambiguity; ASYNC history selection is a separate cluster addition.

**8. Benefit/cost and cause:** Distinguish history-durability limitations from client-notification uncertainty.

**9. Evidence and status:** K → A; [PG-COMMIT](sources.md#pg-commit) [PG-RESULT](sources.md#pg-result) [PAT-ROLE](sources.md#pat-role)

<a id="c04"></a>

## C04: Cancel during synchronous wait

**1. Initial state:** PG has committed locally; its backend awaits remote ACKs.

**2. Interactions:** QueryCancelPending in SyncRepWaitForLSN cancels waiting and emits WARNING; local commit is not rolled back.

**3. Client observation:** This is not the ordinary 57014/rollback contract of executing SQL; read the final result and warning.

**4. Session, Tx and data:** Local commit remains; required replication may still be pending. Administrative termination can suppress further output and disconnect.

**5. Automatic recovery:** There is no automatic undo of the committed transaction.

**6. Application action:** Do not classify every cancel as no write; account for warnings and actual ACK policy.

**7. Difference from single PG:** This is native PG sync-rep behavior, not an Odyssey/PgBouncer peculiarity.

**8. Benefit/cost and cause:** The user model must distinguish cancelling execution from cancelling durability waiting.

**9. Evidence and status:** K → A; [PG-SYNC](sources.md#pg-sync) [PG-CANCEL](sources.md#pg-cancel)

<a id="c05"></a>

## C05: Reconnect, retry and session setup

**1. Initial state:** The old PGconn is unusable; the current primary is reachable again.

**2. Interactions:** The application calls PQreset/opens a connection, repeats route/auth and restores required session setup.

**3. Client observation:** A new session; the same address or PGconn pointer does not mean the same backend state.

**4. Session, Tx and data:** Open Tx, portals, temp resources and locks do not migrate; write outcomes need separate checks.

**5. Automatic recovery:** The system may find the primary; that does not imply a general application retry contract.

**6. Application action:** Separately perform reconnect, session restoration, outcome lookup and bounded whole-operation retry.

**7. Difference from single PG:** Even direct PG restart needs a new session; a cluster additionally selects a new server.

**8. Benefit/cost and cause:** Separating stages prevents duplicates and hidden loss of session assumptions.

**9. Evidence and status:** K → A; [PG-RESET](sources.md#pg-reset) [PG-CONNECT](sources.md#pg-connect) [OD-GUC](sources.md#od-guc) [PB-GUC](sources.md#pb-guc)

<a id="x01"></a>

## X01: Combined control-plane and replication failure

**1. Initial state:** DCS/REST and WAL/ACK delivery are disrupted together; some nodes have unknown state.

**2. Interactions:** Controller authority, eligible history and a reachable client route are all needed; one live layer does not replace the others.

**3. Client observation:** Connect failure, COMMIT waiting, disconnection or no eligible primary are possible.

**4. Session, Tx and data:** One successful health check does not establish history durability or coordinated writes.

**5. Automatic recovery:** No universal recovery sequence for every combination is established.

**6. Application action:** Follow each independent contract; avoid blind replay with unknown outcomes.

**7. Difference from single PG:** These are added composed dependencies; some properties need analysis of a particular trace.

**8. Benefit/cost and cause:** O for the full failure cross-product; A for the listed unavailability causes. No global proven-safe/unsafe verdict is made.

**9. Evidence and status:** K → O; [PAT-DCSError](sources.md#pat-dcserror) [PAT-FAILSAFE](sources.md#pat-failsafe) [PG-SYNC](sources.md#pg-sync) [PAT-API](sources.md#pat-api)

<a id="x02"></a>

## X02: Two poolers: asymmetry and protocol metadata

**1. Initial state:** Parallel or serial Odyssey/PgBouncer exists; baseline is S/S.

**2. Interactions:** Parallel routes update independently. Serial adds attach/reset/Cancel/startup transitions through two products.

**3. Client observation:** Applications can observe different recovery moments; a chain exposes inner-hop errors through the outer proxy.

**4. Session, Tx and data:** Two frontend sockets do not create shared session identity. Any T hop can remove cross-Tx affinity.

**5. Automatic recovery:** Automatic migration between independent pools is not implied.

**6. Application action:** Do not change endpoint mid-Tx; check outcomes, parameter compatibility and separate Cancel paths.

**7. Difference from single PG:** Direct PG and single poolers lack this protocol cross-product.

**8. Benefit/cost and cause:** Composition adds queues, credential domains and recovery states; benefit depends on the actual function of the second layer.

**9. Evidence and status:** K → A/O; [OD-ATTACH](sources.md#od-attach) [OD-CANCEL](sources.md#od-cancel) [PB-CANCEL](sources.md#pb-cancel) [OD-GUC](sources.md#od-guc) [PB-GUC](sources.md#pb-guc) [PB-RELOAD](sources.md#pb-reload)
