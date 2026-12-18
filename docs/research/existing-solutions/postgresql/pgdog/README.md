# pgdogdev/pgdog

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`0c361f79a14f68550fd644341da18c0fd7af7827`](https://github.com/pgdogdev/pgdog/tree/0c361f79a14f68550fd644341da18c0fd7af7827). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgdogdev--pgdog`. No upstream files changed.

## Public/closed boundary
The public AGPL PgDog code is a PostgreSQL protocol proxy/pooler/sharder. Its README links a separate Enterprise edition. Public `api/ee` contains proxy control endpoints, **not the Enterprise Raft engine**. [Boundary](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/README.md#L17-L21), [API exports](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/pgdog/src/api/ee/mod.rs#L1-L6). No public core Raft vote/log/commit implementation was established by manifest and call-site inspection; this dossier makes no claims about the private engine's correctness.

A second pinned checkout, `pgdogdev/helm-ee`, supplies deployment evidence: Raft-enabled mode creates a three-replica StatefulSet with persistent storage; default `raft.enabled=false`; the image is `ghcr.io/pgdogdev/pgdog-enterprise/control`. [Values](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/values.yaml#L1-L31), [rendering](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/templates/deployment.yaml#L1-L27), [image/runtime](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/templates/deployment.yaml#L117-L133). A PVC and three pods do not reveal entry payload, fsync, current-term commit, snapshot semantics or linkage to native PG WAL.

## What can and cannot be concluded
Public proxy code can inform PG-wire/session/routing analysis. Public charts establish a separate Enterprise control service, not a PostgreSQL WAL consensus implementation. SQL remains a backend-PG operation; whether Enterprise coordinates sequences/routing/primary decisions and with what durability must be established from its documentation or accessible engine source. Data quorum, failover fencing, rewind/bootstrap, voter changes and §8 retry/read guarantees are **unknown behind this boundary**. No speculative reconstruction from names.

Q4/Q8–Q10/Q13–Q17: retain as a closed control-plane candidate with a public deployment surface; do not score it alongside reviewed Raft engines. Read public manifests/API boundary and chart templates only, no Helm deployment, container pull, build or tests. Next: obtain authoritative interface/guarantee documentation or source access. Existing commercial-product survey remains the documentation-level reference.

## Source/license boundary

- `pgdogdev/pgdog`: public source; license evidence: [LICENSE (AGPL-3.0)](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/LICENSE).
- `pgdogdev/helm-ee`: public source; license evidence: [LICENSE (MIT)](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/LICENSE).
