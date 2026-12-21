# Neon Safekeepers: admin experience

English | [Русский](admin-experience.ru.md)

Local Neon requires a patched PostgreSQL compute and separate storage processes. The hosted service manages these roles for its users. Count those responsibilities when comparing packaging, diagnostics, and manual recovery with PGiraffe.

## 1. Setup and component count

**Upstream local procedure.** Build Neon and the matching patched PostgreSQL. Run `cargo neon init`, `cargo neon start`, `cargo neon tenant create --set-default`, `cargo neon endpoint create main`, and `cargo neon endpoint start main`. Connect with `psql`; use `cargo neon endpoint list` to see compute status. The [pinned build instructions](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L99-L114), [startup procedure](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L140-L175), and [SQL example](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/README.md#L177-L189) establish this workflow.

The quick start shows one compute, one page server, one safekeeper, and a broker. Use three durable safekeepers for a one-voter failure test. Add a storage controller for membership experiments. Hosted failover also depends on managed routing and storage services. A working quick start measures none of those dependencies' fault tolerance or upgrade cost.

**Sources:** Upstream README above, [architecture](architecture-overview.md), and [hosted service topology](https://neon.com/docs/introduction/high-availability#storage-redundancy).

## 2. Diagnose the stalled stage

| Symptom | Check |
| --- | --- |
| `COMMIT` waits | Check the compute's SyncRep wait, active term and generation, and per-voter flush. Compare the synchronous setting with the reported quorum position. |
| Voters flush, but ingest stalls | Compare quorum progress with each safekeeper's advertised commit LSN, then with page-server ingest and disk consistency. Check whether the appropriate history is available to the receiver. |
| Replacement compute fails to start | Check sync output, the requested backup LSN, the page server's ingest and retained scope, and any redo-start mismatch. |
| Membership stops midway | Check the persisted generation, old and new majorities, donor copies, the new-set history threshold, and the stage at which the controller stopped. |

The safekeeper [timeline status route](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/http/routes.rs#L765-L767) reports [configuration, acceptor term/history, flush and commit positions, and stream peers](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/http/routes.rs#L170-L218). Some fields are in memory. An API sample is not a durable certificate, and a numeric LSN from another history is not proof of catch-up.

**Sources:** Timeline status implementation above; [barriers](architecture-analysis.md#1-wal-head-commit-and-apply), [bootstrap](architecture-analysis.md#3-initial-state-and-catch-up), and [membership](architecture-analysis.md#4-membership-change).

## 3. Recovery and manual work

The [hosted guide](https://neon.com/docs/introduction/high-availability) describes automatic compute and page-server recovery. It does not give a self-managed operating procedure. In the local setup, plan for explicit service restarts and endpoint setup. Check the known history before admitting a rebuilt voter. Use the controller's same-target retry while joint; after finalization, finish notifications. A replacement compute should use the supported bootstrap path rather than relying on arbitrary reuse of its former data directory.

**Open measurements.** Record operator actions, elapsed time, managed components, and settings for setup, voter replacement, upgrade, and recovery. No timed Neon runs or verified rolling-upgrade procedure are available in this dossier.

**Sources:** [Voter and compute bootstrap](architecture-analysis.md#3-initial-state-and-catch-up), [controller retry and abort](architecture-analysis.md#4-membership-change), and [earlier validation limits](architecture-analysis.md#validation-and-incomplete-coverage).
