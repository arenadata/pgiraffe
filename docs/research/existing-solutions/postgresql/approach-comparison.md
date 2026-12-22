# PostgreSQL replication: nine approaches

English | [Русский](approach-comparison.ru.md) | [Method](comparison-methodology.md) | [8. Setup and migration](#8-setup-and-migration) | [Topology diagrams](#appendix-topology-and-channels)

**Three of nine systems use agreement to select the database WAL history.** Four use native physical replication with separate promotion rules. Two extensions do not replicate ordinary tables. These groups describe mechanisms, not reliability scores.

| [Question](analysis-questions.md) | Main distinction |
|---|---|
| [1. Commit and replay](#1-commit-and-replay) | A remote wait can delay a reply without stopping redo. |
| [2. Client failover](#2-client-failover) | A stable address simplifies reconnection. It does not preserve a session. |
| [3. Initial state](#3-initial-state) | A database backup and a voter snapshot can require separate transfers. |
| [4. Membership](#4-membership) | Changing responders, voters and promotion candidates has different effects. |
| [5. Transport](#5-transport) | Source checks show five main native wait paths and one optional second wait. BiHA documents settings and feedback. |
| [6. Log contents](#6-log-contents) | WAL bytes, positions, control commands and application operations need different recovery procedures. |
| [Maintenance](#7-maintenance) | A stock server can still require external services, storage and coordinated updates. |

Count each dossier once per property. Modes can overlap. Counts describe this sample only. Mechanisms refer to dossier source checks unless marked **docs** (documentation) or **test** (saved result). Comparisons are interpretations. BiHA evidence is vendor documentation throughout. Linked names identify `architecture-analysis.md` and line ranges unless indicated. Dirac **D** references use `git show d555370925fd25ab600b719222c4be891769a09e:docs/research/existing-solutions/postgresql/dirac-pg-raft/<file>`.

## 1. Commit and replay

Receipt advances a local head. Commitment selects a prefix. Apply changes local state. Neither an index nor an LSN alone identifies a safe replacement writer.

| Approach | What stops, and what can still advance |
|---|---|
| Separate remote confirmation, 4/9 | [PostgreSQL:7–20][pg], [Patroni:9–19][pa] and [pg_auto_failover:18–28][af] can wait after local commit without limiting redo by consensus. [BiHA:9–21][bi] documents a COMMIT wait. No consensus redo limit is established for BiHA. A new primary can lack the old suffix. Isolate the old writer and repair divergent files before reuse. |
| WAL agreement, 3/9 | **Dirac** commits ledger operations before materializing WAL for local standby delivery. `fsync` also holds flush; `sync_rep` permits earlier local completion. Neither proves repair of every dirty page. [Barrier:72–80](dirac-pg-raft/commit-barrier-analysis.md), D `source-verification.md:63–75`. |
| Same group | [Neon:100–120][ne] counts durable complete records past the term-start check. Ordinary readers stop at locally known commitment capped by flush. Recovery can read farther. Page ingestion and persistence follow separately. |
| Same group | [PolarDB:88–106][po] checks follower WAL flush before normal descriptor acceptance. Agreement gates synchronous `XLogFlush` and streaming recovery reads. Truncating a log cannot undo arbitrary page writes. [Vote metadata:21–25][po] lacks a demonstrated durable sync. |
| Other state, 2/9 | [pgElephant:115–132][el] hands committed operations to a queue. Its Go apply index can precede the C effect. [Sawada:101–115][sa] can return success without processing entries. Neither gates PostgreSQL redo. |

**Test:** With `ANY 2 (b,c)` and only B present, B replayed a row before a fresh query on A saw it. Cancellation released A. Another unanswered commit survived local restart. This is stronger evidence about wait behavior than about promotion: the test had no election. [PostgreSQL experiments:9–11](postgresql-synchronous-replication/experiments.md).

**Sources:** [PostgreSQL §1][pg], [BiHA study:5–8](../biha.md), [Neon study:30–50](../neon.md), [PolarDB study:68–102](../polardb.md), row references and [wait modes](#5-transport).

## 2. Client failover

| Discovery | Work after a change |
|---|---|
| Product routing, 3/9 | Dirac selects one serving leader. Hosted [Neon:124–130][ne] routes by endpoint ID (docs). Optional [BiHA:25–31][bi] `proxima` waits for `LEADER_RW`. Reconnect through the router. Operators must also maintain the route. |
| Explicit multi-host examples, 4/9 | [PostgreSQL:24–30][pg] and [pg_auto_failover:9–13](pg-auto-failover/user-experience.md) document writable-host selection. [PolarDB:110–116][po] implements it in libpq. [BiHA:9–13](biha/user-experience.md) lists `proxima` P2L ports instead. This is the one overlap with product routing. Refresh the list. A read-write default cannot establish authority. |
| External routing | [Patroni:23–29][pa] exposes `/primary` or `/read-write` for a router. `/leader` can include a standby leader. Check shutdown or fencing separately. |
| Extension elections | [pgElephant:136–142][el] clients map a leader ID to a host. Local reads may lag. [Sawada:117–123][sa] provides no SQL failover endpoint. Neither election moves the SQL session. |

These are example paths, not exclusive driver capabilities. Dirac's [selection rule](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L86-L100) rejects ambiguous reports:

```cpp
    if (serving != 1)
      primary.reset();
```

The [change handler](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457) delegates to the relay or closes old primary bridges. **Test:** Three real nodes, hooks, `fsync`, both ledger sync flags, epoll and libpq 18.7. Controlled handover broke idle, active and open-transaction sessions. Three acknowledged rows survived. The uncommitted insert, prepared statements and subscriptions did not. TLS reconnection passed separately. No lost COMMIT reply or partition was injected.

The [upstream echo test](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L234-L257) keeps a fixed-node connection and cuts the old primary route. Its [three engines](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L266-L278) do not extend SQL test coverage. Periodic status cannot establish read freshness during a partition.

**Application rule:** Start a new session, restore settings, prepare statements and subscribe again. If a COMMIT reply is missing, check a durable operation ID before retry. A blind retry can duplicate work. No dossier verifies transparent transaction continuation or general outcome lookup (0/9).

**No verified example (0/9):** Moving a floating IP between hosts could preserve the destination address. It requires exclusive ownership and network convergence. Neither proxy routing nor an endpoint name demonstrates IP transfer. [HighGo inventory:259–263](README.md#21-highgo-ha--highgo) is an outside lead only. The VIP and Raft descriptions have no verified common version.

**Sources:** D `source-verification.md:144–148`, `experiments/user-experience/README.md:5–35`, [lifecycle:11–27](dirac-pg-raft/experiments/lifecycle/README.md), client sections above and [authority changes](#4-membership).

## 3. Initial state

| Copy and continuation | Failure boundary |
|---|---|
| Physical database backup, 6/9 | [PostgreSQL:32–38][pg], [Patroni:31–44][pa], [pg_auto_failover:42–48][af] and [BiHA:33–41][bi] support a physical copy followed by WAL from checkpoint redo. A slot retains future WAL but cannot fill a prior gap. Patroni's DCS dump is separate. |
| Same six: Dirac | Restore from the shared backup store. Check coverage of the backup end segment. Retry a newer copy on `EAGAIN`. `InstallSnapshot` supplies ledger state, not `PGDATA`. **Test:** 100000 rows after restore; a wiped member recovered under its old ID. Interrupted copy and foreign history remain open. |
| Same six: [PolarDB:118–126][po] | Copy physical files and consensus files, then use local checkpoint WAL. Compatibility across term or timeline changes remains unproved. |
| [Neon:132–140][ne], 1/9 | Select or synchronize history before requesting a page-server backup at an LSN. Ingest and garbage collection limit availability. A new voter separately pulls a retained timeline from a donor. |
| Extensions, 2/9 | [pgElephant:144–152][el] `835bf392` restores an indexed KV image before later entries. `bc816afe` lacks that image after compaction. [Sawada:125–131][sa] starts from local tables without a catch-up loop. Neither copies user tables. |

Neon also calls its transfer a base backup. Counting both kinds gives **7/9**. A completed copy does not confer [voting rights](#4-membership).

**Sources:** D `architecture-analysis.md:56–69`, [lifecycle:12–14](dirac-pg-raft/experiments/lifecycle/README.md), [Neon study:74–84](../neon.md) and §3 of the linked dossiers.

## 4. Membership

| Change | Quorum and interruption |
|---|---|
| Joint majorities, 1/9 | [Neon:142–150][ne] persists a joint generation. Votes and WAL need both majorities. The controller checks a new majority against old term/flush progress before finalizing. An outgoing minority can be down. A failed incoming pull can stall progress. Before final persistence, abort can restore the old set at a higher generation. After persistence, retry notifications instead. Compute is not a voter. |
| Other live voter paths, 4/9 | [PolarDB:128–136][po] first adds a learner. Descriptor lag controls promotion. A committed configuration changes one set. Removing one failed voter from three leaves both survivors necessary. Transfer leadership first. Check pending entries after timeout. |
| Same four | [pgElephant:154–162][el] uses the old majority for a single change. Apply changes the set. Adding voter four raises quorum from two to three before KV catch-up. Two voters cannot remove one unavailable peer. Leader removal can stall proposals. |
| Same four | [Patroni:46–56][pa] with PySyncObj 0.3.8 changes the leader's local set before append. Followers change on receipt and revert replaced changes. The leader rejects self-removal. This concerns DCS peers only. |
| Same four | [BiHA:43–51][bi] permits nonvoting admission and later voting. Switch leaders before removing the current leader. Verify that the target has stopped and has no children. Unreachability does not prove shutdown. Review election, write and sync thresholds separately. Internal transition order is unknown. |
| No consensus voters, 2/9 | [PostgreSQL:40–48][pg] reloads responders. [pg_auto_failover:50–58][af] changes registration and settings separately. Forced deletion does not stop a lost keeper's server. |
| No coordinated online change, 2/9 | Dirac fixes IDs by array position. Stopping one of three still requires two votes. `needs_backup` blocks candidacy but permits voting and replication. Restarting with edited lists has no agreed transition. [Sawada:133–139][sa] has local peer edits that can leave different majorities. |

**Failure example (inference):** With `ANY 1 (b,c)`, A can acknowledge after B flushes. If A fails, promoting C without recovering B's suffix can lose that write. This is the [PostgreSQL:46][pg] case. Neon has the clearest source evidence for intersecting configurations. The price is dependence on both majorities during transition. This comparison does not establish recovery time.

**Sources:** D `architecture-analysis.md:44–52`, [Neon study:64–72](../neon.md), [PolarDB study:114–120](../polardb.md), §4 above and [initial state](#3-initial-state).

## 5. Transport

| Inter-node path | Normal reply condition |
|---|---|
| Native physical stream, 4/9 | [PostgreSQL:50–68][pg] **docs:** `off` and `local` omit remote waits. `remote_write`, `on` and `remote_apply` request write, flush and redo respectively with eligible responders. `FIRST` selects by priority, `ANY` by count. |
| Same four | [Patroni:58–70][pa] supports asynchronous, priority and quorum modes. Strict mode can block instead of accepting local-only writes. [BiHA:53–67][bi] defaults to asynchronous. `ANY k MIN 0` can relax to zero. [pg_auto_failover:60–75][af] can emit `ANY 1` even for count zero. Inspect the active setting. |
| Custom inter-node WAL, 2/9 | [Dirac barrier:97–109](dirac-pg-raft/commit-barrier-analysis.md) feeds a native receiver locally. Peer ACK reports the matching index. Commit requires a majority and the current-term rule. Disk durability assumes `leader_sync` and `follower_sync` are both true. Both default to false (D `architecture-analysis.md:26`). `fsync` waits on apply. With `sync_rep`, FUSE uses native `SyncAcker` feedback; hooks use a custom wait. Feedback does not measure redo. |
| Same two | [Neon:152–164][ne] pushes WAL with custom COPY framing. Synthetic write and flush both report quorum. With `no_sync`, a majority no longer implies durable storage. Apply reports minimum shard disk consistency. Read replicas use physical receive. Direct page-server test mode omits voters. |
| Two parallel streams, 1/9 | [PolarDB:138–149][po] modifies physical transport and sends descriptors separately. Forced synchronization can require more than a majority. DMA waits inside flush. Disabling DMA removes this wait. Native SyncRep can add another wait. SQL `off` can defer agreement. DMA use of the separate library option `consensusAsync_` is unverified. **Docs:** a logger stores WAL without redo. |
| Extension RPCs, 2/9 | [pgElephant:164–170][el] sends peer messages after persistence. `kv_put=true` means queue admission at `bc816afe` and local C completion at `835bf392`. [Sawada:141–150][sa] sends votes and empty heartbeats over libpq. Neither uses native SyncRep for its operations. |

Source checks show native waits as a main option in **5/9**: PostgreSQL, Patroni, pg_auto_failover, Dirac and Neon. Including PolarDB's optional second wait gives **6/9**. Separately, [BiHA:65][bi] documents PostgreSQL settings and feedback (1/9). Its patched wait calls and cancellation behavior remain unknown.

**Sources:** §5 above, D `source-verification.md:63–75`, [PolarDB:104][po] and [commit boundaries](#1-commit-and-replay).

## 6. Log contents

| Unit | Producer and effect |
|---|---|
| WAL ranges, 2/9 | Dirac records a command with optional segment bytes under an index and term. Apply materializes WAL. [Neon:166–172][ne] sends term-qualified byte ranges without a separate Raft index. Page ingestion follows. Ranges can split records. |
| Position, 1/9 | [PolarDB:151–159][po] converts flushed progress into a timeline/end-LSN descriptor. One position can cover many records. Apply publishes a bound for separate redo. |
| Separate control, 4/9 | [Patroni:74–88][pa] applies conditional key operations. [BiHA:69–75][bi] does not disclose the election log format. [pg_auto_failover:77–83][af] updates monitor rows. [PostgreSQL:70–76][pg] has no Raft log. Only Patroni demonstrates a Raft control command in this group. |
| Extension state, 2/9 | [pgElephant:172–178][el] proposes one JSON put/delete for local KV apply. [Sawada:152–170][sa] intends one supplied text message. The disabled proposal path does not establish text execution. |

**No verified example (0/9):** general SQL transaction replay, logical row operations or page images as the consensus unit. SQL RPCs and page storage do not establish those mechanisms.

**Sources:** D `architecture-analysis.md:20–32`, §6 above and [transport](#5-transport).

## 7. Maintenance

**Five of nine** use stock PostgreSQL exclusively in the reviewed paths. **Three** require modified servers. **One** offers both. Counts below describe roles, not operating-system process totals. The last column estimates work unless marked **docs**. No comparable staff-hour, downtime or full fork-size measurements are available.

| System and core delta | Additional components | Upgrade and operator work |
|---|---|---|
| [PostgreSQL:5–11](postgresql-synchronous-replication/project-overview.md), none | No extra service required for streaming | Check responder policy, WAL retention and external promotion procedures. |
| [Patroni:5–13](patroni-raft/project-overview.md), none | Python manager, PySyncObj journal and dump, optional controller | Check dependency version and restore both histories. **Docs:** the Raft DCS backend is deprecated. |
| [pg_auto_failover:5–9](pg-auto-failover/project-overview.md), none | One monitor PG with extension, one keeper per data host | [Docs:24–32](pg-auto-failover/admin-experience.md): update hosts, restart monitor for extension update, verify keeper states. |
| [Sawada:7–15](masahiko-sawada-pg-raft/project-overview.md), none | PGXS C worker and libpq | Rebuild and check local election tables. No complete [recovery path](#3-initial-state). |
| [pgElephant:7–13](pgelephant-pgraft/project-overview.md), none | C worker, Go shared library, embedded etcd Raft, no etcd server | Match binaries and verify snapshot format, KV image and voters across versions. |
| [BiHA:5–9](biha/project-overview.md), vendor patches, size unknown | Preloaded extension and worker | [Docs:18–22](biha/admin-experience.md): for 18.6 update follower, switch, update others, switch back and update extension. Replace plain referee. |
| [Neon study:113–130](../neon.md), startup and feedback changes | [Local example:5–11](neon-safekeepers/admin-experience.md): compute, page server, safekeeper and broker. Three voters for one failure. Controller for changes. | Coordinate fork, extension, WAL protocol and storage versions. Hosted users delegate this work. |
| [PolarDB study:31–40](../polardb.md), commit, recovery and process changes | DMA child with C++ engine per participating server, optional loggers | Match server and DMA builds. Check both ports, backup files and persistence after restart. |
| Dirac, stock FUSE or [PG18.7 hooks patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L1-L223) | One node daemon per server, proxy, shared backup store, mount or preload | Patch only: `git apply --stat` gives 5 files, +109/−2 lines. Check mount permissions or port hooks and rebuild. No verified rolling upgrade. |

The stock-server paths avoid core patch maintenance. They still require [failure handling](#2-client-failover). A small patch does not measure the effort to validate flush ordering, restart or compatibility.

**Sources:** D `admin-experience.md:7–32,150–162`, deployment and upgrade references above, [PolarDB:9–13](polardb-x-paxos/project-overview.md).

[pg]: postgresql-synchronous-replication/architecture-analysis.md
[pa]: patroni-raft/architecture-analysis.md
[af]: pg-auto-failover/architecture-analysis.md
[bi]: biha/architecture-analysis.md
[ne]: neon-safekeepers/architecture-analysis.md
[po]: polardb-x-paxos/architecture-analysis.md
[el]: pgelephant-pgraft/architecture-analysis.md
[sa]: masahiko-sawada-pg-raft/architecture-analysis.md

## 8. Setup and migration

**A** starts with bare hosts. **B** starts with one populated stock PostgreSQL server. The first decision is whether the current writer can keep its files. The second is how the client can verify a row outside that writer.

- Keep the primary: [PostgreSQL](#81-postgresql), [Patroni](#82-patroni), [pg_auto_failover](#83-pg_auto_failover).
- Convert to Enterprise first: [BiHA](#84-biha). Separate targets: [Dirac](#85-dirac), [Neon](#86-neon), [PolarDB](#87-polardb). Of these three, only hosted Neon has a vendor import procedure here.
- No ordinary table replication: [pgElephant](#88-pgelephant), [Sawada](#89-sawada). [ShardPG](#810-shardpg) is a separate case for §8 only. It does not change the nine-system sample in §§1–7.

**Evidence, 2026-12-22.** Local dossiers: `96e85f2`. The Dirac client results were already in `d555370`. Revision `650b837` adds ShardPG and revises Neon and PolarDB. Links below identify those changes. The steps combine documented commands and checked source with example values. Only **test** denotes a saved observation. No full migration or outage duration was measured here. Where no OS release or package match is confirmed, check it before deployment.

**Common steps (inference).** The operator sets hostnames, ports, paths and shell variables before each command. Use empty paths for fresh instances. Check for package-created services before binding ports. Use persistent storage, free ports, DNS, access rules and matching libraries. Allow room for each copy and retained WAL. Run database commands as the service owner. Give the client matching `psql` and a test role with a writable schema `probe` in `postgres`. On fresh Ubuntu hosts use [PGDG](https://www.postgresql.org/download/linux/ubuntu/) where indicated:

```sh
sudo apt install -y postgresql-common
sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh
sudo apt update
```

**B preflight and return (inference).** First check eligibility. Before changes, save configuration and restore an independent backup on an isolated host. Compare extensions, tablespaces, locales, schema, owners, grants, counts, sequence values and application queries. Repeat against the final source state and test the new row before cutover. For offline copies stop writes and DDL, drain transactions and keep the source isolated through validation. Switch the application connection, reconnect and resume writes only after the checks pass. Before business writes, isolate the target to return to the intact source. After new writes, preserve and reconcile them first. For adoption, keep one service owner. Before promotion, confirm that the old primary cannot accept writes. Keep it isolated until history checks and repair or rebuild are complete.

**Row check (inference).** Connect to the writer with `psql -X -v ON_ERROR_STOP=1 "$DSN"`. Create the table once. Replace `run-001` with a fresh ID on every run. Require a successful commit without a replication warning and one matching row. Check an uncertain result by ID before retrying.

```sql
CREATE TABLE probe.proof(id text PRIMARY KEY);
BEGIN;
SET LOCAL synchronous_commit=on;
INSERT INTO probe.proof VALUES ('run-001');
COMMIT;
SELECT id FROM probe.proof WHERE id='run-001';
```

For native streaming, sample the writer after commit as operator:

```sql
SELECT pg_current_wal_flush_lsn();
SELECT application_name,state,sync_state,flush_lsn,replay_lsn FROM pg_stat_replication;
```

Client: connect directly with `psql -h "$REPLICA" -p "$PORT" -U "$ROLE" -d postgres`. For physical standbys check `SELECT pg_is_in_recovery(), pg_last_wal_replay_lsn();`. Expect `true` and replay through the sample on the same history for native streaming. Repeat the final row query in a fresh snapshot on each readable copy. Set a time limit and report lag separately. One flush ACK does not prove both replays. The later sample can include other writes. For other modes use the signals below.

**Sources:** [psql](https://www.postgresql.org/docs/18/app-psql.html), [libpq](https://www.postgresql.org/docs/18/libpq-connect.html), [statistics](https://www.postgresql.org/docs/18/monitoring-stats.html), [LSN](https://www.postgresql.org/docs/18/functions-admin.html), [BiHA:5–8](../biha.md), [Neon:5–7](../neon.md), [PolarDB:5–7](../polardb.md).

### 8.1. PostgreSQL

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | Use PGDG on three compatible Ubuntu hosts in separate zones and on the client. Servers: `sudo apt install postgresql-18`. Client: `sudo apt install postgresql-client-18`. Match architecture and `postgres --version` in `/usr/lib/postgresql/18/bin`. | **docs**. [18.x](https://www.postgresql.org/docs/18/warm-standby.html), [18.0:5–11](postgresql-synchronous-replication/project-overview.md). |
| A2 | On each host set `D=/var/lib/postgresql/18/probe`. Only on a: `initdb -D "$D" --auth-local=peer --auth-host=scram-sha-256`. In `postgresql.conf` set `port=55432`, reachable `listen_addresses`, `wal_level=replica`, `max_wal_senders=10`, `max_replication_slots=10`, `fsync=on`, `full_page_writes=on`, `hot_standby=on`, `synchronous_commit=on`, `synchronous_standby_names=''`. | **docs**. [initdb](https://www.postgresql.org/docs/18/app-initdb.html), [TCP](https://www.postgresql.org/docs/18/runtime-config-connection.html), [WAL](https://www.postgresql.org/docs/18/runtime-config-wal.html), [replication](https://www.postgresql.org/docs/18/runtime-config-replication.html). |
| A3 | On a in `pg_hba.conf` add `host replication repl IP/32 scram-sha-256` per standby and `host postgres probe IP/32 scram-sha-256` for the client. Substitute IPv4 addresses. Run `pg_ctl -D "$D" -l "$D/server.log" start`. In `psql -p 55432 postgres`: `CREATE ROLE repl LOGIN REPLICATION; CREATE ROLE probe LOGIN; CREATE SCHEMA probe AUTHORIZATION probe;`. Run `\password repl` and `\password probe` separately. | **docs**. [HBA](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html), [pg_ctl](https://www.postgresql.org/docs/18/app-pg-ctl.html), [roles](https://www.postgresql.org/docs/18/sql-createrole.html). |
| A4 | On b then c set `n=b` or `n=c`. Add `a:55432:replication:repl:PASSWORD` to `$HOME/.pgpass` (0600). Run `pg_basebackup -h a -p 55432 -U repl -D "$D" -X stream -R -C -S "${n}_slot"` into empty storage. For an existing reserved slot omit `-C`. Inside generated `primary_conninfo` in `postgresql.auto.conf` append `application_name=b` or `application_name=c`. Check local paths and addresses. Start as in A3. | **docs**. [Password](https://www.postgresql.org/docs/18/libpq-pgpass.html), [standby.signal](https://www.postgresql.org/docs/18/app-pgbasebackup.html). |
| A5 | Wait for both `streaming` rows and replay through a sample. Use `ROLE=probe` for direct reads. On a set `synchronous_standby_names='ANY 1 (b,c)'`, run `SELECT pg_reload_conf(); SHOW synchronous_standby_names;`. Check the row with `DSN='host=a port=55432 dbname=postgres user=probe target_session_attrs=read-write'`. Expect `quorum` for b and c. One flush suffices. | **inference**. [Reload](https://www.postgresql.org/docs/18/config-setting.html), [plan:17–33](postgresql-synchronous-replication/experiments.md). |
| B1 | Keep compatible 18.x a, its service, port and files. Skip `initdb`. Install matching A1 binaries and extension libraries on b and c. Check mounts and WAL space. Exclude unlogged contents. Apply missing A2–3 settings on a, including a reachable listener, WAL senders, slots and HBA entries. Keep higher WAL settings. Create missing `repl` and `probe` roles, passwords and the test schema. Restart for startup-only changes, reload HBA and copy external configuration separately. | **docs**. [Limits](https://www.postgresql.org/docs/18/warm-standby.html), [UNLOGGED](https://www.postgresql.org/docs/18/sql-createtable.html). |
| B2 | Use actual hosts and ports throughout A3–5, including `.pgpass`, `pg_basebackup` and client connections. Run A4 while writes continue. Verify existing rows before A5. No conversion or client switch. Only subsequent synchronous commits use the new policy. If no standby qualifies, commits can wait. **Rollback only, before promotion:** restore and reload the old policy, stop retired replicas and remove only unused slots. | **inference**. [Operations:11–30](postgresql-synchronous-replication/admin-experience.md). |

**Proposal:** generate slot names and check catch-up before enabling waits. `pg_basebackup -R` leaves elections, isolation and routing to the operator.

### 8.2. Patroni

**A2 example (inference)**: `/etc/patroni/patroni.yml` on a. Replace passwords and addresses. Map a, b, c and the client to `10.0.0.11`, `10.0.0.12`, `10.0.0.13`, `10.0.0.20`. For b change the name, local addresses and peer list. For c use only the adjusted Raft section in `/etc/patroni/raft.yml`. The initial primary needs [bootstrap](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L635-L649). For B preserve the existing configuration and access rules.

```yaml
scope: lab
name: a
raft:
  self_addr: 10.0.0.11:2222
  partner_addrs: ['10.0.0.12:2222', '10.0.0.13:2222']
  data_dir: /var/lib/patroni/raft
restapi:
  listen: 10.0.0.11:8008
  connect_address: 10.0.0.11:8008
bootstrap:
  dcs: {}
  initdb:
    - encoding: UTF8
postgresql:
  listen: 127.0.0.1,10.0.0.11:5432
  connect_address: 10.0.0.11:5432
  data_dir: /var/lib/postgresql/18/lab
  bin_dir: /usr/lib/postgresql/18/bin
  authentication:
    superuser: {username: postgres, password: REPLACE_ADMIN_PASSWORD}
    replication: {username: repl, password: REPLACE_REPL_PASSWORD}
  pg_hba:
    - local all postgres peer
    - host all postgres 127.0.0.1/32 scram-sha-256
    - host replication repl 127.0.0.1/32 scram-sha-256
    - host replication repl 10.0.0.11/32 scram-sha-256
    - host replication repl 10.0.0.12/32 scram-sha-256
    - host postgres probe 10.0.0.20/32 scram-sha-256
```

**Sources:** [bootstrap](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L72-L84), [restapi](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L375-L379), [superuser](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L252-L261), [replication](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L272-L275), [paths](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L308-L316), [listen](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L325-L325), [pg_hba](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L335-L335).

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | Use §8.1 A1 on a and b. Add voter c without PostgreSQL. On all three use a Python 3.12 service environment: `pip install 'patroni[psycopg3,raft]==5.0.0'`. Record PySyncObj and cryptography versions. Built-in Raft is deprecated. | **docs**. [5.0.0](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/version.py#L3-L5), [PyPI](https://pypi.org/pypi/patroni/5.0.0/json), [setup](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/setup.py#L30-L31), [Raft](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L207-L213), [c](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L241-L247). |
| A2 | Apply the YAML example above. Use one fresh scope and separate persistent Raft directories. Check HBA, WAL retention and port ownership. | **inference**. [YAML:9–14](patroni-raft/admin-experience.md). |
| A3 | c: `patroni_raft_controller /etc/patroni/raft.yml`. a: `patroni /etc/patroni/patroni.yml`. Wait for the lock winner to run `initdb`. Start the same command on b for the default physical copy. | **docs**. [CLI](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/setup.py#L58-L60), [initdb](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replica_bootstrap.rst#L7-L16), [pg_basebackup](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replica_bootstrap.rst#L189-L193). |
| A4 | Require HTTP 200 from `curl -i http://a:8008/primary`. For a fresh cluster create the test role and schema locally as in §8.1 A3. Connect with `psql -h a -p 5432 -U probe postgres`. Check streaming and the row on b. Voter c has no data copy. | **inference**. [/primary](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L23-L27). |
| B1 | Keep the running primary and major version. Prepare missing administration and replication roles. Use A1–2 with the actual paths and port. Set `postgresql.data_dir` to the existing directory. Skip fresh initialization. Start c. Disable the PostgreSQL unit on a without stopping the server. Start the configured Patroni service on a. It detects PostgreSQL. | **docs**. [Patroni](https://patroni.readthedocs.io/en/latest/existing_data.html), [SQL](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/existing_data.rst#L13-L33), [systemd](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/existing_data.rst#L35-L48). |
| B2 | After leadership on a, seed only b as in A3. No conversion on a or initial freeze specified. Restart adopted standbys first if present. Schedule `patronictl restart cluster-name member-name` on a with a write interruption. Repeat A4 and route to the verified writer. No tested Raft rollback. | **inference**. [Order](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/existing_data.rst#L35-L48). |

**Proposal:** reuse running-server detection. Check the service owner and voter connectivity independently of WAL delivery.

### 8.3. pg_auto_failover

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | On Debian with PGDG set `create_main_cluster = false` in `/etc/postgresql-common/createcluster.conf` before installation. On m, a, b, c run `sudo apt-get install postgresql-17 pg-auto-failover-cli`. Only on m add `sudo apt-get install postgresql-17-auto-failover`. The pin expects monitor extension 2.3. Check installed versions before continuing. Package parity is unknown. | **docs**. [PG 13–18](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/install.rst#L9-L30), [Debian](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/install.rst#L32-L55), [2.3](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/defaults.h#L18-L22). |
| A2 | Isolated lab only. Use separate empty directories. On m run `pg_autoctl create monitor --pgdata "$PGDATA" --hostname m --auth trust --ssl-self-signed --run`. In another shell get `MONITOR_URI`: `pg_autoctl show uri --pgdata "$PGDATA"`. | **docs**. [monitor](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_monitor.rst#L15-L30), [URI](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_show_uri.rst#L12-L37). |
| A3 | Set `HOST` on a, then b, then c. Keep each process running: `pg_autoctl create postgres --pgdata "$PGDATA" --hostname "$HOST" --monitor "$MONITOR_URI" --auth trust --ssl-self-signed --run`. Wait for a in `SINGLE` before b. Both replicas get slots and physical copies. Add client HBA separately. | **docs**. [CLI](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_postgres.rst#L17-L34), [--run](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_postgres.rst#L281-L283), [pg_basebackup](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_postgres.rst#L54-L89), [HBA](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/operations.rst#L34-L46). |
| A4 | `pg_autoctl show state`: one primary and two secondaries. Check `number_sync_standbys=1`, `SHOW synchronous_standby_names;` (`ANY 1`), `SHOW synchronous_commit;` (`on`). `psql 'postgresql://a,b,c/postgres?target_session_attrs=read-write'`. Verify the row directly on both replicas. | **inference**. [Policy:9–19](pg-auto-failover/admin-experience.md). |
| B1 | For PG 17 prepare m. Pause writes for handover and any restart. Register the running primary first in an empty group with A3 and actual `--pgdata`, `--pgport`, `--pgctl`. Keep existing authentication and TLS instead of lab flags. A running standby is rejected. | **source**. [pg_controldata](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_create_postgres.rst#L64-L75), [States](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/keeper_pg_init.c#L277-L344). |
| B2 | Verify registration on m even after a success message. The error branch continues. Check effective settings, seed only b/c, then use A4 for cutover. No primary rewrite. Restore service ownership only after stopping competing management. | **inference**. [SINGLE_STATE](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/keeper_pg_init.c#L357-L395). |

**Proposal:** reuse one registration command for both paths. Confirm the assigned role on the monitor before starting the next node.

### 8.4. BiHA

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | On three Debian hosts synchronize clocks and open SQL/WAL 5432 and control 5433. Obtain vendor access and run the repository script as root. Avoid automatic initialization: `apt install postgrespro-ent-18-server postgrespro-ent-18-client postgrespro-ent-18-libs postgrespro-ent-18-contrib`. Use `/opt/pgpro/ent-18/bin`. | **docs**. [Enterprise 18](https://postgrespro.com/docs/enterprise/18/binary-installation-on-linux). |
| A2 | Outside empty PGDATA prepare `$HOME/.pgpass` on all nodes with the same password for `biha_replication_user` for each host and both `biha_db`, `replication`. Check `listen_addresses`, HBA, `hot_standby_feedback=off`. | **docs**. [§27.2.1–2](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster). |
| A3 | a: `bihactl cluster init --biha-node-id=1 --host=a --port=5432 --biha-port=5433 --nquorum=2 --minnodes=2 --sync-standbys=1 --pgdata="$PGDATA"`. `pg_ctl start -D "$PGDATA" -l "$HOME/server.log"`. `psql -d biha_db -c 'SELECT * FROM biha.status_v;'`: `LEADER_RO` or `LEADER_RW`. | **docs**. [bihactl](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-CLUSTER-INIT). |
| A4 | b: `bihactl node add --biha-node-id=2 --host=b --port=5432 --biha-port=5433 --use-leader "host=a port=5432 biha-port=5433" --pgdata="$PGDATA"`. Start and check as in A3. Wait until formation ends before repeating on c with ID 3. Each gets a full backup. | **docs**. [§27.2.3](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-A-BIHA-CLUSTER-FROM-SCRATCH). |
| A5 | Require `LEADER_RW`, two `FOLLOWER`, `SELECT biha.get_ssn();` in `biha_db`, two streams. On the leader use `psql -h a -p 5432 postgres`. Check the row on both followers despite one required ACK. | **inference**. [Client:5–13](biha/user-experience.md). |
| B1 | Stock PG 17 at latest minor: binary replacement is invalid. Choose `pg_dumpall` and restore or Enterprise `pg_upgrade`. Check checksums, libraries and 32-bit transaction ID casts. Use `bigint`. No `--swap`. | **docs**. [18.6.0](https://postgrespro.com/docs/enterprise/18/release-proee-18-6-0), [18.1.1](https://postgrespro.com/docs/enterprise/18/release-proee-18-1-1), [Formats](https://postgrespro.com/docs/enterprise/18/migrate-to-product). |
| B2 | Install A1 separately. With compatible checksum settings run `"$NEWBIN/initdb" -D "$NEW"`, `"$NEWBIN/pg_upgrade" --check --copy -b "$OLDBIN" -B "$NEWBIN" -d "$OLD" -D "$NEW"`. Resolve failures. Stop writes and both servers. Repeat without `--check`. Apply generated SQL as directed, restore configuration and check standalone Enterprise. | **docs**. [pg_upgrade](https://postgrespro.com/docs/enterprise/18/pgupgrade). |
| B3 | Only now prepare A2 and run `pg_ctl stop -D "$NEW"`. Set `PGDATA="$NEW"`. Repeat A3 adding `--convert` and, for a different bootstrap user, `--username`. This changes configuration and HBA in place. Add new copies by A4. | **docs**. [§27.2.5](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-A-BIHA-CLUSTER-FROM-ONE-NODE). |
| B4 | Keep writes off through upgrade, copies and A5. Route to the writable leader. Retain the old copy for return before business writes. No direct stock conversion verified. | **inference**. [§27.2.5](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster). |

**Proposal:** reuse follower provisioning after either initialization. Check the distribution before offering conversion and budget one copy per follower.

### 8.5. Dirac

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | Experimental Linux build for three hosts: GCC 14/C++23 in `$HOME/user-config.jam`, libfuse 2, liburing, `/usr/bin/rsync`. **Only in a disposable tree**: `./external/install.sh` clears `/opt/pg_raft/*`, `external/BUILDS` and selects PG 18.7 despite README’s 17. Run `/opt/pg_raft/bin/b2`. | **source**. [README](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L74-L104), [install.sh](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/install.sh#L10-L37), [Linux:13–28](dirac-pg-raft/admin-experience.md). |
| A2 | For hooks instead of default FUSE run `VERSION=18.7 ./external/build-pg-raft-postgresql.sh`. Deploy binaries, patched PG and `pg_raft_wal` together. In `config.toml` set absolute `install_dir` above `18/bin`, `pg_major_version=18`, `wal_capture="hook"`, `commit_wait="fsync"`, `leader_sync=true`, `follower_sync=true`. Both flags default to false. | **source**. [Build](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L2-L31), [Defaults](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L56-L81). |
| A3 | Share ordered `config.toml`: local `dir`, `socket_dir`, empty shared `backup_store`, `proxy_pg_port=5432`, `proxy_http_port=8080`, `[[server]]` per `hostname` (db1–db3), `pg_port=5442`, `ha_port=7001`. Prepare SQL access and certificates separately. | **docs**. [TOML](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L108-L145). |
| A4 | Once: `pg_raft_initdb --config config.toml`. On db1: `pg_raft_node --config config.toml --id 0` (1, 2 on db2, db3). Nodes restore the backup and elect a leader. Start `pg_raft_proxy --config config.toml`. `curl http://proxy-host:8080/primary`, `curl http://proxy-host:8080/status.json`. | **docs**. [CLI](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L147-L168). |
| A5 | `psql -h proxy-host -p 5432 postgres`: require `pg_is_in_recovery()=false`. Write the row. Read on a fixed port 5433–5435 where recovery is true. Wait for schema replay. | **inference**. [Ports](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L134-L140). |
| A6 | Separate local PG/libpq 18.7 fixture, three nodes, hooks and both sync flags: the standby initially lacked the table, then returned three rows. A new connection saw the rows after controlled handover. No crash or bare-host test. | **test**. [Setup](https://github.com/arenadata/pgiraffe/blob/d555370925fd25ab600b719222c4be891769a09e/docs/research/existing-solutions/postgresql/dirac-pg-raft/experiments/user-experience/README.md#L5-L11), [Results](https://github.com/arenadata/pgiraffe/blob/d555370925fd25ab600b719222c4be891769a09e/docs/research/existing-solutions/postgresql/dirac-pg-raft/experiments/user-experience/README.md#L17-L30), [Limits](https://github.com/arenadata/pgiraffe/blob/d555370925fd25ab600b719222c4be891769a09e/docs/research/existing-solutions/postgresql/dirac-pg-raft/experiments/user-experience/README.md#L32-L36). |
| B1 | Bootstrap rejects a populated backup store and creates temporary PGDATA. No verified adoption or converter. Rehearse a separate A target with required extensions and mapped tablespaces. | **source**. [CLI](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/pg_raft_initdb.cc#L1-L46), [init](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L100). |
| B2 | Generic offline fallback only. PG 18 tools read 9.2–18, not a Dirac support range. After stopping writes run `pg_dumpall -h SOURCE --globals-only > globals.sql`, `pg_dump -h SOURCE -Fc DB > DB.dump` per database. Review roles and paths. | **inference**. [pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html). |
| B3 | `psql -X -v ON_ERROR_STOP=1 -h proxy-host -p 5432 -d postgres -f globals.sql`. Create matching empty databases from `template0`. `pg_restore --exit-on-error -h proxy-host -p 5432 -d DB DB.dump`. This rebuilds objects logically. No incremental catch-up. Keep writes off until comparison and A5. Switch to 5432. | **inference**. [SQL](https://www.postgresql.org/docs/18/backup-dump.html). |

**Proposal:** reuse automatic member restore. Package matching binaries and check shared storage access before initialization.

### 8.6. Neon

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | Local workstation, Debian or Ubuntu: Git, curl, linked APT list including `postgresql-client`, `protoc` 3.15+, Rust via `rustup`. In the pinned tree without spaces run `git submodule update --init --recursive`, `make -j$(nproc) -s` for Neon and patched PG. | **docs**. [APT](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L26-L36), [Rust](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L51-L57), [toolchain](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L88-L96), [Build](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L99-L114). |
| A2 | `cargo neon init` alone sets one safekeeper and disables pageserver sync. The demo shows PG 14. The CLI defaults to 17. | **source**. [init](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/bin/neon_local.rs#L951-L1003), [PG](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/bin/neon_local.rs#L68-L70), [tenant](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/bin/neon_local.rs#L171-L174), [endpoint](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/bin/neon_local.rs#L564-L567). |
| A3 | Instead use `cargo neon init --config lab.toml`. Supply full configuration including broker, tenant, endpoint storage, pageserver with `no_sync=false`, three safekeepers with distinct `id`, `pg_port`, `http_port`, `sync=true`. Check absence of `--no-sync`. No tested TOML or multi-host procedure. | **inference**. [TOML](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/local_env.rs#L142-L156), [sync](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/local_env.rs#L368-L392), [CLI](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/safekeeper.rs#L169-L171). |
| A4 | `cargo neon start`, `cargo neon tenant create --set-default`, `cargo neon endpoint create main`. Do not start compute yet. | **docs**. [Demo](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L140-L175). |
| A5 | Compute defaults to `fsync=off`. Before startup change this to `fsync=on` in the generated `endpoints/main/postgresql.conf` under the Neon repository directory. This is separate from voter sync. | **inference**. [Default](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L472-L478), [File](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L272-L275), [Read](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L654-L660), [Startup](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L702-L711). |
| A6 | `cargo neon endpoint start main`, `cargo neon endpoint list`. Record tenant, timeline and actual address. Default selection includes all configured voters. | **docs**. [Demo](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L140-L175), [Selection](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/bin/neon_local.rs#L1449-L1455). |
| A7 | `psql -p 55432 -h 127.0.0.1 -U cloud_admin postgres` at the printed address. Run `SHOW fsync; SHOW synchronous_commit; SHOW synchronous_standby_names;`. Require `fsync=on`, `synchronous_commit=on`, `synchronous_standby_names='walproposer'`. Write the row. On each voter run `curl "$HTTP/v1/tenant/$TENANT/timeline/$TIMELINE"`. Require matching history and `flush_lsn` through COMMIT on two voters. `commit_lsn` is in memory. | **inference**. [psql](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L177-L189), [walproposer](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L512-L524), [GET](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/http/routes.rs#L765-L767), [LSN](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/http/routes.rs#L194-L214). |
| A8 | The demo lacks exact COMMIT tracing and independent row recovery. Next recover fresh compute from the pageserver on this history and query the row. Local SQL success alone is insufficient. | **inference**. **unknown**. [Recovery](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/neon-safekeepers/admin-experience.md#L5-L21). |
| B1 | Hosted Neon only. For PG 17 prepare an empty PG 17 project database, direct unpooled connections, roles and supported extensions. Check `pg_dump -V`, `pg_restore -V`. `neon_superuser` lacks full superuser rights. | **docs**. [Import](https://neon.com/docs/import/migrate-from-postgres.md). |
| B2 | Stop writes and DDL in all source databases. Drain transactions. Keep all databases frozen through validation and cutover. | **inference**. [Offline copy](https://neon.com/docs/import/migrate-from-postgres.md). |
| B3 | Set a distinct archive path for each database in `DUMP`. `pg_dump -Fc -v -d "$SOURCE" -f "$DUMP"`, `pg_restore -v -d "$TARGET" "$DUMP"`. `-O` only to change ownership to the restore role. Logical rebuild, no PGDATA adoption. | **docs**. [pg_restore](https://neon.com/docs/import/migrate-from-postgres.md). |
| B4 | Check errors, access, rows and reconnection with `psql "$TARGET"`. Switch DSN after checks. Without service access A7–8 remain unverified. Local import is only a hypothesis. | **inference**. [Limits](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/neon-safekeepers/admin-experience.md#L17-L21). |

**Proposal:** generate voter configuration and report SQL access, WAL quorum and recovered rows separately. Hosted clients may see only SQL.

### 8.7. PolarDB

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | X-Paxos demo on one disposable host. Examples: CentOS 7, GCC 4.8.5. Provide Bash, C/C++, make, SSH and sudo. Run `./onekey.sh dependencies`, `ssh-copy-id "$USER@localhost"`. Check yum availability. | **docs**. [OS](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/doc/polardb/deployment.md#L15-L34), [yum](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/onekey.sh#L86-L87), [PG 11.2](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/configure.in#L18-L22). |
| A2 | In `$HOME/.bashrc`: `export PATH="$HOME/polardb/polardbhome/bin:$PATH"`, `export LD_LIBRARY_PATH="$HOME/polardb/polardbhome/lib:$LD_LIBRARY_PATH"`. `source "$HOME/.bashrc"`. **Empty paths only**: `./onekey.sh standalone` builds and runs `prepare standalone`, `deploy all`, `clean all`, `init all`, `deploy cm`, `monitor all`. `all` alone has no replicas. | **source**. [SSH](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/README.md#L60-L75), [Modes](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/README.md#L77-L96), [pgxc_ctl](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/onekey.sh#L62-L71). |
| A3 | Check `$HOME/polardb/polardb_paxos.conf`: `datanodeRepNum=2`, `datanodeSlaveType=(3)`, `hot_standby=on`, `synchronous_commit=on`. Ports 10001, 10101, 11001. Template calls the third a learner. Verify actual roles. One host cannot survive host loss. | **source**. [10001](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/pgxc_ctl_conf_standalone#L46-L56), [10101/11001](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/pgxc_ctl_conf_standalone#L74-L85), [SQL](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/pgxc_ctl_conf_standalone#L101-L105). |
| A4 | `psql -p 10001 -d postgres -c 'SELECT * FROM pg_stat_replication' -c 'SELECT * FROM polar_dma_cluster_status'`. Check the leader and streams. Write on the current leader. Read the row on each readable data follower after replay. A logger cannot replay WAL. | **inference**. [SQL](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/README.md#L101-L107), [logger](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/doc/polardb/ha_paxos.md#L9-L11). |
| B1 | No verified stock converter or source matrix. Adding a learner does not import PGDATA. Rehearse compatible SQL and extensions on a separate target. PG 11 tools reject newer servers. A newer dump may not load into 11. | **inference**. **unknown**. [1.9.9.8](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/polardb-x-paxos/admin-experience.md#L5-L15), [pg_dump](https://www.postgresql.org/docs/11/app-pgdump.html). |
| B2 | Only after rehearsal, offline with compatible tools: `pg_dumpall -h SOURCE --globals-only > globals.sql`, `pg_dump -h SOURCE app > app.sql`. Review SQL and apply mapped globals on the new leader. | **inference**. [SQL](https://www.postgresql.org/docs/11/backup-dump.html). |
| B3 | `createdb -h TARGET -p PORT -T template0 app`, `psql -X -h TARGET -p PORT -v ON_ERROR_STOP=on -d app -f app.sql`. Repeat per database. Compare rebuilt relations and repeat A4 before redirecting clients. No verified reverse sync or automatic route. | **inference**. [Limits](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/polardb-x-paxos/admin-experience.md#L23-L25). |

**Proposal:** reuse the paired status queries. Separate destructive installation from import and check the target major first.

### 8.8. pgElephant

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | KV only. Use §8.1 A1 for three independent writable PG 18 servers on Ubuntu. Provide Git, build-essential, matching server headers, json-c, pkg-config, Go 1.23+, `PG_CONFIG`. Build pgraft on each: `make`, `sudo make install`. No etcd service. | **docs**. [PG 15–18](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L41-L52), [make](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L59-L74), [Packages](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L98-L105), [go.mod](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/go.mod#L1-L5). |
| A2 | `postgresql.conf`: `shared_preload_libraries='pgraft'`, `pgraft.initial_cluster_state='new'`, same `pgraft.initial_cluster_token`, `pgraft.initial_cluster='node1=http://10.0.1.11:7001,node2=http://10.0.1.12:7001,node3=http://10.0.1.13:7001'`. Set unique `pgraft.name`, local URLs in `pgraft.listen_peer_urls`, `pgraft.initial_advertise_peer_urls`, persistent `pgraft.data_dir` outside PGDATA. | **docs**. [Order determines IDs](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L122-L158). |
| A3 | Restart all three. In local `psql -d postgres`: `CREATE EXTENSION pgraft; SELECT * FROM pgraft.get_cluster_status(); SELECT * FROM pgraft.get_nodes(); SELECT pgraft.get_leader();`. Map the leader to its SQL address and grant function access. | **docs**. [SQL](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L165-L185), [GRANT](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L211-L213). |
| A4 | Upstream test code expects true on the leader for `SELECT pgraft.kv_put('greeting','hello');`. `NULL` means unknown. Check `SELECT pgraft.kv_get('greeting');` on all three for `hello` (15 seconds each). No observed cluster run here. | **source**. [put](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/test/cluster/run.sh#L217-L224), [get](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/test/cluster/run.sh#L166-L166), [NULL](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L158-L167). |
| A5 | **Stop before the first replicated table write.** Raft carries KV, not SQL or DDL. The row check cannot pass through pgraft alone. | **docs**. **absent**. [Contract](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L370-L378). |
| B1 | **Stop at source eligibility.** `existing` joins a KV group. The upgrade script changes extension objects. Neither a dump nor a file copy supplies ongoing SQL replication. Keep the original writer. No SQL cutover or rollback applies. | **docs**. **absent** (table replication); **inapplicable** (SQL cutover). [1.0](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L190-L209), [Membership:11–13](pgelephant-pgraft/admin-experience.md). |
| B2 | For KV alone back up, retain PGDATA and add two independent peers per A. Schedule the preload restart. Recheck existing rows locally. A PostgreSQL restore alone cannot reverse later KV writes. | **inference**. [Recovery:17–22](pgelephant-pgraft/admin-experience.md). |

**Proposal:** generate the ordered peer list and map leader IDs to addresses. Keep KV validation separate from table validation.

### 8.9. Sawada

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | Experimental pg_raft. No confirmed OS package set or PG release. Candidate `c372fbbd8e911f2412b80a8c39d7079366565d67`, `--enable-cassert`. Prepare three independent writable clusters on loopback ports 55431–55433, separate PGDATA, peer SQL access, C tools, PGXS, libpq and matching `pg_config`. | **inference**. [Plan:7–19](masahiko-sawada-pg-raft/experiments.md). |
| A2 | `make USE_PGXS=1`, `sudo make USE_PGXS=1 install`. In each `postgresql.conf`: `shared_preload_libraries='pg_raft'`, `pg_raft.database='postgres'`. `pg_ctl start`. Stop on build or startup failure. | **docs**. [Makefile](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/Makefile#L3-L14), [Setup](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L7-L27). |
| A3 | `psql -p 55431 -d postgres`: `CREATE EXTENSION pg_raft; SELECT pgraft.create_node('A','host=127.0.0.1 port=55431 dbname=postgres');`. Repeat for B and C with their ports. Check distinct backend-derived IDs: `SELECT node_id,node_name,group_id FROM pgraft.node WHERE is_local;`. | **source**. [PID](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L459-L491). |
| A4 | On each server `SELECT pgraft.create_join_group('lab',1042,false);`. For each peer substitute recorded values in `SELECT pgraft.xx_add_remote_node(id,name,conninfo,1042);`. Commit before worker restart. Compare local catalogs, roles and terms. This is local setup, not online admission. | **inference**. [SQL](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L41-L47), [Group](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L526-L565), [API](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L86-L93), [Peer](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L567-L577). |
| A5 | **Stop before the first replicated table write.** The author lists heartbeats and elections but leaves log replication open. Negative control: create the probe table separately everywhere. Insert on A only. Expect the row only on A. Not run. | **inference**. **absent**. [TODO](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L29-L48), [Plan:46–66](masahiko-sawada-pg-raft/experiments.md). |
| B1 | **Stop before changing the source.** No eligible version, table copy, conversion or continuous apply path. A preload restart only enables local setup. Keep the writer and endpoint. No migration outage, cutover or rollback procedure applies. | **inference**. **absent** (table replication); **inapplicable** (SQL cutover). [Mechanism:15–26](masahiko-sawada-pg-raft/architecture-analysis.md), [Limits:26–30](masahiko-sawada-pg-raft/admin-experience.md). |

**Proposal:** reuse PGXS setup and automate ID checks. Require evidence of durable log replication and SQL apply before evaluating migration.

### 8.10. ShardPG

| Step | Operator or client: action and expected result | Evidence or limit |
|---|---|---|
| A1 | Outside the sample. One Docker host with Git, one coordinator and eight workers (5432–5440). The older guide names PG 16.14 and Citus 13.1.0. Both require patches. Check the build before following the lab. | **docs**. [Layout](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/README.md#L8-L30), [Versions](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/README.md#L83-L90), [Patches](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L49). |
| A2 | **First gap: different source.** `bash pg-raft-src/reproduce-env.sh up`, `bash pg-raft-src/reproduce-env.sh verify` default to `CyanPandas/ShardPG:shardpg-TX`. Use a fresh directory and container. The script copies `pg-install` and builds `pg_partdist`, `pg_raft` with `PG_CONFIG=/work/pg-install/bin/pg_config`. This is not a verified installer for this revision. | **source**. [CLI](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L16-L23), [Source](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L43-L48), [Docker](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L79-L95), [make](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L112-L125). |
| A3 | The lab uses plain `initdb`, `shared_preload_libraries='citus,pg_partdist,pg_raft'`, `max_prepared_transactions=200`, `pg_raft.node_id`, `pg_raft.raft_enabled=on`, `pg_raft.peers`, `citus.recover_2pc_interval=-1`. After `pg_ctl start` use `psql -p "$PORT" -U postgres postgres` per node to create Citus, disable DDL propagation and create both extensions. Populate `partdist.node_map`, call `citus_set_coordinator_host`, `citus_add_node`. | **source**. [psql](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L61-L73), [initdb](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L138-L153), [SQL](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L162-L202). |
| A4 | Separate new-node tool: `pg_raft_initdb --pg-bin BIN --node-id ID --cluster-uuid UUID --bootstrap-voters IDS -D NEW_PATH`. Use unique IDs, one nonzero UUID and a sorted comma-separated voter list. Initialization creates history but does not grant membership. | **source**. [CLI](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/tools/pg_raft_initdb#L1-L34), [History](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/tools/pg_raft_initdb#L46-L72), [Admission](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/shardpg/admin-experience.md#L9-L17). |
| A5 | Verify SQL RPC, TSO, shard registration, baseline and voting admission together first. The V6 coordinator insert into `reply_v6` (`INSERT INTO reply_v6 SELECT g, 'r'\|\|g FROM generate_series(1,3) g;`) checks matching WAL fingerprints through a common prefix and expects **zero rows** in the first follower shell. Neither commit nor SQL replay follows from this comparison. Require a separate recovered row. | **source**. **unknown**. [INSERT](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L314-L336), [Comparison](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/reproduce-env.sh#L343-L368), [Limits](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/shardpg/admin-experience.md#L17-L25). |
| B1 | The tool refuses any existing path, even an empty directory. Internal shard copying is not conversion. Check restrictions on indexes, maintenance and logical replication before a trial. | **source**. **absent**. [PGDATA](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/tools/pg_raft_initdb#L31-L34), [SQL](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/shardpg/admin-experience.md#L32-L34). |
| B2 | Backup only: `pg_dumpall --globals-only > globals.sql`, `pg_dump -Fc -f db.dump DB`. PG 16 tools reject newer servers. Verify restore on stock PG. No verified loader maps schema, redistributes rows and admits members. No cutover. Without catch-up a future copy needs a write pause through A5 and validation. Keep the source authoritative. | **inference**. **unknown**. [pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html), [Limits](https://github.com/arenadata/pgiraffe/blob/650b837cdc52fc495d11cbbd02bb624c63666cfe/docs/research/existing-solutions/postgresql/shardpg/admin-experience.md#L21-L25). |

**Proposal:** reuse the fresh-path guard and common-prefix comparison. Require separate proof of apply before exposing the new endpoint.

## Appendix. Topology and channels

What crosses the network? [PolarDB](#a1-polardb-x-paxos) sends WAL and descriptors separately. [Dirac](#a2-dirac) carries WAL in Raft entries. [Neon](#a3-neon) sends WAL to external voters. [BiHA](#a4-biha) separates elections from physical replication.

**Legend.** Solid arrows carry payloads. Dashed arrows show control, acknowledgements or local conditions. Boxes group local components. Placement is illustrative. Arrows show logical flows, not socket counts or connection initiators. Other peers are omitted or grouped. One peer reply does not imply a quorum.

### A1. PolarDB X-Paxos

```mermaid
flowchart TB
    App["Application / driver"] -->|"SQL"| PG
    subgraph A["Leader node"]
        PG["PG / walsender"]
        XA["X-Paxos leader"]
        PG -.->|"local flush LSN"| XA
        XA -.->|"quorum LSN"| PG
    end
    subgraph B["Data follower"]
        RX["walreceiver"]
        XB["X-Paxos follower"]
        RX -.->|"WAL flush"| XB
        RX -->|"local WAL"| Redo["PostgreSQL redo"]
        XB -.->|"committed LSN limit"| Redo
    end
    PG -->|"physical WAL"| RX
    XA -->|"descriptor"| XB
    XB -.->|"accepted index"| XA
```

**Source check, normal synchronous DMA path.** The descriptor carries the term, index, timeline and WAL end LSN. The follower checks physical flush progress before appending the descriptor. It flushes the descriptor batch before replying. The quorum position limits streaming redo. The reply does not confirm redo.

**Evidence:** [PolarDB client:7–11](polardb-x-paxos/user-experience.md#1-normal-operation), [flush and redo:88–106](polardb-x-paxos/architecture-analysis.md#1-consensus-and-wal), [descriptor:151–157](polardb-x-paxos/architecture-analysis.md#6-log-unit-producer-and-apply).

### A2. Dirac

```mermaid
flowchart TB
    App["Application"] -->|"SQL"| Proxy["pg_raft_proxy"]
    Proxy -->|"SQL to serving leader"| PG
    subgraph A["Leader node"]
        PG["PostgreSQL"]
        LA["Raft daemon / ledger"]
        PG -->|"local WAL: FUSE or hook capture"| LA
        LA -.->|"optional SyncAcker feedback"| PG
    end
    subgraph B["Follower node"]
        LB["Raft daemon / ledger"]
        LB -->|"committed bytes in raft/wal"| Sender["WalSenderServer"]
        Sender -->|"Unix socket: physical WAL"| RX["PG walreceiver / redo"]
    end
    LA -->|"AppendEntries: operations and WAL bytes"| LB
    LB -.->|"matching index"| LA
```

**Source check.** One logical peer stream carries operations and their WAL payload. Follower disk synchronization depends on `follower_sync`. Raft apply produces the local WAL stream before PostgreSQL redo. Only FUSE with `sync_rep` uses `SyncAcker` on TCP loopback to release a primary wait. It does not feed the standby.

**Evidence:** [Dirac proxy and capture:62–71](dirac-pg-raft/architecture-overview.md#shared-architecture-and-diagram-conventions), [peer and local channels:86–106](dirac-pg-raft/commit-barrier-analysis.md#replication-four-stages-and-their-acknowledgements), [SyncAcker:73–82](dirac-pg-raft/architecture-overview.md#independent-wait-setting).

### A3. Neon

```mermaid
flowchart TB
    App["Application"] -->|"SQL"| Proxy["Hosted endpoint proxy"]
    Proxy -->|"SQL"| PG
    subgraph C["Write compute"]
        PG["PostgreSQL"]
        WP["WAL proposer worker"]
        PG -->|"locally flushed WAL"| WP
        WP -.->|"quorum LSN to SyncRep"| PG
    end
    WP -->|"START_WAL_PUSH: WAL, term, commit LSN"| SK["Safekeeper voters"]
    SK -.->|"per voter: complete-record flush LSN"| WP
    SK -->|"committed WAL"| PS["Page server"]
    PS -->|"versioned pages"| PG
```

**Source check with documented hosted routing.** The proposer filters replies by term start and computes the majority flush position. Joint membership requires both majorities. Ordinary page ingestion is downstream. A quorum flush does not confirm page persistence.

**Evidence:** [Neon page path:5–16](neon-safekeepers/architecture-overview.md#neon-safekeepers-architecture-overview), [proxy:124–128](neon-safekeepers/architecture-analysis.md#2-primary-change-and-clients), [quorum and ingest:100–108](neon-safekeepers/architecture-analysis.md#1-wal-head-commit-and-apply), [push and feedback:152–158](neon-safekeepers/architecture-analysis.md#5-transport-and-operating-modes), [append header:166–170](neon-safekeepers/architecture-analysis.md#6-consensus-payload-and-application).

### A4. BiHA

```mermaid
flowchart TB
    App["Application"] -->|"SQL to LEADER_RW"| PG
    subgraph A["Leader node"]
        PG["PG / walsender"]
        CA["BiHA worker"]
        CA -.->|"settings"| PG
    end
    subgraph B["Data follower"]
        RX["PG / walreceiver"]
        CB["BiHA worker"]
        CB -.->|"role"| RX
    end
    PG -->|"physical WAL"| RX
    RX -.->|"WAL positions"| PG
    CA <-.->|"votes, heartbeats"| CB
```

**Vendor documentation.** The client selects the writer. PostgreSQL reports write, flush and replay positions. Election votes do not acknowledge WAL. Default asynchronous commit needs no remote reply. Strict `ANY k` with `synchronous_commit=on` waits for `k` eligible flushes. The manual does not establish a consensus replay limit or the exact patched wait sites.

**Evidence:** [BiHA client:25–29](biha/architecture-analysis.md#2-client-operation-during-primary-change), [thresholds:7–19](biha/architecture-analysis.md#1-wal-and-consensus-boundaries), [waits:53–65](biha/architecture-analysis.md#5-replication-transport-and-commit-wait), [control:69–73](biha/architecture-analysis.md#6-log-unit-producer-and-apply).
