# PostgreSQL high-availability cluster: components and architecture variants

[Русский](architecture-overview.ru.md) · [Task 2](../tasks.md#2-study-the-user-journey-in-an-existing-postgresql-ha-stack) · [Product principles](../../project-principles.md)

**Reviewed:** 2026-12-22. **Method:** static cross-check of key mechanisms against actual source code, official documentation and upstream tests. Revisions examined:

| Project | Version / selection basis | Commit |
| --- | --- | --- |
| PostgreSQL | `REL_18_7`; replication, recovery, commit and libpq files examined | [f5c41f6681c9](https://github.com/postgres/postgres/tree/f5c41f6681c910b3f69951bf6fb97c6d74605d25) |
| Patroni | Tag `v5.0.0` | [b9178e7f15ac](https://github.com/patroni/patroni/tree/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec) |
| etcd | Tag `v3.6.0` | [f5d605a93abe](https://github.com/etcd-io/etcd/tree/f5d605a93abe2fdfa13880aab0f1f3a4203628dd) |
| Odyssey | `master` snapshot; `VERSION` contains `1.7.0-rc1`, not a stable-release designation | [1c1188e082ec](https://github.com/yandex/odyssey/tree/1c1188e082ec0683ad5c1e78a136371f911df046) |
| PgBouncer | Tag `pgbouncer_1_26_2` | [b346c7d623d5](https://github.com/pgbouncer/pgbouncer/tree/b346c7d623d50fd0e681ef4b9fded0da249a2d78) |

Documentation: PostgreSQL 18, Patroni `latest` (5.0.0 on the review date), etcd 3.6 and pooler references. Where documentation and code differ, the mechanism in the pinned revision is identified below. This is not a validated combined distribution: no products were built, and no deployment or tests were run. The evidence map is in §10.

## 1. Research scope and main conclusion

**PostgreSQL, Patroni, etcd, Odyssey and PgBouncer are components from different layers that can form different configurations. All five are not mandatory together.**

Task 2 examines three connected mechanisms:

1. **Data:** who executes SQL, stores data and transfers WAL between PostgreSQL copies.
2. **Control:** who determines a node's right to operate as primary, initiates transitions and rejoins the former primary.
3. **Client access:** who finds the current primary, accepts connections and manages the backend connection pool.

The goal is to establish which components shape the user journey, then compare it with a single PostgreSQL server: normal operation, primary changes, connection and session state, transaction outcomes and application actions. We also evaluate deployment and maintenance complexity against the [product principles](../../project-principles.md).

Here, **PostgreSQL cluster** means several connected PG servers belonging to one replicated system. A single PostgreSQL server with a pooler is a valid access configuration, but does not create another data copy for failover. The component list alone does not establish availability or durability guarantees.

## 2. Responsibilities of the five components

| Component | Layer and specific function | What its presence alone does not provide |
| --- | --- | --- |
| **PostgreSQL** | Executes SQL and transactions, stores pages and generates WAL. In the physical replication considered here, the primary sends WAL and standbys receive and replay it | A complete built-in failure detector and automatic primary-selection system |
| **Patroni** | Manages local PG and participates in shared coordination through a DCS: bootstrap, roles, promotion, failover/switchover and node rejoining | A SQL proxy, connection pool or separate WAL transport |
| **etcd** | Distributed Configuration Store (DCS). Stores the control keys, state and configuration used by Patroni | PostgreSQL data replication, promotion without management software, or SQL routing |
| **Odyssey** | PostgreSQL proxy and pooler. Reuses backend connections; relevant versions select a server using configured role attributes | Replica creation, appointment of a new primary, or migration of an executing transaction to another PG |
| **PgBouncer** | PostgreSQL proxy and pooler with several modes of binding clients to backend sessions | PG role management or automatic restoration of a server session after losing PG |

Layer evidence: [PostgreSQL physical replication](https://www.postgresql.org/docs/18/warm-standby.html), [PostgreSQL built-in failover boundaries](https://www.postgresql.org/docs/18/warm-standby-failover.html), [Patroni PostgreSQL management](https://patroni.github.io/latest/faq.html#comparison-with-other-ha-solutions), [Odyssey pooling](https://pg-odyssey.tech/features/pooling.html), [PgBouncer pooling modes](https://www.pgbouncer.org/features.html).

### 2.1. Patroni: why the management component is needed

**Patroni is an external PostgreSQL HA system implemented as Python agents alongside managed PG servers.** Through a DCS, agents coordinate primary authority and manage the PG lifecycle: initialization, configuration, promotion and node rejoining. Its purpose is to automate coordinated role transitions: select an eligible standby, promote it, stop the former primary operating in that role and arrange its return as a replica. PostgreSQL performs WAL transport and recovery. [Promotion coordination](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324), [local PG management](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/postgresql/__init__.py#L1302).

### 2.2. Odyssey and PgBouncer: purpose and differences

**Both are external PostgreSQL proxies and poolers written in C:** they accept client connections, manage separate PG connections and reuse them while limiting backend connection counts.

**Odyssey is a pooler and router with configurable worker threads and role-based backend selection through TSA. PgBouncer is a pooler with a main Libevent event loop in each process and backend selection through a configured address or address list.**

The comparison applies to the revisions pinned above:

| Aspect | Odyssey | PgBouncer |
| --- | --- | --- |
| **Concurrency** | Multiple worker threads in one process with shared pools | Main connection processing uses one event loop per process; multiple instances provide access to multiple CPU cores |
| **Primary selection for new backend attachments** | TSA checks recovery role and permits suitable endpoint selection; exact semantics are in §6 | No TSA in 1.26.2; host lists do not distinguish primary from standby. The primary route is maintained separately |
| **SQL-based routing** | The examined RC revision has a separate `auto_route_ro_on_standby` mode with restrictions (§6) | No equivalent built-in SQL read/write splitting in 1.26.2 |

Evidence for these differences: [Odyssey worker pool](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/include/worker_pool.h#L29), [PgBouncer event loop](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/main.c#L868), [scaling through instances](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/doc/config.md#L1167); routing mechanisms are examined in §6. Neither pooler replaces Patroni in appointing the primary; pooling mode separately determines compatibility with PG session state (§7).

### 2.3. PG role awareness: management, discovery and routing

**Integration with a replicated cluster involves three distinct capabilities: recognizing primary/standby roles, managing role transitions and selecting a server for client connections.** Different components implement these capabilities. The table covers the revisions pinned above and their built-in mechanisms.

| Component | Distinguishes PostgreSQL primary and standby? | Manages PG role transitions? | Routes client connections to the primary? |
| --- | --- | --- | --- |
| **Patroni** | **Yes:** monitors managed PG instances, their roles and replication progress, using the DCS and peer-agent status | **Yes:** selects eligible candidates and arranges promotion, demotion and node rejoining, subject to management conditions | **Does not forward SQL:** exposes role information, including through REST; a driver or separate component maintains the client route |
| **etcd** | **No:** stores keys and metadata written by Patroni; does not itself inspect PG recovery roles or interpret them as a PostgreSQL controller | **No:** agrees on control records; Patroni makes decisions and performs actions on PG | **No:** is not a PostgreSQL proxy and does not select a server for SQL connections |
| **Odyssey** | **Yes, with configured TSA:** checks endpoint recovery roles through `pg_is_in_recovery()`, caching results | **No:** discovers a suitable existing role but does not perform promotion or demotion | **Yes, for new backend attachments with appropriate TSA:** selects a suitable endpoint; does not migrate an existing PG session to another server |
| **PgBouncer** | **No built-in role-based selection in 1.26.2:** uses a configured host or host list; address reachability does not identify primary versus standby | **No:** does not appoint the primary or reconfigure replication | **Forwards to the configured destination:** external integration or an operator maintains the route. A host list alone does not provide primary selection |

Evidence: [Patroni primary management](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324), [Patroni REST role information](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/api.py#L347), [etcd KV write processing](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144), [Odyssey recovery-role check](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1015), [PgBouncer host selection](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1702).

**Practical conclusion:** Patroni manages roles; Odyssey can select backends by role; PgBouncer serves a configured route; etcd stores coordination data. PgBouncer is also usable in front of a replicated PG cluster—routing it to the intended primary or standby must be provided separately. Calling a component “unable to work with a cluster” is therefore too broad: identify the specific missing capability.

Odyssey role checks and Patroni REST information have different foundations and limits (§6): `recovery=false` does not establish Patroni leader-lock ownership, write readiness or data freshness. The leader of etcd's own Raft cluster and the PostgreSQL primary are also distinct roles (§7).

## 3. Dependencies: required and replaceable components

| Question | Answer |
| --- | --- |
| Is PostgreSQL required? | Yes: it is the database under study; the other four products do not replace its SQL engine and data |
| Does every replicated PG cluster need Patroni? | No. Manual transitions or another management solution are possible. If Patroni is chosen, it must cover the managed PG nodes |
| Does Patroni need a DCS mechanism? | Yes, for the automatic management considered here. Removing etcd without replacing coordination is insufficient |
| Must the DCS be etcd? | No. Other supported choices include Consul, ZooKeeper and Kubernetes. The main configuration for task 2 uses etcd |
| Is a pooler required? | No. Clients can connect directly to PG; primary discovery and reconnection still need to be arranged |
| Are Odyssey and PgBouncer both required? | No. We compare them as alternative client layers; using both needs a separate rationale |

DCS choices are documented in the [Patroni installation guide](https://patroni.github.io/latest/installation.html#general-installation-for-pip). With Kubernetes as the DCS, a separate etcd cluster operated by the PostgreSQL team may be absent; coordination is still present. There is also a [separate study of Patroni's Raft DCS](../existing-solutions/postgresql/patroni-raft/README.md); do not conflate it with Patroni + etcd.

For etcd 3.6 considered here, use API v3 and Patroni's **`etcd3`** backend. The product name etcd and Patroni configuration sections `etcd`/`etcd3` are distinct; old API-v2 examples cannot be transferred automatically. DCS selection is also mandatory in code: `get_dcs()` fails initialization if no suitable backend is found. [Etcdv3 configuration](https://patroni.github.io/latest/yaml_configuration.html#etcdv3), [backend selection](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/__init__.py#L113).

## 4. Possible compositions

In this table, **PG × N** means a primary and one or more physical standbys connected through built-in PostgreSQL replication. “Automatic transition” means Patroni's mechanism, subject to configuration and availability conditions; it does not mean preserving the current client connection or guaranteeing zero data loss.

| Variant | Composition | Primary transition | Client access and purpose |
| --- | --- | --- | --- |
| **A** | One PG | No replacement server | Direct access; comparison baseline |
| **B1 / B2** | One PG + Odyssey **or** PgBouncer | No additional mechanism | Pooling in front of one database; isolates the pooler's effects |
| **C** | PG × N | Manual or another management solution | Direct access; replication itself does not select a new primary |
| **D1 / D2** | PG × N + Odyssey **or** PgBouncer | As in C | A pooler adds an access layer; appointing the primary remains a separate task |
| **E** | PG × N + Patroni + etcd | Patroni coordinated through etcd | No pooler; the client/driver or a separate addressing mechanism finds the primary |
| **F** | PG × N + Patroni + etcd + Odyssey | As in E | Pooling and suitable PG selection according to Odyssey settings |
| **G** | PG × N + Patroni + etcd + PgBouncer | As in E | Pooling; an explicitly defined mechanism supplies the route to the primary |
| **H** | PG × N + Patroni + another DCS; optional pooler | Patroni with the selected DCS | An architectural alternative to etcd, outside the main task-2 configuration |
| **I** | PG × N + Patroni + etcd + both poolers | As in E | A possible composition, e.g. different applications use different poolers; not mandatory |

This is a responsibility-based classification, not a list of tested deployments. Evidence: [PG failover](https://www.postgresql.org/docs/18/warm-standby-failover.html), [Patroni startup and client endpoint](https://patroni.github.io/latest/README.html#running-and-configuring), [Odyssey minimal single-PG setup](https://pg-odyssey.tech/quick-start.html), [PgBouncer purpose](https://www.pgbouncer.org/).

**Incomplete combinations:** PG + etcd without Patroni or another manager does not obtain automatic failover merely by including etcd. PG + Patroni without any configured DCS is not a complete automatic Patroni management configuration. One PG managed by Patroni with a DCS can be a managed system, but has no additional PG to replace the failed server.

**Both poolers:** parallel use by different applications and a sequential chain are different topologies. A chain needs a reason for each layer and separate checks of pooling modes, routing, timeouts and session state. Task 2 has not established this need; variant I is not a recommended baseline.

## 5. High-level architecture diagrams

### 5.1. One PostgreSQL server with an optional pooler: A / B

```mermaid
flowchart LR
    App["Application"] -->|"direct connection: A"| PG["One PostgreSQL server"]
    App -->|"variant B"| Pool["Odyssey OR PgBouncer"]
    Pool -->|"SQL / PostgreSQL protocol"| PG
```

The arrows show alternative paths. The pooler reuses connections to the same single database; adding it does not create a standby.

### 5.2. Patroni + etcd without a pooler: E

```mermaid
flowchart TB
    App["Application / driver"] -->|"SQL to discovered primary"| PG1
    subgraph N1["PG node 1"]
        PG1["PostgreSQL primary"]
        P1["Patroni"]
        P1 -.->|"local PG management"| PG1
    end
    subgraph N2["PG node 2"]
        PG2["PostgreSQL standby"]
        P2["Patroni"]
        P2 -.->|"local PG management"| PG2
    end
    PG1 -->|"physical WAL"| PG2
    P1 <-.->|"keys / state"| DCS["etcd: separate logical DCS cluster"]
    P2 <-.->|"keys / state"| DCS
    P1 <-.->|"REST: status / elections"| P2
```

Solid lines carry SQL or WAL; dashed lines indicate control. Patroni agents also exchange REST requests while evaluating candidates; this is not Raft-based WAL replication between agents. Roles are shown before a transition. Client-side primary discovery still needs to be selected. The DCS is drawn as one block, which does not mean one server. [Patroni peer-status retrieval](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1406).

The WAL arrow shows data direction. The standby initiates the connection: its `walreceiver` connects to upstream PG, whose `walsender` transmits the stream. Reception/storage and replay are distinct: `walreceiver` stores WAL and wakes recovery; the startup/recovery process performs replay. [PG walreceiver connection](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L282), [storage and recovery wakeup](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1071).

### 5.3. Client layer in front of a managed PG cluster: F / G

```mermaid
flowchart TB
    App["Application"] --> Pool["Odyssey OR PgBouncer"]
    Pool -->|"SQL: primary route must be configured"| PG1["PostgreSQL primary"]
    PG1 -->|"physical WAL"| PG2["PostgreSQL standby"]
    P1["Patroni on primary node"] -.->|"management"| PG1
    P2["Patroni on standby node"] -.->|"management"| PG2
    P1 <-.->|"coordination"| DCS["etcd: DCS cluster"]
    P2 <-.->|"coordination"| DCS
    P1 <-.->|"REST: status / elections"| P2
```

This is a composition diagram. It does not imply identical primary discovery in both poolers or a direct connection between either pooler and etcd. Specific mechanisms differ (§6). The diagram has no mandatory sixth component: an external load balancer may be needed by the selected access implementation, but not by every variant.

## 6. Who finds the primary and establishes access

**Appointing the primary → identifying the current primary → establishing a connection are three different actions.** Patroni and the DCS address the first; the client layer must address the other two.

| Access variant | Mechanism | Capability boundary |
| --- | --- | --- |
| **Direct access without a pooler** | For example, libpq tries multiple addresses and checks `target_session_attrs=read-write` while connecting | Verify support and settings in the actual driver. An established connection belongs to one server |
| **Odyssey** | Multiple hosts and TSA with a role filter; attach checks the cached result of `pg_is_in_recovery()` and selects another endpoint on mismatch | Selects according to observed PG recovery role; does not grant primary authority or replace Patroni coordination |
| **PgBouncer** | The pool connects to its configured destination; configuration updates, DNS or a separate load balancer can maintain the primary address | A route-update mechanism after a primary change must be explicitly selected |

Sources: [libpq server selection](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-CONNECT-TARGET-SESSION-ATTRS), [Odyssey TSA](https://pg-odyssey.tech/features/tsa.html), [Odyssey role checks](https://pg-odyssey.tech/configuration/listen.html#target_session_attrs), [PgBouncer destination updates](https://www.pgbouncer.org/faq.html#how-to-failover).

**Odyssey TSA and libpq are not identical.** In the examined Odyssey revision, `read-write` maps to `pg_is_in_recovery() = false`; cache refresh observes `endpoints_status_poll_interval` (the `endpoints_status_poll_interval_ms` field in code). This does not check `default_transaction_read_only`, SQL privileges or Patroni leader-lock ownership. Libpq's `read-write` accounts for session read-only state, including `default_transaction_read_only`. [Odyssey status refresh and checks](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1015), [libpq target checks](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-connect.c#L4381).

Ordinary TSA does not imply automatically splitting every `SELECT`/`INSERT`. **However, the Odyssey snapshot examined has a separate `auto_route_ro_on_standby` option:** query classification selects RW or prefer-standby at attach time. It requires `query_parsing_mode=full`; session pooling is rejected for a rule with the option enabled. This is a separate RC-branch mode, not a universal guarantee for all SQL or released Odyssey versions; we do not assume it in baseline F. [Query-based TSA selection](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L965), [parser-mode validation](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/rules.c#L2158), [session-pooling restriction](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/rules.c#L2230).

**PgBouncer 1.26.2 host lists and `load_balance_hosts` are confirmed in code.** `round-robin` advances the counter when selecting an address for a new attempt; `disable` keeps the current host until backend-connection establishment fails, after which the next attempt selects the next host. Retries are constrained by `server_login_retry`; this does not promise immediate traversal of every address within one call. The previously open question about host progression is now statically resolved. [Host selection](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1702), [retry pacing](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1898).

However, `parse_database()` in this version does not support `target_session_attrs`, and this connection path does not check recovery role. A reachable server unsuitable for writes can still accept a connection. A `primary,standby` list therefore does not replace primary discovery. This clarifies conflicting multi-host wording in the FAQ and reference without attributing libpq behavior to PgBouncer. [Parameter parser and unknown-parameter rejection](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/loader.c#L350), [host reference](https://www.pgbouncer.org/config.html#host), [load_balance_hosts](https://www.pgbouncer.org/config.html#load_balance_hosts).

A separate router can use Patroni REST API `/primary`, as demonstrated by the upstream HAProxy example. **In code, `/primary` uses local HA state through TTL-based `is_leader()`; it does not issue a fresh etcd-quorum request for each HTTP health check or independently establish SQL write readiness.** The paused branch and continued leadership in failsafe have separate semantics. A check that PG is running is also not a substitute for destination selection. This is a particular router integration, not a mandatory direct interaction between the pooler and Patroni. [Documented contract](https://patroni.github.io/latest/rest_api.html#health-check-endpoints), [API handler](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/api.py#L347), [local leadership expiry](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L318), [HAProxy example](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/haproxy.cfg#L20).

## 7. What Raft agrees on and which guarantees still need configuration

**With Patroni + etcd, Raft agrees on etcd data. PostgreSQL physical WAL travels between PG nodes through built-in streaming replication. In these diagrams, neither pooler nor etcd is part of its transport path.** The etcd Raft leader and PostgreSQL primary are different roles. Patroni's `etcd3` backend acquires the leader key using a conditional write with a lease; etcd replicates its KV changes through Raft. That quorum does not acknowledge PG WAL transactions. [Patroni key acquisition](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/etcd3.py#L935), [etcd writes through Raft](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144), [Patroni replication modes](https://patroni.github.io/latest/replication_modes.html).

The same product set permits different guarantees: Patroni defaults to asynchronous replication; synchronous modes change COMMIT acknowledgement and promotion eligibility. Therefore, “automatic failover” does not mean “all acknowledged transactions are guaranteed to survive”. Record `synchronous_commit`, `synchronous_standby_names`, `synchronous_mode`, `synchronous_mode_strict`, `synchronous_node_count` and candidate-selection rules separately. PG waits for replicas in `SyncRepWaitForLSN()`, not for an etcd response. [Patroni synchronous mode](https://patroni.github.io/latest/replication_modes.html#synchronous-mode), [PG commit wait](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1567).

Pooling mode is another independent axis. Session and transaction pooling bind clients to PG sessions differently, affecting application compatibility even without failover. Read/write selection also needs an explicit policy: a standby can lag, and readable does not mean current with respect to the last COMMIT. [PgBouncer pooling compatibility](https://www.pgbouncer.org/features.html#sql-feature-map-for-pooling-modes), [Odyssey pooling modes](https://pg-odyssey.tech/features/pooling.html).

Preserving the client-to-pooler connection does not by itself establish preservation of the backend session, an open transaction or certainty about a lost COMMIT response. These properties belong to the subsequent user-journey investigation; they do not follow from the component list.

There is a concrete static boundary: Odyssey has a path closing both client and backend after a read/write error on an attached backend; PgBouncer disconnects a linked client through `unlink_server()` when its active server socket is disconnected. This does not say every failover closes every client: a client not attached to the affected backend is in a different state. [Odyssey backend-error handling](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L3557), [PgBouncer linked-client disconnection](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1324).

## 8. Instance counts and component placement

**Five product names do not mean five servers.** Distinguish product type, process/service instance, logical cluster and physical failure domain.

- Replacing a failed PG needs another eligible data copy. One primary and one standby is a valid configuration; Patroni runs beside each managed PG. PG node count need not match DCS membership. [Patroni node planning](https://patroni.github.io/latest/README.html#planning-the-number-of-postgresql-nodes).
- One voting etcd member cannot tolerate its own loss; two need both; three retain quorum after losing one. This describes control-store availability, not the WAL acknowledgement count. [etcd quorum and failure tolerance](https://etcd.io/docs/v3.6/faq/#what-is-failure-tolerance).
- Colocating services reduces machine count but couples failures and resource contention. A single pooler/endpoint can also interrupt access to healthy PG servers. Client-layer placement and redundancy must be specified separately.

An architectural example for discussion: **2 PG + 2 Patroni + 3 etcd**, with no pooler or a selected pooler. These are instance counts, not a complete machine-count recommendation or a statement of write guarantees: those depend on placement, replication, transition policy and client-endpoint availability.

DCS loss also affects the client experience: with automatic management active, Patroni demotes when it cannot maintain leadership. **Demotion includes stopping PG and preparing recovery, rather than merely setting a read-only parameter on a running session.** On a DCS error, `failsafe_mode` permits an existing primary to continue if all members of the saved failsafe topology confirm it through REST; this is not an etcd majority or selection of a new primary without DCS. Paused mode is a separate case. [Failsafe documentation](https://patroni.github.io/latest/dcs_failsafe_mode.html), [DCS-error handling](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L2760), [stopping PG during demotion](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1904), [all-member confirmation](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1468).

## 9. Scope boundaries and the next stage of task 2

**Further analysis:** the [user-experience study](user-experience/README.md) contains a complete registry of the 15 nonempty subsets of the examined components, 18 concrete topologies and 36 scenario classes. It separately covers [sessions and pooling modes](user-experience/session-compatibility.md), [coverage and gaps](user-experience/coverage-matrix.md), and [comparison with single PG](user-experience/comparison.md). These are static code/contract deductions, with no cluster deployment.

**Completed here:** responsibilities, dependencies and composition variants; SQL/WAL/control diagrams; static rechecking of destination selection, role transitions, DCS and session-continuity boundaries. The composition table remains an architectural deduction from component functions, not a test result for every combination.

For subsequent comparisons, we propose fixing configurations in stages:

| Stage | Configuration | Effect isolated by the comparison |
| --- | --- | --- |
| **1. Baseline** | A — one PG without a pooler | Initial application behavior |
| **2. HA management** | E — PG × N + Patroni + etcd, no pooler | Replication, role changes and the chosen primary-discovery mechanism |
| **3. Client layer** | F and G separately | Odyssey versus PgBouncer with the same PG/Patroni/etcd configuration |
| **4. Refinements** | B1/B2, different pooling and synchronous modes | Where needed, separate pooling effects from the distributed system and compare guarantees |

Before comparisons, record versions, topology and failure domains, replication settings, pooling modes, primary selection and route updates. Then follow the [task statement](../tasks.md#2-study-the-user-journey-in-an-existing-postgresql-ha-stack) to build connection, SQL/COMMIT, failover/switchover, session-recovery and uncertain-outcome sequences. For administration, record installation, bootstrap, upgrades, diagnosis and node rejoining.

Task 2 should produce a scenario map and a table **“scenario → single PG → HA configuration → application action → PGiraffe requirement”**. For connections, cover the driver, TLS, authentication and pool waits; for sessions, cover `SET`, prepared statements, temporary tables, cursors, `LISTEN/NOTIFY` and advisory locks; for failures, cover SQLSTATE, timeouts, reconnection and safe operation retries.

**Further research boundaries:** mechanisms for these scenarios are covered in the new corpus; exact delays, transport errors, pooler-chain compatibility and every combined failure are not established statically. Remaining questions and required closure evidence are in the [coverage matrix](user-experience/coverage-matrix.md#open-questions-and-closure-evidence). This overview alone does not close them.

This studies existing systems for comparison with PGiraffe. The [constraint on built-in inter-node replication in our own architecture](../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) remains in force.

## 10. Static review evidence map

The implementation paths read and corresponding upstream checks are listed below. Reading a test establishes its intent and covered scenario; it does not mean we ran it.

| Conclusion checked | Source in the pinned revision |
| --- | --- |
| PG sends WAL, walreceiver receives it, recovery performs replay | [WAL sender](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walsender.c#L3150), [WAL receiver](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1071), [PerformWalRecovery](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1686) |
| PG synchronous behavior uses its WAL wait mechanism | [SyncRepWaitForLSN](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L148) |
| Patroni coordinates promotion and reconfigures PG to follow a new upstream | [enforce_primary_role](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324), [promote / pg_ctl](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/postgresql/__init__.py#L1392), [follow / recovery config](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/postgresql/__init__.py#L1302) |
| Rejoining a former primary depends on rewind/reinitialize capabilities | [Recovery-path selection](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L693) |
| etcd replicates its own requests and applies committed entries | [Put/Txn](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144), [Propose](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L739), [CommittedEntries](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/raft.go#L220), [applyEntryNormal](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/server.go#L1920) |
| Odyssey selects a suitable endpoint rather than appointing a leader | [TSA matching](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/tsa.c#L67), [Endpoint attach and checks](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L700) |
| Pools release backends according to transaction state and pooling mode | [Odyssey should_detach](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L1787), [PgBouncer ReadyForQuery](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/server.c#L435), [Backend release](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/server.c#L888) |

Additional upstream-test cross-checks: [Patroni DCS acquisition](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/tests/test_etcd3.py#L424), [Failsafe topology](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/tests/test_ha.py#L749), [Odyssey TSA regression configuration](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/test/pg_regress/conf/tsa#L1), [Extended-protocol auto-routing](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/test/pg_regress/tests/listen_balancer/sql/listen_auto_route_ro_ext.sql#L1), [PgBouncer host-list test](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/test/test_misc.py#L573).
