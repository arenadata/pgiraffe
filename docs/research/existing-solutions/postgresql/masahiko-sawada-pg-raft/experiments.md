# Masahiko Sawada's pg_raft: proposed experiments

English | [Русский](experiments.ru.md)

[Dossier](README.md) · [Architecture analysis](architecture-analysis.md) · [Administration](admin-experience.md)

**Status: plan only. No build, cluster run, fault injection or performance test was executed for this dossier.**

The plan separates [prior evidence](#1-prior-evidence) from checks for [vote persistence](#3-vote-before-reply), [startup and freshness](#4-startup-and-freshness), and [acceptance versus append](#5-reply-versus-durable-append). An optional [SQL scenario](#6-worker-election-and-ordinary-sql) checks the absence of a client failover boundary. None of these tests can prove physical WAL consensus.

## 1. Prior evidence

The [upstream checklist](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L29-L45) reports local communication and heartbeat checks without results or a fault schedule. The [original study](../../masahiko-sawada-pg-raft.md#what-the-project-demonstrates) identifies a queue test and records a source review only. The [prior recheck](architecture-analysis.md#validation-and-remaining-work) reports no executed restart, failover or fault test. No measured result is available for the cases below.

## 2. Common setup and capture

Use the extension pin in the [project overview](project-overview.md#1-build-scope) with PostgreSQL source at [`c372fbbd8e911f2412b80a8c39d7079366565d67`](https://github.com/postgres/postgres/tree/c372fbbd8e911f2412b80a8c39d7079366565d67) as the first build candidate. This choice does not assert compatibility. Build PostgreSQL with `--enable-cassert` and debug symbols. Build the unmodified extension using that `pg_config`. If the build or server startup fails, record the error and stop before drawing runtime conclusions. A compatibility-patched build would be a different specimen.

Use three disposable, independently initialized servers A, B and C on loopback ports `55431`, `55432` and `55433`. Set `shared_preload_libraries='pg_raft'`, `pg_raft.database='postgres'`, `fsync=on`, `synchronous_commit=on`, `wal_level=replica`, and `synchronous_standby_names=''`. Leave `primary_conninfo` empty and omit `standby.signal`. Use test-only loopback authentication without credentials in peer connection strings. Install `pg_raft`, create distinct node IDs, use group ID `1042`, and seed peers as described in [setup](admin-experience.md#1-setup). Commit the setup on each node before restarting workers. Save the actual IDs and complete version and settings output. Make a separate stopped baseline for each series.

Use a debugger on workers to deliver RPCs before the next election timeout. Hold senders outside the controlled window. For tests that seed table rows, stop the worker or hold it before startup reads. Record any intervening role or term change. Discard a run if an uncontrolled election overlaps the observation. Log client replies, PostgreSQL and worker roles, term/vote, raw rows, view rows and observed worker fields. Restore the relevant stopped baseline after each branch.

## 3. Vote before reply

**Hypothesis:** B grants A a vote in memory but fails to persist A's ID before replying. Test persistence only; a full election is not necessary.

1. Start B as a follower with an empty text log and initial `voted_for=-1`. Keep all automatic peer RPCs paused.
2. Send A's RequestVote to B with a new term above B's current term and last-entry term/index `0/0`. Capture the SQL RPC result and B's worker term/vote before another election.
3. If B granted the vote, query `pgraft.node_state` in a different SQL connection. Shut down B cleanly and restart B. Inspect `pgr_server_startup` before any incoming RPC. Compare the reloaded vote with A's ID and with the on-disk row.

**Pass:** a granted vote reports the selected term and survives in the table and on restart. **Failure:** B reports a grant and the correct term survives but A's ID does not. A refused vote or an unrelated startup failure is inconclusive for vote persistence. End by restoring B's clean baseline. Clean restart tests the replacement flag; it is not a storage power-loss test.

**Basis:** [Prior vote-column correction](architecture-analysis.md#state-failures-and-recovery); [startup and grant conditions](../../masahiko-sawada-pg-raft.md#election-rules-worth-testing).

## 4. Startup and freshness

**Hypothesis:** startup cannot reconstruct the durable tail and the vote predicate rejects a shorter log with a higher final term. Separate the two checks.

1. On a stopped-worker fixture, seed B's `_log_entry_raw` with a single `(term 7, index 150, data 'seed', committed true)` row. Restart B. Record the in-memory tail after the uncommitted query and any failure at the committed query. Capture the advertised term/index only if startup reaches the RequestVote send path and a request is sent. If startup fails, record the failing read and no advertised tail. Repeat with `committed=false` to cover the other query. Retain the empty-log baseline as a control.
2. For the predicate only, start B with an empty table. In the debugger, set the follower's last-entry fields to term `7`, index `150`, and ensure B has not voted in the controlled RPC term. In independent runs send a candidate tail of term `8`, index `100`, and a control of term `7`, index `150`. Record the vote result. The injected fields test the comparison independently of the faulty startup read.

**Pass:** startup reconstructs `7/150` from either nonempty fixture, and B accepts the higher-term candidate and the equal-tail control. **Failure:** any invalid tail, startup failure at the populated query, or rejection of the higher-term candidate while the control passes. Remove fixture data by restoring the empty baseline. These cases do not prove election safety over real replicated logs.

**Basis:** [Startup query and row/column mismatches](architecture-analysis.md#1-raft-log-and-postgresql-wal); [prior freshness comparison](../../masahiko-sawada-pg-raft.md#election-rules-worth-testing).

## 5. Reply versus durable append

**Hypothesis:** the default build can finish a nonempty AppendEntries RPC and a proposal call without a corresponding log row.

1. On an empty follower B, send a heartbeat control with B's current term and predecessor index and term `0/0`. In a separate run, use the same request metadata with a single text payload `616C706861`. Use the SQL receiver directly to test its handler independently of the disabled leader sender. Keep B in follower role for the observations.
2. Record `success`, term, request entry count, and rows in `_log_entry_raw` and `log_entry`. Restart B and check raw rows again. Leave the advertised leader commit index at `0` so this check does not require the new row to be visible in the committed view.
3. In a separate three-node baseline, observe a leader election. On its worker's server call `pgraft.propose_message('alpha')`; capture the SQL result and worker logs. Check each node for the corresponding raw and committed row. If there is no leader, record the proposal part as blocked instead of substituting a made-up result.

**Pass:** an accepted nonempty append has a corresponding durable raw row after restart. A successful proposal that promises commitment must have evidence of a committed quorum. **Failure:** a positive append result without a persistent row, or `propose_message` returning `true` without evidence of commitment. A SQL error or a missed role window does not demonstrate a false acknowledgement. Restore the stopped baseline. These tests cover text messages only.

**Basis:** [Exact log unit and independent result gaps](architecture-analysis.md#6-log-unit-producer-and-apply).

## 6. Worker election and ordinary SQL

**Hypothesis:** changing worker leadership does not fence ordinary SQL, migrate sessions or replicate application rows.

1. Create the same `probe(id integer primary key)` table independently on A, B and C. Find the current worker leader. On its PostgreSQL server open a SQL session, set `application_name` to `role_probe`, and start a transaction that inserts ID `1`.
2. Block only that worker's peer RPCs, using debugger control or an RPC link filter that leaves the application connection open. Wait for the other two workers to elect a leader. Record all terms and roles. Commit on the original SQL session and check its session setting, response and row visibility through independent SQL connections to both servers.
3. As a separate client-outcome control, repeat with ID `2`; drop the COMMIT reply in an application connection proxy without intercepting peer RPCs. Record the observed connection error and query ID `2` from a new connection to the original server. Reconnect independently to the new worker leader and check the row there. Do not retry the insert until recording the outcomes.

**Confirmation:** the original SQL session survives the worker-only change and the local commit has no corresponding remote row. A lost client reply cannot determine the local result. **Falsification:** the worker role change itself fences the old writer or transfers the SQL state. Treat no replacement election or an interrupted original connection as an inconclusive setup. Restore RPC links, close test sessions and restore all servers from the stopped baseline. This is not a physical promotion, lossless failover or client-routing test.

**Basis:** [User experience](user-experience.md#2-connection-loss-and-unknown-commit); [worker role switch](architecture-overview.md#2-state-and-boundaries).
