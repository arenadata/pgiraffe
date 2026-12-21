# omnigres/omnigres

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`4f03ed48fdee1f4c7b9bccccf20a643cdae1f371`](https://github.com/omnigres/omnigres/tree/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/omnigres--omnigres`. No upstream files changed.

## No public Raft module established
Inspected root/extension build discovery and searched tracked source for Raft/consensus module names, APIs and protocol state. The pinned checkout supplies PostgreSQL extension infrastructure but **no identified buildable Raft module or active consensus adapter**. [Build entry](https://github.com/omnigres/omnigres/blob/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371/CMakeLists.txt#L1-L18). Incidental dependency filenames such as release-drafter are not protocol evidence.

Consequently there is no verified entry payload, durable term/vote, commit/apply boundary, log-to-WAL mapping or consensus membership/snapshot/client path to compare. This is a source-availability boundary, not a claim that extension infrastructure cannot host such a system. Q1–Q20 remain unestablished for a hypothetical Raft component.

Bounded source/build check, no build/tests/services. Keep only as a related extension ecosystem candidate. Any separately published/private branch must be supplied and pinned before being described as an implementation; no hidden engine inferred.

## Source/license boundary

- `omnigres/omnigres`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/omnigres/omnigres/blob/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371/LICENSE).
