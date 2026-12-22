# User experience

English | [Русский](user-experience.ru.md)

**Status:** source analysis and targeted checks, 2026-12-21. Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`; PostgreSQL/libpq 18.7. **Source** denotes an established mechanism; **tested** denotes an observation in the stated scenario; **untested** denotes an outstanding guarantee. Compatibility with every driver and overall fault tolerance have not been established.

## Brief

**The application connects with a regular PostgreSQL driver to the fixed main-port address of `pg_raft_proxy`. The proxy selects a primary from reported `leader + serving` status and binds each connection to one PG backend; PostgreSQL handles SQL and session state. When the proxy detects a primary change or loses an unambiguous route, it closes main-port connections to the former node. The client reconnects to the same address, initializes a new session and decides whether to retry the operation.** [Routing][route], [TCP relay][bridge], [status][tracker], [closure][close].

Similarity to a single PG is demonstrated for ordinary operations in the selected libpq scenario. A single address does not provide session continuity, transparent transaction continuation or resolution of a lost COMMIT outcome. These are the main additional application responsibilities compared with a continuously running single PostgreSQL.

## Standard user workflow

1. Obtain the proxy address, port, database name and ordinary PG credentials. No special Raft driver or client API is required in the inspected SQL path.
2. Open a connection. The proxy selects the single node reporting `leader + serving`; `serving` follows PG primary preparation, including promotion and timeline commitment. [Selection][tracker], [PG readiness][promote].
3. Execute ordinary SQL, use `BEGIN`/`COMMIT`/`ROLLBACK`, parameters and session state. The proxy relays bytes, does not parse SQL and is not a connection pooler; one frontend is bound to one backend. [Source][bridge].
4. Receive PostgreSQL's response. For writes, distinguish a SQL result from a successful COMMIT; acknowledgement conditions depend on capture/wait and the settings below.
5. On disconnection, discard the unusable connection, reconnect to the same address and repeat session initialization. Retrying a business operation requires a separate decision about its outcome and whether duplicates are acceptable.

An ordinary libpq connection string; values and timeout are illustrative:

```text
host=<proxy-host> port=<proxy_pg_port> dbname=<db> user=<user> connect_timeout=10
```

| Endpoint | Behavior |
| --- | --- |
| `proxy_pg_port`, default 5432 | Main application address; new connections go to the selected primary. SQL reads are not automatically distributed to standbys. |
| `proxy_pg_port + 1 + i` | Fixed route to `servers[i]` regardless of role. It can intentionally reach a standby, but does not follow the primary. |
| `servers[i].hostname:pg_port` | Direct access to a specific PG, bypassing the proxy. The client must discover its role and select an address. |

[Ports][ports], [routes][route]. Optional libpq `target_session_attrs=read-write` checks whether a PG session is suitable for writes; it does not establish Raft leadership authority. [PG semantics][session-attrs].

**Access and TLS.** PG authenticates using its roles and `pg_hba.conf`; the proxy creates a new TCP connection to PG, so PG's network peer is the proxy. TLS passes through to PostgreSQL without termination at the proxy. The targeted check passed SCRAM and `sslmode=verify-full`, rejection of a wrong password/certificate hostname, and a new TLS connection after handover. A certificate matching the endpoint was explicitly configured on all three test PG instances. This checks one configuration, not automatic certificate provisioning by the product. GSS, client certificates and rotation remain untested. [TCP path][bridge], [PG settings][pg-config], [TLS name check][tls-name], [results](experiments/user-experience/results.json).

## Sessions and compatibility

The following table uses the [new real PG/libpq run](experiments/user-experience/README.md): hooks + `fsync`, both ledger sync flags true, epoll, controlled `stepdown`.

| Feature | Normal operation: tested | After reconnection: tested / application action |
| --- | --- | --- |
| Transactions | INSERT/COMMIT and explicit ROLLBACK; another connection sees acknowledged rows | IDs and values of three acknowledged rows were verified; an INSERT without COMMIT was absent. The open transaction does not continue. |
| Session GUC and temporary table | The setting and table persist within the same session | Session SET state is not migrated; the checked custom GUC and temp table were absent. Rerun session setup and recreate required temporary objects. |
| Prepared statements | SQL `PREPARE` and protocol `PQprepare`/`PQexecPrepared` work; `PQexecParams` returns the expected result | Statements are absent; using the old protocol name returned `26000`. The driver/application must prepare again. |
| `WITH HOLD` cursor | FETCH continued after COMMIT within the old session | The cursor is absent; FETCH returned `34000`. Resuming a scan requires an application-level method. |
| Session advisory lock | Another backend could not acquire the held lock | The new primary allowed acquisition of the same lock; ownership is not transferred. This does not prove a distributed mutex under partition. |
| LISTEN/NOTIFY | A notification was received through libpq | The new session has no subscriptions; after a new LISTEN it received a notification again. No mechanism for recovering missed events was established. |
| COPY | Text COPY FROM STDIN and TO STDOUT passed through the proxy | COPY interruption during failover was not separately exercised; the relay has no automatic resume. |
| Ordinary query cancellation | Canceling `pg_sleep` through a separate libpq CancelRequest returned `57014`; the connection remained usable | Cancellation during a role transition remains untested. COMMIT-wait cancellation is addressed separately below. |

Session ownership of prepared statements, cursors, LISTEN and advisory locks follows native PG. Transaction advisory locks are released at transaction end; they are distinct from the tested session lock. [Prepared][pg-prepare], [cursor][pg-cursor], [LISTEN][pg-listen], [advisory locks][pg-locks].

**Compatibility limit.** The checks cover libpq18.7, blocking text parameters and text COPY. The same protocol contract is expected for Asio/io_uring from relay source and prior echo tests, but this entire PG scenario was not run on those engines. JDBC, Npgsql, psycopg, ORMs, pipeline mode, binary COPY/parameters, replication connections and all specialized SQL features are not certified by this run.

**Data outside WAL (model-derived).** Changes to `UNLOGGED` table data are not WAL-logged and are not natively replicated to standbys. The inspected Dirac path agrees on WAL operations, so it does not transfer such tables' contents between PG nodes. Client-protocol compatibility does not extend that guarantee; a separate UNLOGGED failover was not tested. [PG semantics][pg-unlogged], [Raft log contents][wal-payload].

**Visible engine difference: address resolution (source).** Asio runs a resolver for each new upstream connection. Epoll/io_uring retain the first successfully resolved PG address and retry resolution only while no address exists (`len==0`); no cache reset on ordinary connect failure was found in the inspected path. Thus, if the IP behind a backend hostname changes, a client connection retry alone does not establish that the proxy refreshes the address. DNS switching was not separately exercised. [Asio][route], [epoll][epoll-dns], [io_uring][uring-dns], [shared resolver][resolve].

## What a write acknowledgement means

**A SQL response, a WAL COMMIT record, Raft commit, disk sync and PG replay are different events.** SQL already modifies pages in memory; even a COMMIT record may exist before quorum. PG's ordinary synchronous path performs `XLogFlush → mark XID committed → SyncRepWaitForLSN`, retaining the XID in ProcArray and holding locks until the wait ends. [PG ordering][pg-commit], [detailed analysis](commit-barrier-analysis.md#commit-record-before-quorum).

| Dirac mode | Where ordinary COMMIT with `synchronous_commit=on` waits for Raft | Material application condition |
| --- | --- | --- |
| FUSE + `fsync` | Intercepted WAL flush completes after Raft commit/apply | Requires working capture and a supported flush path. Ordinary cancel is not established as an immediate way out of this wait. |
| Hooks + `fsync` | The WAL flush hook waits for the daemon's commit/apply response | A controlled PG probe held the F-wait despite cancel; this is not the whole cluster fault scenario. |
| FUSE + `sync_rep` | Native SyncRep/walsender waits for the synthetic `SyncAcker` | Native cancel can release the wait for an already locally committed transaction with a warning before replication confirmation; this follows from the caller and a separate PG probe. |
| Hooks + `sync_rep` | A custom commit hook waits for agreement through the requested LSN | Cancel did not complete the checked C-wait. `synchronous_commit=local/off` bypassed the C-hook. |

[Tracker][barrier], [hook][hook], [hook caller][hook-caller], [native cancel][pg-sync-cancel], [controlled PG probe results](experiments/commit-barrier/native-results.json). F/C-probes replace Raft with an endpoint; they are not four complete PG fault tests. Ordinary query cancellation in the previous table does not establish COMMIT-wait behavior.

**Durability conditions.** With `synchronous_commit=off`, a successful response may precede WAL flush even in `fsync` mode; in `sync_rep`, `local` also removes the separate quorum wait. The proxy does not block such SET commands. With the barrier active, ACK establishes agreement on the corresponding prefix, but majority power-loss durability requires ledger sync; `leader_sync` and `follower_sync` default to false. Enabling both is a necessary condition of the inspected strict mode, not a completed power-loss recovery proof. [Settings][sync-config], [PG commit][pg-commit].

Raft ACK does not wait for replay on other PostgreSQL instances. Synthetic `apply` feedback in FUSE + `sync_rep`, including PG `remote_apply`, does not establish redo on another PG node; the custom hook also waits for Raft, not remote PG replay. `sync_rep` retains a separate unresolved speculative-PGDATA recovery obligation. [ACK][acker], [hook][hook], [recovery boundaries](design-takeaways.md).

## Reads and consistency

- **Main port:** a SQL read reaches the same PG backend as a write; there is no SQL parsing or separate read routing. On an unchanged primary, native MVCC and the selected PG isolation level apply. Read-your-writes in a new ordinary snapshot was demonstrated by the checked rows, including a new connection after handover; this does not cover every isolation level or failure.
- **Fixed-node port:** a standby replays with a delay. In the initial check, a standby query after acknowledged table creation returned `42P01`; subsequent runs also observed the schema's initial absence, then waited for replay and verified the contents of three rows. After catch-up, INSERT returned `25006`. A primary ACK establishes neither data nor schema freshness on a standby. [Observations](experiments/user-experience/results.json).
- **Linearizability under failures:** the SQL path does not run a quorum/ReadIndex check before each read. The proxy selects a backend from periodic status; another query in an existing session is not rerouted. Node stops PG upon processing role loss, but that does not prove fencing during a daemon pause or partial partition. The absence of a ReadIndex/lease protocol is established in code; it is not merely missing test coverage. A specific read outcome on the old primary still needs observation. [Protocol and limits](source-verification.md#client). [Tracker][tracker], [relay][bridge], [fencing][fence].

## Failures: the application's view

| Scenario | Automatic system action | Client observation | Application action | Conditions and evidence |
| --- | --- | --- | --- | --- |
| New connection with no ready primary | Hold TCP until a route or deadline; zero/multiple `serving` nodes means no route | A route becoming available resumes connection setup; expiry without a route closes it. The driver's timeout may fire earlier | Choose an overall wait budget and a connection retry policy | Source default: `failover_window=30s`; echo tests on all three engines use a 3s window. Not a failover SLA. [Options][options], [test][proxy-test] |
| Primary HA status lost while PG remains reachable | If the closed HA channel leaves no unambiguous primary, tracker removes the route and main-port bridges close | SQL connection loss is possible without an independent PG failure | Reconnect once routing recovers; account for the control-channel dependency | Source-derived, not separately exercised. [Tracker][tracker], [close][close] |
| DNS/connect to selected PG fails | Proxy closes the connection | Network error; server SQLSTATE may be absent | Reconnect; do not assume the query was automatically retried | Default upstream `connect_timeout=5s`. [Route][route] |
| Primary changes, idle connection | Close the old main-port bridge | In the PG/libpq run, the next operation returned a fatal result, CONNECTION_BAD and no SQLSTATE | Create a new connection and run session setup | Tested for controlled handover; not every driver's universal error. [Results](experiments/user-experience/results.json) |
| A query is executing | Close the old connection; stop the old primary's PG after processing role loss | The checked `pg_sleep` was interrupted; for another query, disconnection alone does not establish the transaction outcome | Distinguish loss of connection from proven rollback | PG run and [close][close], [fence][fence] source |
| Open transaction, COMMIT not sent | No session migration | The checked uncommitted INSERT was absent after reconnect | Begin a new transaction; repeat it entirely only when external effects allow it | Tested; not equivalent to losing a COMMIT reply |
| COMMIT sent, reply lost | No client-result journal or deduplication in the SQL path | Disconnection alone cannot distinguish commit from no commit | Check the business outcome by durable ID or use previously designed idempotency | Derived from relay source; no lost-reply injection. [Bridge][bridge] |
| Quorum unavailable | The relevant write wait receives no commit; fence tracker on role loss | Waiting/disconnection are possible; immediate cancel and a fixed delay are not guaranteed | Use a bounded application budget; do not interpret timeout as proof of rollback | Raft/tracker and F/C-probes, not a complete PG partition. [Checks](experiments/commit-barrier/README.md) |
| Fixed-node/direct endpoint | Remain bound to the node; primary-change callback does not move fixed-port pairs | Possible old standby, read-only rejection or disconnection from stopped PG | Check the intended target and acceptable lag | Source and echo test; PG standby checked separately. [Route][route], [test][proxy-test] |
| Proxy itself unavailable | No migration of its sockets/sessions to another proxy | Shared endpoint unavailable | Use an external endpoint-availability mechanism if provided by deployment | No built-in proxy HA in the stated design; not separately fault-tested. [Project documentation][proxy-design] |

libpq `connect_timeout` is the client's connection limit, separate from proxy `connect_timeout` and `failover_window`; it may expire before 30 seconds. None of these is a maximum COMMIT duration. [libpq documentation][client-timeout]. TCP disconnection does not require the proxy to send a SQL ErrorResponse; no single SQLSTATE is assigned to it. Reconnecting creates a new PG session and does not replay prior SQL. [Relay][bridge], [libpq reset][pg-reset].

## Assessment for PGiraffe

| Product goal | Useful approach / established limitation | Implication for us |
| --- | --- | --- |
| Simple connection | One main endpoint and ordinary libpq; the application does not select a leader | Hide topology and role selection from the ordinary SQL client. Endpoint availability also belongs in the contract. |
| Natural session behavior | A fixed frontend/backend pairing preserves native session features during operation | Assess compatibility with actual scenarios, including protocol prepared statements, COPY and cancel. |
| Role transition | The same address works after reconnect, but the old session ends | Define driver/application responsibilities for reconnect, session setup and transaction retries. |
| Clear guarantees | ACK depends on wait/GUC/sync; standby schema can lag too | Align the user contract with settings and distinguish replay from delivery acknowledgement. |
| Safe retry | The application owns lost COMMIT outcome handling and deduplication | Consider operation identity and outcome discovery separately from connection routing. |

A single PG also loses sessions after its own crash/restart. Disconnection at failover alone therefore does not establish that Dirac is worse than a single PG; differences from uninterrupted single-node operation and automation limits must be explicit. Performance and other drivers' usability were not measured here. Assessment basis: [product principles, §1](../../../../project-principles.md).

## Coverage and open questions

The new [UX run](experiments/user-experience/README.md) checked ordinary operations and controlled handover in one configuration; the earlier [lifecycle run](experiments/lifecycle/README.md) independently checked an open transaction and a new session. Older `proxy_test` uses actual Raft with echo backends on three engines; four node-smoke modes use PG and pgbench with default sync values. These are different evidence scopes, not a complete compatibility matrix.

Outstanding: lost COMMIT replies and application retries; partial partition/daemon pause and the old primary; other drivers and exception handling; complete protocol/TLS configurations; COPY interruption; power loss and PGDATA repair. The new checks do not reproduce Figure 8 or prove SQL-read linearizability.

Related material: [architecture brief](analysis-brief.md), [commit barrier](commit-barrier-analysis.md), [administrator workflow](admin-experience.md).

[ports]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L96-L101
[options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.h#L7-L35
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[route]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L382
[bridge]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L125-L185
[close]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457
[promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740
[fence]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[pg-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L126
[barrier]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[hook]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L187-L211
[hook-caller]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L150-L159
[acker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L212-L244
[sync-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81
[proxy-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L111-L277
[proxy-design]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L28-L40
[pg-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1502-L1567
[pg-sync-cancel]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L294-L325
[pg-prepare]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/prepare.sgml#L62-L69
[pg-cursor]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/declare.sgml#L211-L218
[pg-listen]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/listen.sgml#L45-L59
[pg-locks]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/mvcc.sgml#L1539-L1555
[client-timeout]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L1434-L1446
[session-attrs]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L2323-L2350
[tls-name]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L1746-L1766
[pg-reset]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L717-L735
[epoll-dns]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/epoll_relay.cc#L157-L175
[uring-dns]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/uring_relay.cc#L157-L175
[resolve]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/relay_util.h#L24-L42
[pg-unlogged]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/create_table.sgml#L207-L217
[wal-payload]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L68-L104
