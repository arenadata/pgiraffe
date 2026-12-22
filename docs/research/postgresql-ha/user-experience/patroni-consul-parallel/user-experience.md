# H3: PG + Patroni + Consul — Odyssey and PgBouncer in parallel

[Русский](user-experience.ru.md) · [Registry](../README.md)

**Brief conclusion.** Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. The system can change primary automatically, while route recovery depends on the client layer. S preserves familiar SQL/session context until final-backend loss; failover does not migrate open Tx. The application owns reconnect, session setup and uncertain-COMMIT checks.

**Status:** static architectural study. Code/docs establish mechanisms; compositions and client-visible outcomes are conditional A-level deductions, not a deployed system. ASYNC is not assigned a preserve-all-ACK guarantee.

## 1. Fixed configuration

| Parameter | Value |
| --- | --- |
| PG / driver | PostgreSQL + libpq 18.7 (`f5c41f6681c910b3f69951bf6fb97c6d74605d25`); PG x3: primary + standby x2 |
| Controller | Three Patroni 5.0.0 agents + three Consul 1.22.0 servers and local client agents; Patroni uses Consul session/KV acquire, consistency=consistent. |
| Client path | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. |
| Pool mode | S baseline; T and P restrictions are separate in the compatibility matrix. |
| Durability | ASYNC baseline; SYNC/strict/remote_apply variants separately |
| Versions | Odyssey `1c1188e082ec0683ad5c1e78a136371f911df046` (RC) PgBouncer 1.26.2 `b346c7d623d50fd0e681ef4b9fded0da249a2d78`; all SHAs are in sources |
| Budgets / auth / isolation | [Shared settings](../settings.md) |
| Endpoint HA | One entry per used type in baseline; separate frontend failover is not implied. |

Three DCS instances are not three WAL-acknowledging nodes. The diagram shows pre-failure roles and data direction, not a permanently fixed primary.

```mermaid
flowchart LR
    A["Application / libpq"]
    A --> O["Odyssey RW / TSA"]
    A --> B["PgBouncer RW / M-route"]
    O --> P["PG primary"]
    B --> P
    P -->|"WAL"| R["PG standby x2"]
    C["Patroni agents x3"] -.-> P
    C -.-> R
    C <-.-> CA["Consul client agents x3"]
    CA <-.-> D["Consul servers x3"]
```

## 2. Normal user journey

1. The application selects an endpoint and opens libpq along the path above; each used hop has TCP/TLS/auth checks.

2. After primary admission, perform session setup. S pins the final backend until release/error; T needs each state-specific contract.

3. PG executes queries and BEGIN/COMMIT. Responses traverse the same hops back. DCS neither executes SQL nor acknowledges WAL.

4. The application reads final PGresult; after SQL ERROR it clears aborted Tx. Backend loss enters a separate reconnect/outcome contract.

[PG-CONNECT](../sources.md#pg-connect) [PG-COMMIT](../sources.md#pg-commit) [OD-ATTACH](../sources.md#od-attach) [OD-AUTH](../sources.md#od-auth) [PB-POOL](../sources.md#pb-pool) [PB-AUTH](../sources.md#pb-auth)

## 3. Complete scenario applicability

Each row instantiates the [nine-field catalogue](../scenario-catalog.md) locally. Initial parameters are in §1, session state in the [compatibility matrix](../session-compatibility.md), SQLSTATE/deadlines in [shared contracts](../settings.md). A means deduction from K/D mechanisms; V a separately selected mode/route; N reasoned nonapplicability; O an incomplete evidence boundary. No status means runtime validation.

| ID / status | Local mechanism and client-visible outcome | Application action / single-PG difference | Evidence |
| --- | --- | --- | --- |
| [U01](../scenario-catalog.md#u01) **A** | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. The same app user is used on PG; forced-user mapping is disabled. Frontend login and PG-backend creation/reuse are distinct stages: the first SQL may discover downstream auth/connect failure after successful pooler login. | Check PQstatus/PQerrorMessage; distinguish pooler admission from pooler-to-PG connection failure. | [PG-CONNECT](../sources.md#pg-connect) [OD-ATTACH](../sources.md#od-attach) [PB-RETRY](../sources.md#pb-retry) |
| [U02](../scenario-catalog.md#u02) **A** | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. | Use the correct selector; reconnect through admission again, then restore session state. | [PG-CONNECT](../sources.md#pg-connect) [OD-TSA](../sources.md#od-tsa) [PB-HOST](../sources.md#pb-host) [PAT-ROLE](../sources.md#pat-role) |
| [U03](../scenario-catalog.md#u03) **A** | O and B have independent limits/queues; one endpoint does not reveal total PG occupancy. | Keep an acquisition deadline and bounded retry/backoff; do not treat queue time as SQL execution time. | [OD-ATTACH](../sources.md#od-attach) [PB-TIMEOUT](../sources.md#pb-timeout) [PB-POOL](../sources.md#pb-pool) |
| [U04](../scenario-catalog.md#u04) **A** | In baseline S final PG executes SQL. Under T the next autocommit operation can obtain another backend; routing is not SQL replay. | Read the final PGresult; do not replay writes merely because a response is incomplete. | [PG-RESULT](../sources.md#pg-result) [PB-POOL](../sources.md#pb-pool) [OD-DETACH](../sources.md#od-detach) |
| [U05](../scenario-catalog.md#u05) **A** | For selected S BEGIN→statements→COMMIT/ROLLBACK remain on one final backend. T preserves transaction affinity, not cross-Tx session identity. | Finish Tx explicitly; do not resume halfway on a new connection after disconnection. | [PB-POOL](../sources.md#pb-pool) [OD-DETACH](../sources.md#od-detach) [PG-COMMIT](../sources.md#pg-commit) |
| [U06](../scenario-catalog.md#u06) **A** | A final-PG SQL ERROR leaves explicit Tx aborted; 25P02 does not automatically call for changing primary. Distinguish pooler-generated errors. | Handle the original cause and clear Tx state. Serialization failures/deadlocks require whole-Tx retries under a bounded policy, not just replaying the last SQL. | [PG-ERROR](../sources.md#pg-error) [PG-CODES](../sources.md#pg-codes) [PB-POOL](../sources.md#pb-pool) [OD-DETACH](../sources.md#od-detach) |
| [U07](../scenario-catalog.md#u07) **A** | Cancel traverses the selected pooler mapping. PG statement_timeout remains on final backend; send success does not prove write cancellation. | Await the original result; do not use Cancel-send success as evidence that no write occurred. | [PG-CANCEL](../sources.md#pg-cancel) [PG-ERROR](../sources.md#pg-error) [OD-CANCEL](../sources.md#od-cancel) [PB-CANCEL](../sources.md#pb-cancel) |
| [U08](../scenario-catalog.md#u08) **A** | The stream stays with its original backend; losing it does not resume the client stream on standby. A long stream holds a selected-pool slot. | Check completion and bound backend ownership; resumption needs application checkpoint/deduplication. | [PG-RESULT](../sources.md#pg-result) [PB-POOL](../sources.md#pb-pool) [OD-DETACH](../sources.md#od-detach) |
| [U09](../scenario-catalog.md#u09) **A** | An open Tx retains its final backend; the PG 60s timeout concerns idle-in-transaction. T does not release a backend merely because the client is idle. | Shorten Tx, handle abort/disconnect correctly and distinguish lock waits from pool acquisition. | [PG-ERROR](../sources.md#pg-error) [OD-DETACH](../sources.md#od-detach) [PB-TIMEOUT](../sources.md#pb-timeout) |
| [U10](../scenario-catalog.md#u10) **V/A** | Tracked GUCs are distinct from arbitrary SET ROLE. In S affinity lasts while final backend lives. In T the detailed compatibility matrix applies; a supported cache does not virtualize the whole PG session. | Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context. | [OD-GUC](../sources.md#od-guc) [PB-GUC](../sources.md#pb-guc) [OD-PREP](../sources.md#od-prep) [PB-PREP](../sources.md#pb-prep) [PG-LISTEN](../sources.md#pg-listen) [PG-LOCK](../sources.md#pg-lock) [PG-CURSOR](../sources.md#pg-cursor) |
| [U11](../scenario-catalog.md#u11) **V/A** | Protocol Parse/Bind are distinct from SQL PREPARE. In S affinity lasts while final backend lives. In T the detailed compatibility matrix applies; a supported cache does not virtualize the whole PG session. | Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context. | [OD-GUC](../sources.md#od-guc) [PB-GUC](../sources.md#pb-guc) [OD-PREP](../sources.md#od-prep) [PB-PREP](../sources.md#pb-prep) [PG-LISTEN](../sources.md#pg-listen) [PG-LOCK](../sources.md#pg-lock) [PG-CURSOR](../sources.md#pg-cursor) |
| [U12](../scenario-catalog.md#u12) **V/A** | Tx-local temp/cursors are distinct from post-commit state. In S affinity lasts while final backend lives. In T the detailed compatibility matrix applies; a supported cache does not virtualize the whole PG session. | Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context. | [OD-GUC](../sources.md#od-guc) [PB-GUC](../sources.md#pb-guc) [OD-PREP](../sources.md#od-prep) [PB-PREP](../sources.md#pb-prep) [PG-LISTEN](../sources.md#pg-listen) [PG-LOCK](../sources.md#pg-lock) [PG-CURSOR](../sources.md#pg-cursor) |
| [U13](../scenario-catalog.md#u13) **V/A** | LISTEN/session locks are distinct from NOTIFY/transaction locks. In S affinity lasts while final backend lives. In T the detailed compatibility matrix applies; a supported cache does not virtualize the whole PG session. | Select a compatible mode; recreate resources after reconnect rather than continuing an old backend context. | [OD-GUC](../sources.md#od-guc) [PB-GUC](../sources.md#pb-guc) [OD-PREP](../sources.md#od-prep) [PB-PREP](../sources.md#pb-prep) [PG-LISTEN](../sources.md#pg-listen) [PG-LOCK](../sources.md#pg-lock) [PG-CURSOR](../sources.md#pg-cursor) |
| [U14](../scenario-catalog.md#u14) **V/A** | Baseline endpoint is RW/primary only. RO is separate: Odyssey read-only/prefer-standby; any B branch is separately configured. Neither role nor successful SELECT proves read-your-writes. | Send critical post-write reads to the primary or use an explicit LSN/causal contract. | [PG-WAL](../sources.md#pg-wal) [PG-SYNC](../sources.md#pg-sync) [PG-SNAPSHOT](../sources.md#pg-snapshot) [OD-TSA](../sources.md#od-tsa) [PB-HOST](../sources.md#pb-host) |
| [F01](../scenario-catalog.md#f01) **A** | Patroni must obtain/confirm authority, select an eligible standby and finish promotion; DCS quorum alone does not complete this path. The O branch can recover through TSA before the B branch receives a host update. Both endpoints are not atomically switched. | Reconnect, restore session state, establish outcomes and retry whole operations according to contract. | [PAT-ROLE](../sources.md#pat-role) [PAT-DEMO](../sources.md#pat-demo) [PG-RESET](../sources.md#pg-reset) [PG-COMMIT](../sources.md#pg-commit) [OD-FAIL](../sources.md#od-fail) [PB-FAIL](../sources.md#pb-fail) [PAT-CANDIDATE](../sources.md#pat-candidate) |
| [F02](../scenario-catalog.md#f02) **A** | Patroni must obtain/confirm authority, select an eligible standby and finish promotion; DCS quorum alone does not complete this path. The O branch can recover through TSA before the B branch receives a host update. Both endpoints are not atomically switched. Patroni graceful demotion uses fast stop with checkpoint: active sessions close and unfinished Tx do not continue. Pre-draining requires a separate procedure. | Prepare reconnect/session setup; do not assume long-running Tx preservation. | [PAT-DEMO](../sources.md#pat-demo) [PAT-SWITCH](../sources.md#pat-switch) [PAT-ROLE](../sources.md#pat-role) [PG-PROMOTE](../sources.md#pg-promote) [PG-RESET](../sources.md#pg-reset) [PB-RELOAD](../sources.md#pb-reload) [PB-FAST](../sources.md#pb-fast) |
| [F03](../scenario-catalog.md#f03) **V/A** | ASYNC RW can continue after one standby fails. In strict SYNC, ACK waits for an eligible sync copy; clients on the lost RO replica reconnect. | Distinguish primary loss from sync stalls; track deadlines and sent-COMMIT outcomes. | [PG-SYNC](../sources.md#pg-sync) [PAT-ROLE](../sources.md#pat-role) [PG-WAL](../sources.md#pg-wal) [PAT-CANDIDATE](../sources.md#pat-candidate) |
| [F04](../scenario-catalog.md#f04) **A** | Loss of od-rw does not close independent B clients and vice versa; switching products requires a new connection/contract, not Tx migration. | Reconnect after recovery or through a preconfigured alternate entry; establish outcomes separately. | [PG-RESET](../sources.md#pg-reset) [OD-FAIL](../sources.md#od-fail) [PB-FAIL](../sources.md#pb-fail) |
| [F05](../scenario-catalog.md#f05) **A** | PgBouncer RELOAD does not migrate sessions; WAIT_FOR_CLIENTS waits for clients and rolling needs multiple instances. Odyssey online restart starts a new acceptor; default drop_enabled closes old connections between Tx. | Handle possible reconnect, include drain in deadlines and do not promise zero interruption without a concrete procedure. | [PB-RELOAD](../sources.md#pb-reload) [PB-FAST](../sources.md#pb-fast) [OD-FAIL](../sources.md#od-fail) [PB-RESTART](../sources.md#pb-restart) [OD-RESTART](../sources.md#od-restart) |
| [F06](../scenario-catalog.md#f06) **A** | A PG may answer while its agent is unavailable; new role transitions depend on authority/peers. With baseline watchdog=off we claim no hard fencing for a stalled agent. | Do not write to arbitrary reachable PG just because a controller endpoint failed. | [PAT-ROLE](../sources.md#pat-role) [PAT-DEMO](../sources.md#pat-demo) [PAT-DCSError](../sources.md#pat-dcserror) [PAT-PEER](../sources.md#pat-peer) |
| [F07](../scenario-catalog.md#f07) **A** | The consumed DCS is consul; missing authority causes baseline Patroni primary demotion. failsafe=true is a separate all-peers branch, not automatic new leadership. | Reconnect/retry within deadlines/outcome contracts; read-only degradation is not preservation of the old PG session. | [PAT-DCSError](../sources.md#pat-dcserror) [PAT-FAILSAFE](../sources.md#pat-failsafe) [PAT-DEMO](../sources.md#pat-demo) [CONSUL-KV](../sources.md#consul-kv) |
| [F08](../scenario-catalog.md#f08) **A** | First hop: selected O/B branch. Disconnect does not establish sent-COMMIT outcome; new connect recreates the session. | Determine write/COMMIT outcomes, restore necessary session state and retry safely. | [PG-RESET](../sources.md#pg-reset) [PG-RESULT](../sources.md#pg-result) [PG-COMMIT](../sources.md#pg-commit) |
| [F09](../scenario-catalog.md#f09) **A** | A live frontend does not preserve downstream Tx. An active-backend error can close its linked client; detached clients are in another state. | Handle the outer-hop error/outcome rather than treating a proxy connection as a preserved PG session. | [OD-FAIL](../sources.md#od-fail) [PB-FAIL](../sources.md#pb-fail) [PG-COMMIT](../sources.md#pg-commit) |
| [F10](../scenario-catalog.md#f10) **A** | PG→PG WAL/ACK disruption is independent of the client endpoint. ASYNC, SYNC and remote_apply differ by settings, not by the presence of Odyssey and PgBouncer in parallel. | Choose the permitted consistency/availability trade-off and read-after-write routes explicitly. | [PG-WAL](../sources.md#pg-wal) [PG-SYNC](../sources.md#pg-sync) [PAT-ROLE](../sources.md#pat-role) |
| [F11](../scenario-catalog.md#f11) **A** | Patroni→consul through a local Consul agent. It is outside the SQL path but affects maintaining/appointing primary. Not every disruption immediately closes a client socket. | Use the normal route/role contract; do not bypass the controller when finding a writable node. | [PAT-CONSUL-LOCK](../sources.md#pat-consul-lock) [PAT-DCSError](../sources.md#pat-dcserror) |
| [F12](../scenario-catalog.md#f12) **A** | REST between Patroni peers. It is outside the SQL path but affects maintaining/appointing primary. Not every disruption immediately closes a client socket. | Use an overall deadline and distinguish no-primary state from pooler-connect failure. | [PAT-PEER](../sources.md#pat-peer) [PAT-FAILSAFE](../sources.md#pat-failsafe) [PAT-ROLE](../sources.md#pat-role) [PAT-CANDIDATE](../sources.md#pat-candidate) |
| [F13](../scenario-catalog.md#f13) **A** | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. TSA cache, DNS update and old-backend release are not atomic. M routing adds human delay; chains have each proxy state. | Account for propagation budgets, bound connect retries and do not blindly repeat uncertain writes. | [OD-TSA](../sources.md#od-tsa) [PB-HOST](../sources.md#pb-host) [PB-RELOAD](../sources.md#pb-reload) [PB-FAST](../sources.md#pb-fast) [PAT-API](../sources.md#pat-api) [PG-CONNECT](../sources.md#pg-connect) |
| [F14](../scenario-catalog.md#f14) **A** | Patroni checks divergent history and selects rewind/reinitialize/follow. New connections must select current role, not merely a reachable old address. | Do not reconnect to old PG merely because TCP responds; establish outcomes in the selected history. | [PAT-REJOIN](../sources.md#pat-rejoin) [PAT-DEMO](../sources.md#pat-demo) [PG-WAL](../sources.md#pg-wal) |
| [F15](../scenario-catalog.md#f15) **A** | Per-db/user/endpoint limits are not global PG admission control. The client distinguishes admission waits from already-sent SQL. | Bound requests/retries, identify wait cause/stage and avoid unbounded retry storms. | [OD-ATTACH](../sources.md#od-attach) [PB-TIMEOUT](../sources.md#pb-timeout) [PB-RETRY](../sources.md#pb-retry) [PG-CODES](../sources.md#pg-codes) |
| [C01](../scenario-catalog.md#c01) **A** | If PG is known not to have decided COMMIT yet, no local commit exists; the unfinished Tx does not migrate to a new backend. A client seeing only EOF/timeout usually cannot prove the disconnect occurred in this window. | Use outcome checks/idempotency; do not move unfinished Tx to a new socket. | [PG-COMMIT](../sources.md#pg-commit) [PG-RESET](../sources.md#pg-reset) [PG-RESULT](../sources.md#pg-result) |
| [C02](../scenario-catalog.md#c02) **V/A** | Applies to the SYNC variant of these PG servers. Commit is already local; ACK waiting/cancel-wait occurs inside PG. Controller DCS and the client pool are not this ACK boundary. | Do not replay as certainly rejected; distinguish local status, cluster policy and client ACK. | [PG-COMMIT](../sources.md#pg-commit) [PG-SYNC](../sources.md#pg-sync) |
| [C03](../scenario-catalog.md#c03) **A** | In this window PG has already committed the Tx, but a response is lost on an SQL hop. EOF does not mean rollback; with ASYNC the history selected after promotion may additionally lack that old local commit. | Check the business key/result on the current primary; use an idempotent application contract for retry. | [PG-COMMIT](../sources.md#pg-commit) [PG-RESULT](../sources.md#pg-result) [PAT-ROLE](../sources.md#pat-role) |
| [C04](../scenario-catalog.md#c04) **V/A** | Applies to the SYNC variant of these PG servers. Commit is already local; ACK waiting/cancel-wait occurs inside PG. Controller DCS and the client pool are not this ACK boundary. QueryCancelPending cancels only sync-ACK waiting: PG emits WARNING, not undo; read the warning and final COMMIT result. | Do not classify every cancel as no write; account for warnings and actual ACK policy. | [PG-SYNC](../sources.md#pg-sync) [PG-CANCEL](../sources.md#pg-cancel) |
| [C05](../scenario-catalog.md#c05) **A** | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. PQreset creates a new session; cached GUC/plan support does not restore old Tx, temp tables, locks or lost responses. | Separately perform reconnect, session restoration, outcome lookup and bounded whole-operation retry. | [PG-RESET](../sources.md#pg-reset) [PG-CONNECT](../sources.md#pg-connect) [OD-GUC](../sources.md#od-guc) [PB-GUC](../sources.md#pb-guc) |
| [X01](../scenario-catalog.md#x01) **O** | Individual consul/Patroni/PG mechanisms were examined, not all interleavings. No global safe/unsafe verdict follows from one lease or SQL result. | Follow each independent contract; avoid blind replay with unknown outcomes. | [PAT-DCSError](../sources.md#pat-dcserror) [PAT-FAILSAFE](../sources.md#pat-failsafe) [PG-SYNC](../sources.md#pg-sync) [PAT-API](../sources.md#pat-api) |
| [X02](../scenario-catalog.md#x02) **A** | Two independent endpoints. O TSA versus B M routing gives different recovery timing; switching between them does not migrate the PG session. | Do not change endpoint mid-Tx; check outcomes, parameter compatibility and separate Cancel paths. | [OD-ATTACH](../sources.md#od-attach) [OD-CANCEL](../sources.md#od-cancel) [PB-CANCEL](../sources.md#pb-cancel) [OD-GUC](../sources.md#od-guc) [PB-GUC](../sources.md#pb-guc) [PB-RELOAD](../sources.md#pb-reload) |

## 4. Transition sequence

Patroni must obtain/confirm authority, select an eligible standby and finish promotion; DCS quorum alone does not complete this path. The O branch can recover through TSA before the B branch receives a host update. Both endpoints are not atomically switched.

The application must then distinguish (1) an available endpoint, (2) a new PG session, (3) required session resources restored, and (4) outcomes of previous writes established. No stage proves the next. An open Tx does not resume at its last statement on another primary. Look up an uncertain COMMIT outcome before any permitted whole-operation retry.

## 5. Independent transparency properties

| Property | Profile finding |
| --- | --- |
| Single address | Two independent addresses/contracts; the application chooses a branch. |
| Primary discovery | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. |
| Client-connection preservation | Not promised on used-backend or first-endpoint loss; detached clients may have a different outcome. |
| PG session | S retains affinity only while the final backend lives; T is limited to specific virtualization. |
| Open Tx | Does not migrate during failover. |
| In-flight operation outcome | Can be unknown after lost responses; no universal request-ID registry. |
| ACK durability | Not guaranteed on a future primary under ASYNC; SYNC depends on conditions/selection rules. |
| Reconnect / retry | The application uses libpq reset/new connect, restores context and determines outcomes safely. |

## 6. User benefits and costs

- **+** Patroni automates promotion/rejoin: applications need not select history or run recovery themselves.

- **+** TSA can select a new final primary without changing the PG endpoint list under topology conditions.

- **+** Backend limits/reuse provide admission control; T multiplexes compatible workloads.

- **+** Applications can independently select client layers; failure of one need not affect the other branch.

- **−** DCS/peer REST add recovery conditions; a live PG host does not imply write availability.

- **−** Selected PgBouncer M routing needs a separate host update. Additional integration can automate it, but that is another explicitly specified contract.

- **−** Poolers add queueing, lifecycle and failure points; T changes the session contract. Throughput benefit was not measured.

- **−** Branches have different route/session contracts; two addresses are not one migrating session.

- **−** Consul sessions/local agents add failure paths. Replacing DCS does not fix lost COMMIT responses or session continuity.

## 7. Boundaries and open questions

Shared O: exact timing/SQLSTATE for particular wire failures, all simultaneous-failure interleavings, extension-specific session state and the complete pipeline contract were not measured/proved. Lack of runtime checks does not make an established local mechanism hypothetical, but does not support end-to-end availability promises.

For this composition: M routing needs a separate integration executor or manual action; findings do not generalize to a complete HAProxy/VIP deployment.

[Shared coverage map](../coverage-matrix.md) · [Comparison and PGiraffe requirements](../comparison.md)
