# Sessions and pooling modes: compatibility boundaries

[Русский](session-compatibility.ru.md) · [Registry](README.md)

**S=session; T=transaction; P=statement.** The table compares live connections without a primary change. After PG-backend loss no column promises session migration. It applies to every dossier; chains/endpoints add conditions. Status is K for mechanisms and A for the resulting user contract.

<a id="set-local"></a>

## SET-LOCAL: SET LOCAL / SET TRANSACTION within one explicit transaction

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| One backend is retained through Tx completion; PG ends settings at commit/rollback. | Same with correct T binding; roll back after an error first. | Same; session-independent code is preferable. |

[PG-ERROR](sources.md#pg-error) [OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="guc"></a>

## GUC: SET/RESET of tracked GUCs

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Settings live in the PG session until reset/disconnect. | maintain_params/deploy restores known values, not all backend state. Account for final-PG ParameterStatus. | VarCache stores reported GUCs. PG18 search_path and default_transaction_read_only are supported; blanket SET prohibition is inaccurate. |

[OD-GUC](sources.md#od-guc) [OD-VARS](sources.md#od-vars) [PB-GUC](sources.md#pb-guc)

<a id="role"></a>

## ROLE: Untracked GUCs / SET ROLE

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Work within the pinned session subject to PG privileges. | No complete virtualization claim: a ROLE enum alone does not prove capture/replay of all SET ROLE; establish context in Tx or use S. | Not automatically in reported/tracked parameters; session state can reach another client. Use S or explicit Tx-local context. |

[OD-VARS](sources.md#od-vars) [OD-GUC](sources.md#od-guc) [PB-GUC](sources.md#pb-guc)

<a id="prep-proto"></a>

## PREP-PROTO: Protocol named Parse/Bind

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Native prepared objects belong to the backend; recreate after session loss. | T with pool_reserve_prepared_statement=yes: caching/renaming and preparation on the required backend; DDL/invalidation need separate checks. | T with max_prepared_statements=200: name virtualization and re-prepare, not migration of an executing query. |

[OD-PREP](sources.md#od-prep) [PB-PREP](sources.md#pb-prep)

<a id="prep-sql"></a>

## PREP-SQL: SQL PREPARE / EXECUTE

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Available until the PG session ends. | Arbitrary SQL names remain native PG objects; virtual EXECUTE for internal names does not prove cross-Tx support. One Tx uses one backend. | Protocol caching does not virtualize arbitrary SQL PREPARE across Tx; one Tx retains its backend. |

[OD-PREP-SQL](sources.md#od-prep-sql) [PB-PREP](sources.md#pb-prep) [OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="temp-tx"></a>

## TEMP-TX: TEMP ON COMMIT DROP

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| PG table with the specified lifetime. | Create/use/drop at commit within one Tx; no dependency on the next Tx. | Same; do not separate creation/use into different autocommit transactions. |

[OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="temp-session"></a>

## TEMP-SESSION: TEMP PRESERVE/DELETE ROWS across Tx

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Persist in the same backend; disappear after reconnect. | T does not guarantee the same backend next Tx; no general temp-state migration. | Same boundary: backend reuse by another client is not temp-table migration. |

[OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="cursor"></a>

## CURSOR: Cursor WITHOUT HOLD

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Used within an open Tx; commit/rollback ends its portal. | T retains the backend within Tx; a long cursor retains pool capacity. | Same; timeout/connection loss does not resume FETCH on another backend. |

[PG-CURSOR](sources.md#pg-cursor) [OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="cursor-hold"></a>

## CURSOR-HOLD: Cursor WITH HOLD

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Survives commit in the same session; not migrated on failover. | T may release the backend after commit; the portal is not restored on the next one. | Same limitation; use S or change the application. |

[PG-CURSOR](sources.md#pg-cursor) [OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="listen"></a>

## LISTEN: LISTEN / UNLISTEN

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| PG-session registration; reissue after reconnect and reread durable state. | Baseline T with pin=no provides no durable listen session. pin_on_listen can retain a backend, reducing multiplexing; it does not eliminate failover or missed events. | T gives no LISTEN session affinity; a separate S session is preferable. |

[PG-LISTEN](sources.md#pg-listen) [OD-LISTEN](sources.md#od-listen) [PB-POOL](sources.md#pb-pool)

<a id="notify"></a>

## NOTIFY: NOTIFY

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Delivered after commit to current listener sessions of the same database/node; not a client recovery log. | Sending from a Tx is possible; pooling does not guarantee client receipt after failover. | Same. Reliable consumption needs an application durable log. |

[PG-LISTEN](sources.md#pg-listen)

<a id="lock-tx"></a>

## LOCK-TX: Transaction advisory lock

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Released when Tx ends; losing the backend ends ownership. | T preserves this contract while retaining the backend through commit/rollback. | Same; a lock is not durable evidence of business-operation completion. |

[PG-LOCK](sources.md#pg-lock) [OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="lock-session"></a>

## LOCK-SESSION: Session advisory lock

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Ownership belongs to the backend session and does not survive reconnect. | T does not preserve session ownership: the next backend can differ and the previous one can serve another client. | Same; later unlock need not reach the owner backend. |

[PG-LOCK](sources.md#pg-lock) [OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

<a id="copy"></a>

## COPY: COPY / result streaming

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Query and Tx belong to the connection; an incomplete stream is not a successful load. | Backend remains attached through the protocol exchange; no automatic resume after failover. | COPY/outstanding requests prevent premature release; partial results are not final success. |

[OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool) [PG-RESULT](sources.md#pg-result)

<a id="backend-local"></a>

## BACKEND-LOCAL: pg_backend_pid / currval / lastval

| Direct PG or S with a pinned final backend | Odyssey T | PgBouncer T |
| --- | --- | --- |
| Observe one PG session; a new connection changes its identity. | T can change backends across Tx; session-local observations do not identify the logical client. | Same boundary; sequence gaps after rollback are a separate normal PG property, not a pooler defect. |

[OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool)

## Serial poolers

| Outer / inner | Application contract |
| --- | --- |
| S / S | Final-backend affinity lasts for the client session with a fixed route; reset/auth/cancel require correct configuration on both hops |
| S / T | Outer S pins only the connection to the second pooler. Inner T still changes final PG backends after Tx |
| T / S | Inner S pins a backend to an outer-pooler connection, not the end user. Outer-T users can share that session |
| T / T | Tx remains attached through both hops; session state does not become portable. Prepared/GUC must be transmitted and handled by both; full compositional compatibility is unproved |
| Any P hop | Explicit multi-statement Tx are outside the selected contract. PgBouncer explicitly rejects transaction blocks; Odyssey accepts P configuration, but full equivalence of its restrictions to PgBouncer is not statically established |

S/P, T/P, P/S, P/T and P/P inherit the any-P restriction; they are not claimed as supported multi-statement-transaction applications. Two T layers do not double session compatibility. In O→B, outer Odyssey TSA describes final PG only if inner B retains that destination: baseline inner B is therefore local fixed-host S. Replacing it with arbitrarily balancing T requires new analysis.

[OD-DETACH](sources.md#od-detach) [PB-POOL](sources.md#pb-pool) [OD-TSA](sources.md#od-tsa) [OD-PREP](sources.md#od-prep) [PB-PREP](sources.md#pb-prep)

## What static review does not close

O: the full extended-protocol pipeline/COPY matrix for every S/T/P pair; all SET ROLE, GUC rollback and prepared-invalidation forms; startup/Cancel metadata propagation through two different poolers; the complete experimental pin_on_listen contract. These are distinct boundaries: code or one upstream test does not prove arbitrary-version interoperability. Principal S/S and S/T rules above are A-level deductions from backend retention, not executed interoperability tests.
