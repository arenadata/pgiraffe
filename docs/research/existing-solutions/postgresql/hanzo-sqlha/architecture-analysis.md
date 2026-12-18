# hanzoai/sql: architecture analysis

Source `ad40d55ca2242662b5806707aa8ba19845da210c`, review 2026-12-18.

## Exact external contract and actual runtime wiring

The Go sqlha executable constructs kine.NewStore and passes it to NewSupervisor. It does not construct the library QuorumStore or SQLCoordinator certificate path. Downloaded exact hanzo.ai/ha v1.1.3 from the Go module proxy; origin identifies commit45d49b17450d8cdc13b67b74e91aa4efcd6675b0. Kine.Store uses etcd-v3 Get and Txn: Create compares ModRevision=0; CAS compares expected ModRevision and puts JSON, else reads current record. RPC errors reset/rotate client and return failure. TTL is JSON ExpiresAt checked by the client, not an etcd TTL lease. Its adapter does not independently fsync or establish server consensus. The actual configured hanzod/Kine service's durable algorithm/version is not established by this client package. No vanilla Raft claim is justified. [1](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L65-L80)[8](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/kine/kine.go#L374-L447)

Lease epoch, local PG hanzo_ha_fence row and native PG WAL are three independent authorities/stores. highWaterEpoch and writeAuthorized are volatile supervisor state. Reconcile reads lease; unknown/regressive state fails closed; own lease renews via CAS; expired foreign lease invokes takeover only if enabled. A lease CAS ACK certifies metadata under the server contract, not durable user WAL. [2](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L638-L699)

## Candidate discovery gap in the executable

NewSupervisor stores opts.Candidates without a default. main supplies only Logger, so the real executable's candidate provider is nil. handleExpiredLease then uses a singleton local candidate, not an observed cluster maximum. It derives remaining healthy standby count from that list. With default FinancialSyncStrict, MinSyncStandbys=1 and no override, healthyPeers=0 makes the library durability Evaluate reject before CAS. With StandardAsync it may proceed after self-only selection; configured async accepts potential data loss. Injected candidate providers in tests are not runtime discovery. The library selector itself filters health/recovery/exact timeline and chooses highest replay LSN, sync status then ID; it cannot select a missing peer. [1](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L65-L80)[3](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1027-L1118)[9](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/adapters/sql.go#L159-L190)

## Promotion, fence and repair

On allowed takeover, CAS precedes pg_ctl promote; promotion failure leaves the won lease to expire/reconcile. The process controller waits for promotion. ensurePrimaryFenced first turns default read-only OFF and reloads, then creates/advances/verifies fence row and terminates stale non-superuser backends. Only after success is writeAuthorized published. Thus gateway opening follows the row check, but direct PG clients can observe a different opening boundary. The row is periodically asserted by supervisor, not automatically checked by every arbitrary SQL COMMIT. [4](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L823-L921)[5](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L374-L400)

Demotion first clears volatile authority, then attempts read-only ON/reload/backend termination, combines errors and does not stop PG there. PQ ZAP proxy periodically closes active connections and checks authorization before/after handshake; a frozen supervisor/proxy or privileged direct backend requires a separate deployment fence. A demoted node following a new lease holder stops PG, rewinds, configures standby and starts it; each error stops that sequence. Volatile RoleDemoted is lost on supervisor restart, so complete crash reconciliation must consider actual PG role and persisted standby configuration, not assume the previous in-memory branch resumes. [4](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L823-L921)[6](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L969-L1007)[7](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/pq_zap.go#L384-L397)

## Crash/effect boundaries and validation

CAS→promotion, promotion→row advance, read-only OFF→row check, row advance→gateway authority and stop→rewind→standby start are separate effects. No atomic cross-store installation or PGDATA snapshot linked to an authority epoch was established. Native sync COMMIT/visibility/replay rules apply; control CAS does not provide SQL ReadIndex, transaction migration or durable request-result dedup. Lost COMMIT reply stays unknown.

Go1.27.1 was acquired in the external cache. Selected unchanged-module unit tests failed during dependency setup: github.com/luxfi/consensus v1.36.95 and luxfi/crypto v1.20.2 could not be fetched (GitHub requested unavailable authentication). No test cases executed. Exact dependency source trace and wiring required no compiler substitution or go.mod rewrite. No PG cluster or hanzod service ran. Established: exact client adapter, nil runtime discovery, default strict rejection, ordered local actions. Partial/unavailable: deployed server protocol/persistence and full restart/frozen-host SQL guarantee.

## Native PG and external-authority boundary

The traced local supervisor changes PG defaults, executes fence-table SQL and invokes native promote/rewind/start. This is separate from the Kine-compatible service's CAS storage. That service's server implementation, durable voting/log protocol and snapshot recovery are unavailable in this review; client Txn methods do not establish Figure2 or §5.4 guarantees. The local fence table is native PG state, not the external service's replicated FSM snapshot. Normal native SyncRep/ProcArray semantics and their exceptions are documented [separately](../pg-integration-boundaries.md).

| Boundary / required contract | Actual evidence |
|---|---|
| Exclusive lease update | Client ModRevision CAS against external service; server atomicity/durability contract assumed, not source-proved |
| Epoch continuity | External JSON lease and local PG fence row; highWaterEpoch volatile |
| Membership/snapshots | External server protocol unavailable; no server InstallSnapshot inferred from client package |
| SQL authority | Supervisor/proxy gates and backend termination; no automatic epoch check on arbitrary COMMIT |
| Reads/retries | Metadata read does not refresh SQL snapshot or deduplicate unknown transaction outcome |

## State and crash windows

| State / owner | Persistence and recovery | Crash/error boundary |
|---|---|---|
| Lease JSON/ModRevision / external service | Txn API; server persistence/restart not established | CAS timeout means uncertain external result, not proof of no change |
| hanzo_ha_fence row / local PG | Native SQL/WAL; independent of external CAS | Lease and row can differ after crash between updates |
| role, highWaterEpoch, writeAuthorized / supervisor | Volatile; rebuilt from lease/PG probes | Previous RoleDemoted branch not itself durable restart intent |
| PGDATA/standby configuration / process controller | Native files/recovery/rewind, separate actions | Stop→rewind→configure→start is not one atomic installation |
| PG read-only versus proxy opening | GUC off precedes fence-row verification; proxy flag follows | Direct clients and proxy clients have different exposure windows |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | Control progress is not a complete-record WAL end LSN |
| Q3 | Control election/lease generation separate from PG timeline |
| Q4 | External CAS service with unverified server durability plus independent local PG fence row/WAL |
| Q5 | Lease JSON CAS at client interface; server replicated-entry boundary unavailable |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | External server snapshot/configuration recovery unavailable; PG checkpoint is independent |
| Q10 | Library exact-timeline selector is effectively self-only in main; cluster history eligibility is not established |
| Q11 | Offline rewind/rebuild or external rejoin policy; control truncation insufficient |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | Stop/rewind/configure/start are separate native actions; no epoch-bound physical installation proof |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | External CAS authority does not establish a SQL fresh-snapshot or speculative-state barrier |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | No native inherited-WAL current-term certification established |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`cmd/sqlha/main.go:65–80`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L65-L80)
2. [`cmd/sqlha/supervisor.go:638–699`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L638-L699)
3. [`cmd/sqlha/supervisor.go:1027–1118`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1027-L1118)
4. [`cmd/sqlha/supervisor.go:823–921`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L823-L921)
5. [`cmd/sqlha/main.go:374–400`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L374-L400)
6. [`cmd/sqlha/supervisor.go:969–1007`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L969-L1007)
7. [`cmd/sqlha/pq_zap.go:384–397`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/pq_zap.go#L384-L397)
8. [Kine CAS client](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/kine/kine.go#L374-L447)
9. [Durability Evaluate](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/adapters/sql.go#L159-L190); [selector](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/adapters/sql.go#L730-L763).
