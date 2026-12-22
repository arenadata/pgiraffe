# PostgreSQL-cluster user experience: configuration registry

[Русский](README.ru.md) · [Registry](README.md)

**Task 2, static study as of 2026-12-22.** Scope: more than one PG node and at least one of Patroni, etcd, Odyssey, PgBouncer. The 15 nonempty subsets of these four components are exhausted below; pooler ordering, management and modes are specified separately. This establishes subset-space completeness, not every network topology, DCS product, setting or failure.

**Main finding:** entry address, primary selection, PG session, open Tx and COMMIT certainty are independent properties. Automatic role failover does not automatically provide the rest. Costs are evaluated for specified profiles; the claim that all HA stacks are inconvenient is not assumed.

## Reading the corpus

- [Architecture overview](../architecture-overview.md) · [Task 2](../../tasks.md)
- [Settings / errors](settings.md) · [Single PG baseline](baseline.md)
- [36 scenarios / nine fields](scenario-catalog.md) · [Session compatibility](session-compatibility.md)
- [Coverage matrix](coverage-matrix.md) · [Comparison / PGiraffe requirements](comparison.md)
- [Client pain points by priority](user-pain-points.md) — 17 problems, triggering conditions, applicability matrix and PGiraffe requirements.
- [Sources / exact revisions](sources.md) · [Machine-readable sources](source-manifest.json) · [Coverage data](coverage.json)

Each dossier contains all 36 IDs, local sequences/observations, application actions, transparency properties, benefits/costs and gaps. A full scenario is read as nine shared-catalogue fields plus dossier parameters/local overrides. This normalization prevents unchanged PG semantics being rewritten inconsistently across 18 documents.

## Every component subset

| Mask | External components (PG ×3 in every row) | Status and missing function | Dossier / justified grouping |
| --- | --- | --- | --- |
| 0001 | Patroni | Without a configured DCS this profile is incomplete: get_dcs fails startup. The subset is not prohibited: embedded Raft DCS (deprecated) or another selected backend is possible. | Adding Consul changes the composition: [H0](patroni-consul-direct/user-experience.md) |
| 0010 | etcd | PG works, but no HA controller consumes DCS. | [X0](pg-etcd-unconsumed/user-experience.md) |
| 0011 | Patroni + etcd | Patroni+etcd provides automatic management; routing is separately specified. | [E](patroni-etcd-direct/user-experience.md) |
| 0100 | Odyssey | SQL access is possible; an operator changes roles, not a pooler. | [D1](pg-odyssey-manual/user-experience.md) |
| 0101 | Patroni + Odyssey | Without a configured DCS this profile is incomplete: get_dcs fails startup. The subset is not prohibited: embedded Raft DCS (deprecated) or another selected backend is possible. | Adding Consul changes the composition: [H1](patroni-consul-odyssey/user-experience.md) |
| 0110 | etcd + Odyssey | Without a consumer etcd does not appoint primary; management is manual. | [D1](pg-odyssey-manual/user-experience.md); equivalent only with unconsumed DCS, unchanged resources and client settings. |
| 0111 | Patroni + etcd + Odyssey | Patroni+etcd provides automatic management; routing is separately specified. | [F](patroni-etcd-odyssey/user-experience.md) |
| 1000 | PgBouncer | SQL access is possible; an operator changes roles, not a pooler. | [D2](pg-pgbouncer-manual/user-experience.md) |
| 1001 | Patroni + PgBouncer | Without a configured DCS this profile is incomplete: get_dcs fails startup. The subset is not prohibited: embedded Raft DCS (deprecated) or another selected backend is possible. | Adding Consul changes the composition: [H2](patroni-consul-pgbouncer/user-experience.md) |
| 1010 | etcd + PgBouncer | Without a consumer etcd does not appoint primary; management is manual. | [D2](pg-pgbouncer-manual/user-experience.md); equivalent only with unconsumed DCS, unchanged resources and client settings. |
| 1011 | Patroni + etcd + PgBouncer | Patroni+etcd provides automatic management; routing is separately specified. | [G](patroni-etcd-pgbouncer/user-experience.md) |
| 1100 | Odyssey + PgBouncer | SQL access is possible; an operator changes roles, not a pooler. | [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md) |
| 1101 | Patroni + Odyssey + PgBouncer | Without a configured DCS this profile is incomplete: get_dcs fails startup. The subset is not prohibited: embedded Raft DCS (deprecated) or another selected backend is possible. | Adding Consul changes the composition: [H3](patroni-consul-parallel/user-experience.md), [H4](patroni-consul-odyssey-pgbouncer/user-experience.md), [H5](patroni-consul-pgbouncer-odyssey/user-experience.md) |
| 1110 | etcd + Odyssey + PgBouncer | Without a consumer etcd does not appoint primary; management is manual. | [D3](pg-parallel-manual/user-experience.md), [D4](pg-odyssey-pgbouncer-manual/user-experience.md), [D5](pg-pgbouncer-odyssey-manual/user-experience.md); equivalent only with unconsumed DCS, unchanged resources and client settings. |
| 1111 | Patroni + etcd + Odyssey + PgBouncer | Patroni+etcd provides automatic management; routing is separately specified. | [I1](patroni-etcd-parallel/user-experience.md), [I2](patroni-etcd-odyssey-pgbouncer/user-experience.md), [I3](patroni-etcd-pgbouncer-odyssey/user-experience.md) |

Four rows without a selected DCS describe incomplete profiles, not architectural impossibility of PG+Patroni without etcd. Embedded Raft DCS exists but is deprecated; detailed alternative H uses Consul, while Raft DCS is not examined as a separate end-to-end stack (O5). PAT-DCS establishes startup failure without any configured backend; unconsumed-etcd equivalence is A-level deduction from no control consumer, not a colocation benchmark. Unconsumed etcd is retained as X0. Pure PG ×N without an external component fails the filter but explains X0; single PG is baseline only.

[PAT-DCS](sources.md#pat-dcs) [PAT-RAFT-DCS](sources.md#pat-raft-dcs) [PAT-RAFT-STATUS](sources.md#pat-raft-status) [ETCD-KV](sources.md#etcd-kv)

## Concrete topologies

| ID | Model | Role owner | Primary discovery / route owner | Automation and completeness |
| --- | --- | --- | --- | --- |
| X0 | [X0: PG + etcd (unconsumed DCS) — direct access](pg-etcd-unconsumed/user-experience.md) | Operator | libpq → current PG; pg1,pg2,pg3 list and read-write selector. | Roles are manual. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. |
| D1 | [D1: PG — Odyssey](pg-odyssey-manual/user-experience.md) | Operator | libpq → od-rw → PG; Odyssey TSA selects a recovery=false endpoint. | Roles are manual. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. |
| D2 | [D2: PG — PgBouncer](pg-pgbouncer-manual/user-experience.md) | Operator | libpq → pb-rw → one current PG host. An operator updates host after promotion (route M). | Roles are manual. B route M needs manual updates; this is the selected minimal model, not all deployments. |
| D3 | [D3: PG — Odyssey and PgBouncer in parallel](pg-parallel-manual/user-experience.md) | Operator | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. | Roles are manual. B route M needs manual updates; this is the selected minimal model, not all deployments. |
| D4 | [D4: PG — Odyssey → PgBouncer → PG](pg-odyssey-pgbouncer-manual/user-experience.md) | Operator | libpq → od-rw → pb1/pb2/pb3 → local PG. Each inner PgBouncer is fixed-host S; outer Odyssey TSA checks final PG. | Roles are manual. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. Composition A, interoperability remains O. |
| D5 | [D5: PG — PgBouncer → Odyssey → PG](pg-pgbouncer-odyssey-manual/user-experience.md) | Operator | libpq → pb-entry → od-rw → PG. PgBouncer is fixed to Odyssey; inner Odyssey TSA changes final PG. | Roles are manual. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. Composition A, interoperability remains O. |
| E | [E: PG + Patroni + etcd — direct access](patroni-etcd-direct/user-experience.md) | Patroni / etcd | libpq → current PG; pg1,pg2,pg3 list and read-write selector. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. |
| F | [F: PG + Patroni + etcd — Odyssey](patroni-etcd-odyssey/user-experience.md) | Patroni / etcd | libpq → od-rw → PG; Odyssey TSA selects a recovery=false endpoint. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. |
| G | [G: PG + Patroni + etcd — PgBouncer](patroni-etcd-pgbouncer/user-experience.md) | Patroni / etcd | libpq → pb-rw → one current PG host. An operator updates host after promotion (route M). | Roles via Patroni. B route M needs manual updates; this is the selected minimal model, not all deployments. |
| I1 | [I1: PG + Patroni + etcd — Odyssey and PgBouncer in parallel](patroni-etcd-parallel/user-experience.md) | Patroni / etcd | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. | Roles via Patroni. B route M needs manual updates; this is the selected minimal model, not all deployments. |
| I2 | [I2: PG + Patroni + etcd — Odyssey → PgBouncer → PG](patroni-etcd-odyssey-pgbouncer/user-experience.md) | Patroni / etcd | libpq → od-rw → pb1/pb2/pb3 → local PG. Each inner PgBouncer is fixed-host S; outer Odyssey TSA checks final PG. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. Composition A, interoperability remains O. |
| I3 | [I3: PG + Patroni + etcd — PgBouncer → Odyssey → PG](patroni-etcd-pgbouncer-odyssey/user-experience.md) | Patroni / etcd | libpq → pb-entry → od-rw → PG. PgBouncer is fixed to Odyssey; inner Odyssey TSA changes final PG. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. Composition A, interoperability remains O. |
| H0 | [H0: PG + Patroni + Consul — direct access](patroni-consul-direct/user-experience.md) | Patroni / Consul | libpq → current PG; pg1,pg2,pg3 list and read-write selector. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. |
| H1 | [H1: PG + Patroni + Consul — Odyssey](patroni-consul-odyssey/user-experience.md) | Patroni / Consul | libpq → od-rw → PG; Odyssey TSA selects a recovery=false endpoint. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. |
| H2 | [H2: PG + Patroni + Consul — PgBouncer](patroni-consul-pgbouncer/user-experience.md) | Patroni / Consul | libpq → pb-rw → one current PG host. An operator updates host after promotion (route M). | Roles via Patroni. B route M needs manual updates; this is the selected minimal model, not all deployments. |
| H3 | [H3: PG + Patroni + Consul — Odyssey and PgBouncer in parallel](patroni-consul-parallel/user-experience.md) | Patroni / Consul | Group O clients: libpq → od-rw → PG through TSA. Group B: libpq → pb-rw → PG through route M. No automatic migration between groups. | Roles via Patroni. B route M needs manual updates; this is the selected minimal model, not all deployments. |
| H4 | [H4: PG + Patroni + Consul — Odyssey → PgBouncer → PG](patroni-consul-odyssey-pgbouncer/user-experience.md) | Patroni / Consul | libpq → od-rw → pb1/pb2/pb3 → local PG. Each inner PgBouncer is fixed-host S; outer Odyssey TSA checks final PG. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. Composition A, interoperability remains O. |
| H5 | [H5: PG + Patroni + Consul — PgBouncer → Odyssey → PG](patroni-consul-pgbouncer-odyssey/user-experience.md) | Patroni / Consul | libpq → pb-entry → od-rw → PG. PgBouncer is fixed to Odyssey; inner Odyssey TSA changes final PG. | Roles via Patroni. After eligible promotion, driver/TSA selects new bindings; no frontend HA is added. Composition A, interoperability remains O. |

H uses Consul 1.22.0 API v1 with the Patroni 5.0.0 adapter. This does not equate every Consul/etcd failure or claim ZooKeeper/Kubernetes research: H0–H5 are the selected alternative DCS. Parallel and both serial orders have separate dossiers in all three control groups.

## What does not follow from the study

This is neither a speed ranking nor a recommendation to deploy chains. Runtime interoperability of selected binaries was not tested. Protocol composition is A/O, not a shipped solution claim. All O items remain in coverage/comparison. Findings imply neither universal ASYNC ACK durability nor transparent Tx failover nor inability to automate PgBouncer using an additional controller. No clusters or upstream tests were run.
