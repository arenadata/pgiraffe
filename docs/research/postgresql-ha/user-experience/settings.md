# Comparison conditions and error contracts

[Русский](settings.ru.md) · [Registry](README.md)

**These are analytical profiles, not deployed configurations.** Values below are selected for comparability, not measurements, universal defaults or a validated deployment recipe. Exact versions and source status are in the [source registry](sources.md). Every dossier inherits these conditions and declares its differences.

## Shared baseline

| Condition | Selected profile |
| --- | --- |
| Data | PG 18.7: one primary and two physical standbys; local PGDATA copies, streaming WAL; `fsync=on`, `full_page_writes=on`, `wal_level=replica` |
| Application | C application using libpq 18.7, no hidden ORM retries; simple/extended protocol, application-managed async I/O |
| Direct connection | Static pg1,pg2,pg3 list; `target_session_attrs=read-write`; `connect_timeout=3` seconds per host/address attempt, not for the entire failover |
| Via pooler | One selected client endpoint; libpq `target_session_attrs=any`. Role checking belongs to the explicitly selected router, not an endpoint name |
| Baseline pool | S=session on every hop; T=transaction is analyzed separately. Automatic SQL read splitting, virtual transactions and experimental LISTEN pinning are disabled |
| Baseline replication | ASYNC: `synchronous_commit=on`, empty `synchronous_standby_names`; Patroni `synchronous_mode=off`. COMMIT acknowledges local durability, not presence on the future standby |
| PG timeouts | Comparison choices: `statement_timeout=30s`, `idle_in_transaction_session_timeout=60s`; the application owns its overall deadline |
| Workload boundaries | One logical database/user app; PG `max_connections=100`; 20 backends per examined db/user/endpoint pair. This is not a global cap across all routes |

[PG-CONNECT](sources.md#pg-connect) [PG-COMMIT](sources.md#pg-commit) [PG-SYNC](sources.md#pg-sync) [PB-POOL](sources.md#pb-pool) [OD-DETACH](sources.md#od-detach)

## Authentication and TLS

**Selected profile:** TCP with TLS on every SQL hop; libpq validates its first server certificate/name (`sslmode=verify-full`), and each pooler independently validates its next server certificate/name. Each pooler terminates inbound TLS and creates a separate outbound connection: this is not one client-to-PG TLS tunnel. The logical app identity is preserved on every hop, with no forced-user mapping; SCRAM login uses explicitly provisioned frontend/backend credentials. A SCRAM verifier alone is not assumed sufficient for every downstream login. PgBouncer uses separate client/server TLS settings and auth_file; Odyssey uses listen TLS, rule authentication and storage TLS/credentials. Auth-query and external identity providers are outside baseline. These are model conditions, not a tested config file; exact two-pooler auth/certificate compatibility remains O1. Certificate, frontend-auth and downstream-auth failures occur at different admission stages; pooler login alone does not establish a ready new PG backend.

[PG-CONNECT](sources.md#pg-connect) [PB-AUTH](sources.md#pb-auth) [PB-TLS](sources.md#pb-tls) [OD-AUTH](sources.md#od-auth)

## Poolers and routes

**Odyssey:** storage lists PG endpoints and the RW route uses TSA `read-write`. `maintain_params=yes`; S cleans backends before reuse, while T+prepared is a separate profile with `pool_reserve_prepared_statement=yes`. Do not assume arbitrary `DISCARD ALL`/prepared-cache combinations are compatible. Baseline `pool_pin_on_listen=no`, `auto_route_ro_on_standby=no`, `virtual_processing=no`. Pool wait: `pool_timeout=10000` ms; `backend_connect_timeout_ms=3000`; client login budget 15s. Role cache interval is selected as 1000ms (`endpoints_status_poll_interval`); TSA is not instantaneous monitoring.

**PgBouncer:** one current PG host for RW. Baseline route M: after promotion an operator updates host and issues RELOAD; this human step has no finite automatic RTO. This concretizes the minimal composition, not all PgBouncer deployments. Route A through a separate HAProxy/VIP/DNS controller can automate the step, but that component and contract need separate study; host lists alone do not replace it. Comparison settings: `query_wait_timeout=10s`, `server_connect_timeout=3s`, `server_login_retry=1s`, `client_login_timeout=15s`, `query_timeout=0`, `server_fast_close=0`, T `max_prepared_statements=200`. In S, changing host need not immediately detach the old backend; forcing closure speeds switching by disconnecting clients.

[OD-TSA](sources.md#od-tsa) [OD-ATTACH](sources.md#od-attach) [OD-GUC](sources.md#od-guc) [OD-PREP](sources.md#od-prep) [OD-CONFIG](sources.md#od-config) [PB-HOST](sources.md#pb-host) [PB-RELOAD](sources.md#pb-reload) [PB-FAST](sources.md#pb-fast) [PB-TIMEOUT](sources.md#pb-timeout)

**Two poolers:** baseline S/S. In parallel, the application chooses one endpoint; products do not move clients between each other. In Odyssey→PgBouncer, an inner PgBouncer on each PG node is fixed to local PG and uses S: outer Odyssey TSA probing and subsequent SQL concern the same final PG. In PgBouncer→Odyssey, outer PgBouncer points to one stable Odyssey endpoint, which selects the primary. Chains are A-level protocol-composition deductions, not tested vendor reference architectures. Cancel forwarding, startup metadata and nonstandard parameter propagation through both hops remain separate evidence boundaries.

## Role management and durability

**Manual:** neither pooler promotes PG. An operator must identify an eligible copy, prevent writes on the former primary, promote and update destinations. History and RTO depend on that procedure; the study does not attribute automatic preservation of every ACK to the operator. Unconsumed etcd adds no management: its quorum loss alone does not change the SQL path.

**Patroni:** three agents; etcd has three voting members; alternative H uses three Consul servers and a Consul client agent per PG node, API v1, `consistency=consistent`, `register_service=false`. Baseline `ttl=30s`, `loop_wait=10s`, `retry_timeout=10s`, `maximum_lag_on_failover=1048576`, `check_timeline=true`, `failsafe_mode=false`, `watchdog.mode=off`, paused disabled; rewind enabled with prerequisites, otherwise reinitialize is required. These selected parameters do not prove an upper failover bound. The Consul backend specifies session `behavior=delete`, `lock_delay=0.001`; its standard 15s lock delay must not be added to this implementation RTO.

**Failover eligibility:** Patroni compares local LSN with the last published position, checks timelines and peer responses; active synchronous mode additionally restricts candidates through sync membership. `maximum_lag_on_failover=1048576` does not mean an absolute RPO ≤1 MiB: primary may have accepted further writes since publication. No eligible candidate means no promised automatic promotion. An unreachable peer REST endpoint differs from PG SQL unavailability.

[PAT-CANDIDATE](sources.md#pat-candidate) [PAT-PEER](sources.md#pat-peer) [PAT-SWITCH](sources.md#pat-switch) [PAT-DEMO](sources.md#pat-demo)

**SYNC variant:** PG `synchronous_commit=on`; Patroni `synchronous_mode=on`, `synchronous_mode_strict=true`, `synchronous_node_count=1`. Missing required replicas block ACK instead of automatically weakening the guarantee. This is conditional on normal automatic candidate selection, not forced promotion of a stale replica, client overrides of synchronous_commit, cancelled sync waits or loss of all ACK holders. Manual SYNC selects `synchronous_standby_names=FIRST 1 (pg1, pg2, pg3)` with matching standby application_name values; a separate manual procedure still determines the eligible next primary. `remote_apply` additionally waits for replay on the selected synchronous replica, not freshness on every standby.

[PAT-DCS](sources.md#pat-dcs) [PAT-ROLE](sources.md#pat-role) [PAT-DEMO](sources.md#pat-demo) [PAT-REJOIN](sources.md#pat-rejoin) [PAT-FAILSAFE](sources.md#pat-failsafe) [PAT-CONSUL](sources.md#pat-consul) [PAT-CONSUL-LOCK](sources.md#pat-consul-lock) [CONSUL-KV](sources.md#consul-kv) [PG-SYNC](sources.md#pg-sync)

## Errors, timeouts and operation outcomes

| Origin | Observation | Application action |
| --- | --- | --- |
| PG SQL ERROR | `25P02`: already-aborted transaction; `25006`: prohibited write in read-only transaction; `53300`: connection exhaustion; `40001`: serialization failure; `40P01`: deadlock | Read PGresult SQLSTATE; end/roll back the transaction; retry according to cause, not a blanket rule |
| PG cancel / statement timeout | Usually `57014`; explicit transactions require rollback/rollback to savepoint | Await the original query result. Successful libpq Cancel means successful dispatch, not acknowledged cancellation or proven rollback |
| PG idle-in-transaction timeout | `25P03`, connection terminated | Recreate connection/session; check whether COMMIT was already sent |
| PG stop | May report `57P01`; an abrupt loss may provide only EOF/transport error | Do not require a server SQLSTATE from broken transport |
| PgBouncer-generated error | send_pooler_error defaults to `08P01` unless another code is supplied; `query_wait_timeout` disconnects the waiting client | Do not automatically interpret this as an application SQL/protocol bug; identify message origin |
| Odyssey backend error | The examined frontend path reports connection failure and closes the attached client | Restore the client session; establish sent-COMMIT outcome separately |
| libpq transport | `PQstatus`, `PQresultStatus`, `PQerrorMessage`; PG_DIAG_SQLSTATE may be absent | C libpq does not generate Python/Java exceptions; other language/ORM mappings are outside this study |

[PG-CODES](sources.md#pg-codes) [PG-ERROR](sources.md#pg-error) [PG-CANCEL](sources.md#pg-cancel) [PG-RESULT](sources.md#pg-result) [PB-ERROR](sources.md#pb-error) [PB-TIMEOUT](sources.md#pb-timeout) [OD-FAIL](sources.md#od-fail)

**Three COMMIT windows:** if the server is known not to have decided before disconnect, the old transaction is unfinished; a client without a trace usually lacks that knowledge. During sync wait, commit is already local but required ACKs are pending. Once committed with a lost response, EOF does not determine outcome; blind replay may duplicate a business operation. Use a new outcome query keyed by a business/idempotency key and retry the whole operation according to application contract. Neither native PG nor a pooler adds a universal client-request outcome registry. A client deadline expiring does not itself cancel the server operation.

**Outcome lookup is not a universal exactly-once guarantee.** Store the operation identifier/result atomically with the business change. Under ASYNC, an absent record on the new primary does not prove the former primary never executed it; external effects may already have occurred. External actions and key-retention periods need their own contract. Poolers do not add such a registry automatically.

**Recovery budget:** detection → promotion eligibility → recovery/promotion → route update → new connect/auth → session restoration. Queueing may add another wait. Stages can overlap; adding configuration values does not prove recovery time. Applications own overall async libpq connect/cancel deadlines. With two poolers, queues are nested: an outer backend can be occupied waiting for the inner pool while PG has not started SQL.
