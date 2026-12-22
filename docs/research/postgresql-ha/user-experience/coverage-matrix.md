# User-scenario coverage matrix

[Русский](coverage-matrix.ru.md) · [Registry](README.md)

**648 pairs = 18 topologies × 36 scenarios.** A is a causal deduction under selected conditions; V/A adds a selected mode/route; A/O combines established behavior with an open boundary; O is incomplete compositional evidence; N is reasoned nonapplicability in the dossier. This is static coverage, not 648 executed tests or a proof of every outcome.

## manual

| ID | [X0](pg-etcd-unconsumed/user-experience.md) | [D1](pg-odyssey-manual/user-experience.md) | [D2](pg-pgbouncer-manual/user-experience.md) | [D3](pg-parallel-manual/user-experience.md) | [D4](pg-odyssey-pgbouncer-manual/user-experience.md) | [D5](pg-pgbouncer-odyssey-manual/user-experience.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [U01](scenario-catalog.md#u01) | A | A | A | A | A/O | A/O |
| [U02](scenario-catalog.md#u02) | A | A | A | A | A | A |
| [U03](scenario-catalog.md#u03) | N | A | A | A | A | A |
| [U04](scenario-catalog.md#u04) | A | A | A | A | A | A |
| [U05](scenario-catalog.md#u05) | A | A | A | A | A | A |
| [U06](scenario-catalog.md#u06) | A | A | A | A | A | A |
| [U07](scenario-catalog.md#u07) | A | A | A | A | A/O | A/O |
| [U08](scenario-catalog.md#u08) | A | A | A | A | A/O | A/O |
| [U09](scenario-catalog.md#u09) | A | A | A | A | A | A |
| [U10](scenario-catalog.md#u10) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U11](scenario-catalog.md#u11) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U12](scenario-catalog.md#u12) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U13](scenario-catalog.md#u13) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U14](scenario-catalog.md#u14) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F01](scenario-catalog.md#f01) | A | A | A | A | A | A |
| [F02](scenario-catalog.md#f02) | A | A | A | A | A | A |
| [F03](scenario-catalog.md#f03) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F04](scenario-catalog.md#f04) | N | A | A | A | A | A |
| [F05](scenario-catalog.md#f05) | N | A | A | A | A/O | A/O |
| [F06](scenario-catalog.md#f06) | N | N | N | N | N | N |
| [F07](scenario-catalog.md#f07) | A | N | N | N | N | N |
| [F08](scenario-catalog.md#f08) | A | A | A | A | A | A |
| [F09](scenario-catalog.md#f09) | N | A | A | A | A | A |
| [F10](scenario-catalog.md#f10) | A | A | A | A | A | A |
| [F11](scenario-catalog.md#f11) | N | N | N | N | N | N |
| [F12](scenario-catalog.md#f12) | N | N | N | N | N | N |
| [F13](scenario-catalog.md#f13) | A | A | A | A | A | A |
| [F14](scenario-catalog.md#f14) | A | A | A | A | A | A |
| [F15](scenario-catalog.md#f15) | A | A | A | A | A | A |
| [C01](scenario-catalog.md#c01) | A | A | A | A | A | A |
| [C02](scenario-catalog.md#c02) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C03](scenario-catalog.md#c03) | A | A | A | A | A | A |
| [C04](scenario-catalog.md#c04) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C05](scenario-catalog.md#c05) | A | A | A | A | A | A |
| [X01](scenario-catalog.md#x01) | N | N | N | N | N | N |
| [X02](scenario-catalog.md#x02) | N | N | N | A | A/O | A/O |

## etcd

| ID | [E](patroni-etcd-direct/user-experience.md) | [F](patroni-etcd-odyssey/user-experience.md) | [G](patroni-etcd-pgbouncer/user-experience.md) | [I1](patroni-etcd-parallel/user-experience.md) | [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md) | [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [U01](scenario-catalog.md#u01) | A | A | A | A | A/O | A/O |
| [U02](scenario-catalog.md#u02) | A | A | A | A | A | A |
| [U03](scenario-catalog.md#u03) | N | A | A | A | A | A |
| [U04](scenario-catalog.md#u04) | A | A | A | A | A | A |
| [U05](scenario-catalog.md#u05) | A | A | A | A | A | A |
| [U06](scenario-catalog.md#u06) | A | A | A | A | A | A |
| [U07](scenario-catalog.md#u07) | A | A | A | A | A/O | A/O |
| [U08](scenario-catalog.md#u08) | A | A | A | A | A/O | A/O |
| [U09](scenario-catalog.md#u09) | A | A | A | A | A | A |
| [U10](scenario-catalog.md#u10) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U11](scenario-catalog.md#u11) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U12](scenario-catalog.md#u12) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U13](scenario-catalog.md#u13) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U14](scenario-catalog.md#u14) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F01](scenario-catalog.md#f01) | A | A | A | A | A | A |
| [F02](scenario-catalog.md#f02) | A | A | A | A | A | A |
| [F03](scenario-catalog.md#f03) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F04](scenario-catalog.md#f04) | N | A | A | A | A | A |
| [F05](scenario-catalog.md#f05) | N | A | A | A | A/O | A/O |
| [F06](scenario-catalog.md#f06) | A | A | A | A | A | A |
| [F07](scenario-catalog.md#f07) | A | A | A | A | A | A |
| [F08](scenario-catalog.md#f08) | A | A | A | A | A | A |
| [F09](scenario-catalog.md#f09) | N | A | A | A | A | A |
| [F10](scenario-catalog.md#f10) | A | A | A | A | A | A |
| [F11](scenario-catalog.md#f11) | A | A | A | A | A | A |
| [F12](scenario-catalog.md#f12) | A | A | A | A | A | A |
| [F13](scenario-catalog.md#f13) | A | A | A | A | A | A |
| [F14](scenario-catalog.md#f14) | A | A | A | A | A | A |
| [F15](scenario-catalog.md#f15) | A | A | A | A | A | A |
| [C01](scenario-catalog.md#c01) | A | A | A | A | A | A |
| [C02](scenario-catalog.md#c02) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C03](scenario-catalog.md#c03) | A | A | A | A | A | A |
| [C04](scenario-catalog.md#c04) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C05](scenario-catalog.md#c05) | A | A | A | A | A | A |
| [X01](scenario-catalog.md#x01) | O | O | O | O | O | O |
| [X02](scenario-catalog.md#x02) | N | N | N | A | A/O | A/O |

## consul

| ID | [H0](patroni-consul-direct/user-experience.md) | [H1](patroni-consul-odyssey/user-experience.md) | [H2](patroni-consul-pgbouncer/user-experience.md) | [H3](patroni-consul-parallel/user-experience.md) | [H4](patroni-consul-odyssey-pgbouncer/user-experience.md) | [H5](patroni-consul-pgbouncer-odyssey/user-experience.md) |
| --- | --- | --- | --- | --- | --- | --- |
| [U01](scenario-catalog.md#u01) | A | A | A | A | A/O | A/O |
| [U02](scenario-catalog.md#u02) | A | A | A | A | A | A |
| [U03](scenario-catalog.md#u03) | N | A | A | A | A | A |
| [U04](scenario-catalog.md#u04) | A | A | A | A | A | A |
| [U05](scenario-catalog.md#u05) | A | A | A | A | A | A |
| [U06](scenario-catalog.md#u06) | A | A | A | A | A | A |
| [U07](scenario-catalog.md#u07) | A | A | A | A | A/O | A/O |
| [U08](scenario-catalog.md#u08) | A | A | A | A | A/O | A/O |
| [U09](scenario-catalog.md#u09) | A | A | A | A | A | A |
| [U10](scenario-catalog.md#u10) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U11](scenario-catalog.md#u11) | V/A | V/A | V/A | V/A | A/O | A/O |
| [U12](scenario-catalog.md#u12) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U13](scenario-catalog.md#u13) | V/A | V/A | V/A | V/A | V/A | V/A |
| [U14](scenario-catalog.md#u14) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F01](scenario-catalog.md#f01) | A | A | A | A | A | A |
| [F02](scenario-catalog.md#f02) | A | A | A | A | A | A |
| [F03](scenario-catalog.md#f03) | V/A | V/A | V/A | V/A | V/A | V/A |
| [F04](scenario-catalog.md#f04) | N | A | A | A | A | A |
| [F05](scenario-catalog.md#f05) | N | A | A | A | A/O | A/O |
| [F06](scenario-catalog.md#f06) | A | A | A | A | A | A |
| [F07](scenario-catalog.md#f07) | A | A | A | A | A | A |
| [F08](scenario-catalog.md#f08) | A | A | A | A | A | A |
| [F09](scenario-catalog.md#f09) | N | A | A | A | A | A |
| [F10](scenario-catalog.md#f10) | A | A | A | A | A | A |
| [F11](scenario-catalog.md#f11) | A | A | A | A | A | A |
| [F12](scenario-catalog.md#f12) | A | A | A | A | A | A |
| [F13](scenario-catalog.md#f13) | A | A | A | A | A | A |
| [F14](scenario-catalog.md#f14) | A | A | A | A | A | A |
| [F15](scenario-catalog.md#f15) | A | A | A | A | A | A |
| [C01](scenario-catalog.md#c01) | A | A | A | A | A | A |
| [C02](scenario-catalog.md#c02) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C03](scenario-catalog.md#c03) | A | A | A | A | A | A |
| [C04](scenario-catalog.md#c04) | V/A | V/A | V/A | V/A | V/A | V/A |
| [C05](scenario-catalog.md#c05) | A | A | A | A | A | A |
| [X01](scenario-catalog.md#x01) | O | O | O | O | O | O |
| [X02](scenario-catalog.md#x02) | N | N | N | A | A/O | A/O |

## Meaning of groupings

Subsets with etcd consumed by neither application nor controller are grouped only for SQL/role behavior under equal resources. Indirect colocation effects are not assumed zero or measured. Four Patroni-without-configured-DCS profiles are incomplete; another backend within the same named subset remains possible. Embedded Raft DCS is deprecated and outside detailed dossiers; H adds concrete Consul and changes the subset. Serial orders and parallel layouts are never merged.

## Open questions and closure evidence

| O | Question | Established part | Still needed |
| --- | --- | --- | --- |
| O1 | Serial interoperability | S/S temporal affinity follows from two bindings; inner errors propagate outward | Complete traces/upstream fixtures for Cancel, startup/GUC, prepared invalidation and COPY in both orders; no general binary-compatibility verdict without them |
| O2 | Complete session virtualization | Tracked GUCs, protocol caches and backend-local resources established | Every GUC/SET ROLE/savepoint/rollback/extension combination; arbitrary state is not declared supported |
| O3 | RTO and exact transport errors | Timers/message origins established, including PG/pooler/libpq | Actual delays, OS/TCP timers and driver mappings; settings do not imply an absolute bound |
| O4 | Every combined failure | Authority, WAL durability and routing separated | Formal/trace-based verification of selected interleavings; no exhaustive global safety proof |
| O5 | Other DCS/deployments | H is pinned to Consul server/Patroni adapter | Deprecated Raft DCS, ZooKeeper, Kubernetes, managed services and complete HAProxy/VIP compositions need separate end-to-end analysis |
| O6 | Odyssey statement pooling / pipeline | Parser accepts P; detach timing is visible | Complete Tx-block/pipeline/error-recovery contract; identical mode names do not prove PgBouncer equivalence |

**Unmeasured values are not disguised as completed checks.** Every N has a local reason, every V/A a selected condition, every A/O an explicit boundary; a dossier is not production certification.
