# Dirac user workflow checks

English | [Русский](README.ru.md)

2026-12-21; Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`, PG/libpq 18.7. [Results and limitations](results.json), [libpq controller](user_experience_probe.py).

## Configuration and scope

The previous unmodified C++ [lifecycle fixture](../lifecycle/client_lifecycle_probe.cc) runs three actual PG and Raft nodes, hooks + `fsync`, `leader_sync=follower_sync=true`, and an epoll proxy with two threads. Python calls libpq through ctypes. It uses the existing PG18.7/OpenSSL build and original hook module; dependency adaptations are documented in the [earlier environment](../commit-barrier/README.md). The original Dirac checkout was not modified.

The controller configures a test SCRAM user and a shared temporary TLS certificate only in private fixture PGDATA. The certificate covers localhost/127.0.0.1; the client validates it through `sslmode=verify-full`. This is not built-in automatic certificate provisioning by the project.

## Executed checks

| Scenario | Complete-run observation |
| --- | --- |
| Ordinary SQL and transaction | COMMIT preserves a row, explicit ROLLBACK does not add one; another connection sees the result |
| Extended protocol | `PQexecParams`, `PQprepare` and `PQexecPrepared` with a text parameter returned 42 |
| COPY | Text COPY IN/OUT passed through the proxy, confirming three rows |
| Session state | Session GUC, temp table, SQL/protocol prepared statements, a `WITH HOLD` cursor and an advisory lock work in the old session; NOTIFY was received |
| Ordinary query cancellation | A separate CancelRequest interrupted `pg_sleep` with `57014`; the connection remained usable |
| Fixed-node standby | The schema was initially absent; after replay, three rows were visible and INSERT was rejected with `25006` |
| Authentication and TLS | SCRAM and TLS verify-full work; specific wrong-password and hostname errors were saved; a new TLS connection after handover succeeded |
| Controlled primary change | An idle connection, executing `pg_sleep` and a session with an open transaction received a fatal result / CONNECTION_BAD without SQLSTATE |
| New session | IDs and values of three acknowledged rows were verified; an INSERT without COMMIT was absent; custom GUC/temp/prepared/cursor/LISTEN state was absent; the old advisory lock could be acquired anew |
| Reestablishing session setup | The old prepared name returned `26000`, cursor `34000`; a new LISTEN received NOTIFY again |

The first run stopped at an overly strong controller assertion: it expected read-only rejection `25006`, but the standby had not yet replayed the table and PG returned `42P01`. Cleanup exited with code 0. The corrected scenario first records schema visibility and waits for catch-up, then independently checks read-only rejection. The second complete run passed; the original observation and both controller hashes are retained in `results.json`. This demonstrates replay lag, not an established Dirac defect.

The deep recheck added another successful run with stronger assertions: full row contents are compared before handover, on the caught-up standby and after reconnect; runtime PG/libpq versions, the SCRAM verifier format of only the test role, and libpq password use are checked. Negative connections check and save specifically password-authentication and certificate-hostname errors. The earlier complete run remains in `previous_completed_run`; the current one is in `completed_run`. Ordinary SQL/COPY/cancel use `sslmode=disable`; TLS is checked separately before and after handover.

## What remains unproven

One complete scenario is not a matrix of all capture/wait modes and relay engines. Other drivers/ORMs, binary COPY/parameters, pipeline mode, GSS/client-certificate authentication, TLS rotation, COPY during failover, a lost COMMIT reply, partial partition, power loss, proxy HA and linearizable reads were not checked. Canceling ordinary `pg_sleep` does not establish COMMIT-wait cancellation behavior.

This is controlled `stepdown`, not a crash. The strengthened run's 25.33 s duration measures the whole scenario, not failover latency or performance. Query cancellation through TLS was not separately checked.

## Reproduction

Saved build: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb`. Full results, logs, the old controller and private data: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-user-experience-k879_8ww` (`run-1`, `run-2`). The test certificate's private key is not included in the repository.

Recheck and strengthened run: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-ux-recheck-d6sumrnj` (`before/`, `run/`).

The controller requires a new empty working directory. It checks fixture ports 27430–27432, 27440–27442, 27450–27453, 27460 and local sender sockets 47430–47432; it does not stop unrelated processes. It creates and shuts down only its own fixture. If the binary is unavailable, the [lifecycle README](../lifecycle/README.md) describes how to build `client_lifecycle_probe`.

From the PGiraffe root, as a regular user, with Python3/OpenSSL and the saved build:

```bash
python3 docs/research/existing-solutions/postgresql/dirac-pg-raft/experiments/user-experience/user_experience_probe.py \
  --probe /home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb/pg-raft-build-copy/bin/gcc-13/debug/cxxstd-23-iso/link-static/visibility-hidden/client_lifecycle_probe \
  --pg-install /home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb/pg-install \
  --install-layout /home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb/pg-test-install \
  --work-dir /home/gremsnoort/ARENADATA/research-cache/pgiraffe/ux-new-run
```

The controller writes `results.json` and `cluster.log` into the selected directory. Failures retain partial results; do not replace the published complete run with them without identifying their status.
