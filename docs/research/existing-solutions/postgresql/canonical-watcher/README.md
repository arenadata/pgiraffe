# canonical/postgresql-watcher-operator

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6`](https://github.com/canonical/postgresql-watcher-operator/tree/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/canonical--postgresql-watcher-operator`. No upstream files changed.

## Patroni witness packaging, no second consensus engine
The input had no pinned revision; the recorded HEAD was resolved on 2026-12-17. This Juju operator manages a **Patroni raft-controller process without PostgreSQL** as an additional control vote for small PG deployments. Python invokes systemd; the service template launches the snap's `patroni-raft-controller`, not a new local Raft implementation. [Management source](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/src/raft_controller.py#L83-L126), [actual executable](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/templates/watcher.service.j2#L6-L16).

The controller's persistent control directory/configuration and PySyncObj utility API concern DCS quorum. A witness has **no PG WAL copy** and cannot count toward data durability just because it votes on leadership. Journal/dump, membership and protocol semantics belong to the packaged Patroni version. Database bootstrap/rewind, data eligibility, native sync policy, primary fencing and client outcomes remain that HA deployment's separate proof obligations. Health SQL (`SELECT 1`) is not a committed-prefix certificate or SQL ReadIndex.

Bounded packaging/call-path review, no charm hooks, systemd changes, deployments or tests executed. Q4/Q8–Q10/Q13–Q17: explicit demonstration that **control voter != data replica**; common architecture in [Patroni](../patroni-raft/README.md). Snap revisions are now pinned in the update below; mapping their internal Patroni/PySyncObj sources remains unavailable, so exact fixes from the separate Patroni checkout cannot be transferred.

## Source/license boundary

- `canonical/postgresql-watcher-operator`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/LICENSE).

## Pinned packaging boundary, 2026-12-18

`refresh_versions.toml` pins charmed-postgresql workload 16.16 and architecture-specific snap revisions: x86_64 464, aarch64 466. `_install_snap_package` reads this file when no explicit revision is supplied, installs that revision and holds it; refresh can supply another revision. This closes the earlier claim that the package revision was unspecified. It does **not** map the packaged Patroni/PySyncObj to the separately checked-out Patroni SHA. Snap contents were not fetched or executed. [Package pins](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/refresh_versions.toml#L1-L11), [installation](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/src/charm.py#L244-L278).

The controller uses persistent files under the snap common directory and systemd service restart, not PostgreSQL data storage. An extra vote can restore control quorum for two database nodes but cannot acknowledge WAL. On witness restart, journal/dump reconstruction belongs to the packaged library. Removing its directory is a consensus-state reset, not a PG clone. No charm hooks, systemd mutation or deployment test executed. This is a sufficient packaging boundary; a separate empty engine analysis is intentionally not created.
