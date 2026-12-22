# Sources and evidence boundaries

[Русский](sources.ru.md) · [Registry](README.md)

**Method:** static code/contract reading as of 2026-12-22. No scenarios, tests, drivers or clusters were executed. K denotes a local code-path fact; D a documented contract; A a compositional deduction under stated conditions; O an open question. K is not a formal system-availability proof.

| Project | Ref | Commit |
| --- | --- | --- |
| postgres/postgres | `REL_18_7` | [f5c41f6681c910b3f69951bf6fb97c6d74605d25](https://github.com/postgres/postgres/tree/f5c41f6681c910b3f69951bf6fb97c6d74605d25) |
| patroni/patroni | `v5.0.0` | [b9178e7f15aca3b2d260ae6ad84adcf87aca13ec](https://github.com/patroni/patroni/tree/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec) |
| etcd-io/etcd | `v3.6.0` | [f5d605a93abe2fdfa13880aab0f1f3a4203628dd](https://github.com/etcd-io/etcd/tree/f5d605a93abe2fdfa13880aab0f1f3a4203628dd) |
| yandex/odyssey | `master; VERSION=1.7.0-rc1` | [1c1188e082ec0683ad5c1e78a136371f911df046](https://github.com/yandex/odyssey/tree/1c1188e082ec0683ad5c1e78a136371f911df046) |
| pgbouncer/pgbouncer | `pgbouncer_1_26_2` | [b346c7d623d50fd0e681ef4b9fded0da249a2d78](https://github.com/pgbouncer/pgbouncer/tree/b346c7d623d50fd0e681ef4b9fded0da249a2d78) |
| hashicorp/consul | `v1.22.0` | [7926532a57aad0a4286a78e0afecf2c11402240c](https://github.com/hashicorp/consul/tree/7926532a57aad0a4286a78e0afecf2c11402240c) |

Consul concretizes variant H. Its session/KV server endpoints and the Patroni adapter were examined; the combined installation was not tested. Scope covers the listed paths/scenarios, not every product API.

<a id="pg-connect"></a>

## PG-CONNECT

**K:** Host selection and read-write admission during connection establishment. [src/interfaces/libpq/fe-connect.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-connect.c#L2958)

<a id="pg-reset"></a>

## PG-RESET

**K:** PQreset closes the old connection and creates a new one; it does not migrate the server session. [src/interfaces/libpq/fe-connect.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-connect.c#L5321)

<a id="pg-commit"></a>

## PG-COMMIT

**K:** Synchronous-replica waiting follows local commitment; transport loss does not establish rollback. [src/backend/access/transam/xact.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1567)

<a id="pg-sync"></a>

## PG-SYNC

**K:** Cancelling synchronous replication waiting does not undo local commit; a warning differs from SQL ERROR. [src/backend/replication/syncrep.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L289)

<a id="pg-wal"></a>

## PG-WAL

**K:** Native physical WAL reception; replay can trail receipt. [src/backend/replication/walreceiver.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L159)

<a id="pg-promote"></a>

## PG-PROMOTE

**K:** Promotion initiates standby recovery exit; it does not migrate a client session. [src/backend/access/transam/xlogrecovery.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L4503)

<a id="pg-snapshot"></a>

## PG-SNAPSHOT

**K:** Snapshot lifetime depends on isolation: transaction-snapshot mode retains the first snapshot; READ COMMITTED obtains a fresh snapshot for a new query. Replay does not refresh an already-held snapshot. [src/backend/utils/time/snapmgr.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L271)

<a id="pg-error"></a>

## PG-ERROR

**K:** A SQL error in an explicit transaction requires leaving aborted state; PG handles server timeouts. [src/backend/tcop/postgres.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1134)

<a id="pg-cancel"></a>

## PG-CANCEL

**K:** Cancel uses a separate connection; delivery does not determine the original operation outcome. [src/interfaces/libpq/fe-cancel.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-cancel.c#L68)

<a id="pg-result"></a>

## PG-RESULT

**K:** Server SQLSTATE is read from PGresult; local transport errors need not contain one. [src/interfaces/libpq/fe-exec.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-exec.c#L3497)

<a id="pg-codes"></a>

## PG-CODES

**K:** Error names and codes come from errcodes.txt, not guesses from exception wording. [src/backend/utils/errcodes.txt](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/errcodes.txt#L257)

<a id="pg-listen"></a>

## PG-LISTEN

**K:** LISTEN registration belongs to a PG session; notifications are not a recoverable client queue. [src/backend/commands/async.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/async.c#L737)

<a id="pg-lock"></a>

## PG-LOCK

**K:** Session and transaction advisory locks have different lifetimes. [src/backend/utils/adt/lockfuncs.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/adt/lockfuncs.c#L632)

<a id="pg-cursor"></a>

## PG-CURSOR

**K:** A cursor/portal belongs to a backend; WITH HOLD does not make it migratable. [src/backend/commands/portalcmds.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/portalcmds.c#L45)

<a id="pb-auth"></a>

## PB-AUTH

**K:** The pooler authenticates the frontend itself; this is not an end-to-end PG session. [src/client.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/client.c#L444)

<a id="pb-tls"></a>

## PB-TLS

**D:** Client TLS and backend TLS have independent settings/checks; TLS terminates at the pooler. [doc/config.md](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/doc/config.md#L894)

<a id="od-auth"></a>

## OD-AUTH

**K:** An Odyssey rule selects frontend authentication; the storage connection is configured separately. [sources/rules.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/rules.c#L2344)

<a id="pat-dcs"></a>

## PAT-DCS

**K:** Without a suitable DCS configuration Patroni does not form an operational HA configuration. [patroni/dcs/__init__.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/__init__.py#L113)

<a id="pat-raft-dcs"></a>

## PAT-RAFT-DCS

**K:** Patroni has a Raft DCS adapter: no external etcd does not imply no DCS at all. This backend is not selected for detailed dossiers. [patroni/dcs/raft.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/raft.py#L345)

<a id="pat-raft-status"></a>

## PAT-RAFT-STATUS

**D:** Pinned documentation marks the embedded Raft DCS deprecated. Dossiers H use Consul as the selected alternative DCS; this is a scope choice, not a claim that Raft DCS is impossible. [docs/yaml_configuration.rst](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/docs/yaml_configuration.rst#L207)

<a id="pat-role"></a>

## PAT-ROLE

**K:** Promotion follows coordination and candidate checks; it does not migrate SQL sessions. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324)

<a id="pat-candidate"></a>

## PAT-CANDIDATE

**K:** Candidate eligibility depends on lag, timeline and peer status; a lag threshold against the last published position does not establish an absolute RPO. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1530)

<a id="pat-switch"></a>

## PAT-SWITCH

**K:** Planned switching invokes demote(graceful); mode_control maps it to fast stop with checkpoint, not waiting for all user transactions to finish. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L2082)

<a id="pat-peer"></a>

## PAT-PEER

**K:** Elections use peer Patroni REST status; DCS reachability does not replace these links. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1406)

<a id="pat-demo"></a>

## PAT-DEMO

**K:** Demotion stops PG and arranges following the new history; active connections are not preserved. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1904)

<a id="pat-failsafe"></a>

## PAT-FAILSAFE

**K:** Failsafe continues existing leadership only with confirmation from all members of the saved topology. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1468)

<a id="pat-dcserror"></a>

## PAT-DCSError

**K:** DCS errors affect write availability; paused/failsafe have separate branches. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L2760)

<a id="pat-rejoin"></a>

## PAT-REJOIN

**K:** Former-primary rejoin depends on rewind/reinitialize and configuration; ordinary restart does not merge histories. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L693)

<a id="pat-etcd"></a>

## PAT-ETCD

**K:** Primary authority is coordinated through a conditional leader-key write with a lease. [patroni/dcs/etcd3.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/etcd3.py#L935)

<a id="pat-consul"></a>

## PAT-CONSUL

**K:** Consul sessions use behavior=delete and lock_delay=0.001; this is not the standard 15s lock delay. [patroni/dcs/consul.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/consul.py#L342)

<a id="pat-consul-lock"></a>

## PAT-CONSUL-LOCK

**K:** The Consul backend uses acquire=session for the leader key; it does not automatically manage SQL routing. [patroni/dcs/consul.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/consul.py#L596)

<a id="pat-api"></a>

## PAT-API

**K:** /primary uses local HA state; HTTP 200 is not a fresh quorum or SQL-readiness proof. [patroni/api.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/api.py#L354)

<a id="etcd-kv"></a>

## ETCD-KV

**K:** Raft agrees on etcd data, not PostgreSQL WAL. [server/etcdserver/v3_server.go](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144)

<a id="consul-kv"></a>

## CONSUL-KV

**K:** Consul sends KV/lock changes through its own Raft; this is control history. [agent/consul/kvs_endpoint.go](https://github.com/hashicorp/consul/blob/7926532a57aad0a4286a78e0afecf2c11402240c/agent/consul/kvs_endpoint.go#L103)

<a id="consul-session"></a>

## CONSUL-SESSION

**K:** Consul session changes are agreed by the server system; timing depends on detection and session expiry. [agent/consul/session_endpoint.go](https://github.com/hashicorp/consul/blob/7926532a57aad0a4286a78e0afecf2c11402240c/agent/consul/session_endpoint.go#L50)

<a id="od-tsa"></a>

## OD-TSA

**K:** TSA uses cached pg_is_in_recovery results; on mismatch attach tries another endpoint. [sources/backend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1043)

<a id="od-attach"></a>

## OD-ATTACH

**K:** Client backend binding goes through attach/connect/startup/deploy; pool timeout bounds queue waiting. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L584)

<a id="od-detach"></a>

## OD-DETACH

**K:** Detach depends on pooling mode and transaction state; transaction pooling differs from session pooling. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L1798)

<a id="od-guc"></a>

## OD-GUC

**K:** maintain_params restores tracked parameters at attach, not arbitrary backend state. [sources/deploy.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/deploy.c#L36)

<a id="od-vars"></a>

## OD-VARS

**K:** Tracked parameters form a finite set; an enum alone does not establish arbitrary SET ROLE handling. [sources/include/kiwi/var.h](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/include/kiwi/var.h#L22)

<a id="od-prep"></a>

## OD-PREP

**K:** Protocol prepared statements/portals have separate caches; DISCARD invalidates them. [sources/xplan.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/xplan.c#L1765)

<a id="od-prep-sql"></a>

## OD-PREP-SQL

**K:** Virtual processing of internal prepared names does not virtualize arbitrary SQL PREPARE. [sources/virtual.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/virtual.c#L658)

<a id="od-listen"></a>

## OD-LISTEN

**K:** pool_pin_on_listen enables separate backend retention handling after LISTEN. [sources/stream.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/stream.c#L305)

<a id="od-fail"></a>

## OD-FAIL

**K:** An attached-backend read/write error has a path closing both client and backend. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L3557)

<a id="od-cancel"></a>

## OD-CANCEL

**K:** Cancel is forwarded to the particular backend and remains best effort, not a rollback acknowledgement. [sources/backend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1118)

<a id="od-route"></a>

## OD-ROUTE

**K:** Automatic SELECT routing is a separate RC-snapshot option, not ordinary TSA behavior. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L965)

<a id="od-config"></a>

## OD-CONFIG

**K:** Backend connect timeout and client/pool waits are different timers. [sources/config.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/config.c#L106)

<a id="pb-host"></a>

## PB-HOST

**K:** Host lists govern new connection attempts; no primary-role check occurs here. [src/objects.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1691)

<a id="pb-retry"></a>

## PB-RETRY

**K:** server_login_retry paces retries following establishment failure. [src/objects.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1877)

<a id="pb-pool"></a>

## PB-POOL

**K:** ReadyForQuery and pooling mode determine backend release eligibility. [src/server.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/server.c#L155)

<a id="pb-guc"></a>

## PB-GUC

**K:** 1.26.2 tracks search_path and default_transaction_read_only among others; PG must report them. [src/varcache.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/varcache.c#L96)

<a id="pb-prep"></a>

## PB-PREP

**K:** Protocol Parse/Bind have name virtualization and re-prepare; SQL PREPARE is distinct. [src/prepare.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/prepare.c#L310)

<a id="pb-fail"></a>

## PB-FAIL

**K:** Disconnecting an active backend disconnects its linked client. [src/objects.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1324)

<a id="pb-error"></a>

## PB-ERROR

**K:** Some PgBouncer errors default to 08P01; that does not establish a client SQL error. [src/proto.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/proto.c#L260)

<a id="pb-timeout"></a>

## PB-TIMEOUT

**K:** query_wait_timeout expiry disconnects a waiting client; queue timeout differs from server statement timeout. [src/janitor.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/janitor.c#L349)

<a id="pb-reload"></a>

## PB-RELOAD

**K:** Host changes on reload mark backend connections for closure; existing sessions are not migrated. [src/loader.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/loader.c#L419)

<a id="pb-fast"></a>

## PB-FAST

**K:** server_fast_close affects session pooling: old destinations close sooner, disconnecting clients. [src/janitor.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/janitor.c#L509)

<a id="pb-cancel"></a>

## PB-CANCEL

**K:** Upstream tests describe cancel forwarding; the test was read, not executed. [test/test_cancel.py](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/test/test_cancel.py#L8)

<a id="pb-restart"></a>

## PB-RESTART

**K:** WAIT_FOR_CLIENTS is a separate shutdown mode, not client-session migration to another process. [src/admin.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/admin.c#L953)

<a id="od-restart"></a>

## OD-RESTART

**K:** Online-restart connection dropping is enabled by default in this RC; graceful does not mean every client is preserved. [sources/config.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/config.c#L55)

## Documentation cross-checks

- [libpq connection/reset](https://www.postgresql.org/docs/18/libpq-connect.html)
- [libpq status](https://www.postgresql.org/docs/18/libpq-status.html)
- [libpq cancel](https://www.postgresql.org/docs/18/libpq-cancel.html)
- [PG session defaults](https://www.postgresql.org/docs/18/runtime-config-client.html)
- [LISTEN](https://www.postgresql.org/docs/18/sql-listen.html)
- [PG failover](https://www.postgresql.org/docs/18/warm-standby-failover.html)
- [Patroni replication modes](https://patroni.github.io/latest/replication_modes.html)
- [Patroni failsafe](https://patroni.github.io/latest/dcs_failsafe_mode.html)
- [PgBouncer features](https://www.pgbouncer.org/features.html)
- [PgBouncer configuration](https://www.pgbouncer.org/config.html)
- [PgBouncer administration](https://www.pgbouncer.org/usage.html)
- [Odyssey rules](https://pg-odyssey.tech/configuration/rules.html)
- [Odyssey pooling](https://pg-odyssey.tech/features/pooling.html)
- [Consul sessions](https://developer.hashicorp.com/consul/docs/automate/session)
- [Consul session API](https://developer.hashicorp.com/consul/api-docs/session)

Pooler documentation contains simplifications: a blanket transaction-pooling SET prohibition misses newer tracked GUCs; two advertised Odyssey pooling modes do not exhaust this RC parser. Disputed findings are tied to code/settings; RC behavior is not generalized to stable releases.
