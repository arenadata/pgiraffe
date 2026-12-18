# Native SyncRep, MVCC and crash recovery: executed baseline

English | [Русский](native-syncrep-boundaries.ru.md)

2026-12-18. **PostgreSQL 17.6**, official container image pinned by digest `postgres@sha256:f3bd19c606e442c3d7bdfa8002e03fe260a1023351e0ea4598032022b68dd6e3`; Debian 17.6-2.pgdg12+1, x86_64. This is native PostgreSQL behavior, **not an implementation or correctness test of Raft**.

## Setup and outcome

Disposable primary A and physical standby B ran on an isolated internal Docker network, with no published host ports or user services. A used `synchronous_commit=on` and `synchronous_standby_names='ANY 2 (b,c)'`; only b was connected. Missing c intentionally prevents the configured completion condition. This tests that condition, not any election or quorum-membership algorithm. Table `proof(id integer primary key)` was initialized before enabling the wait.

| Step | A new snapshot | B new snapshot | Writer outcome |
| --- | --- | --- | --- |
| Insert row1 and COMMIT; confirm wait_event=SyncRep | row1 absent | row1 present after replay | Still waiting for configured remote set |
| `pg_cancel_backend` on waiting writer | row1 present | Already present | Warning about local commit/unconfirmed replication; psql returns COMMIT, status 0 |
| Stop B; insert row2 and COMMIT on A; confirm SyncRep | row2 absent | B stopped | Waiting, no connected standby |
| SIGKILL A; restart same PGDATA without B | row2 present | B stopped | Writer connection terminated (docker exec status137); no success established |

The first comparison confirms that physical standby publication is independent of the primary's pending sync wait, and that normal primary publication is delayed. Cancellation and local crash recovery are separate escape paths from that publication delay. The second commit had a locally flushed commit record; restarting PGDATA replays its local decision. There was no selection of an authoritative distributed history in this experiment.

## Reproduction and limits

[Script](native_syncrep_probe.py), [JSON observations](native-syncrep.json), [successful output](native-syncrep.log). Run only in an isolated research environment with Docker and the pinned image available: `python3 native_syncrep_probe.py`. The script creates task-specific containers/network, verifies observations, records outputs and removes its own containers/anonymous volumes/network in `finally`. Results are written beside the script; the research run executed its external-cache copy.

Three initial harness attempts failed during setup and were retained: [first](native-syncrep-first-attempt.log), [second](native-syncrep-second-attempt.log), [third](native-syncrep-third-attempt.log). Readiness originally accepted the image's temporary socket-only initialization server; TCP readiness excludes it. The standby directory also needed explicit mode0700. Fast checkpoint was selected for bounded basebackup initialization. The eventual successful run did not weaken the visibility/crash assertions. These setup corrections are not PostgreSQL or Raft fixes.

SIGKILL is a process/container crash, not loss of persistent storage or power. No failover, timeline fork, rewind, quorum certificate, application retry or prepared transaction was tested. The result supports the distinctions in [native integration boundaries](../pg-integration-boundaries.md): **primary publication, standby replay, local durability and an authoritative history need separate contracts**. Neither “all changes are visible during sync wait” nor “native sync wait alone supplies all Raft guarantees” follows.
