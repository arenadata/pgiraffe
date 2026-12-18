# jcfdeb/negroni

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc`](https://github.com/jcfdeb/negroni/tree/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/jcfdeb--negroni`. No upstream files changed.

## Raft feature is not an implemented backend
Rust Patroni-style HA workspace. `negroni-dcs` declares an empty `raft=[]` feature and advertises the name when enabled, but the actual backend factory accepts etcd3, Kubernetes or memory and rejects other schemes. Its source modules contain no embedded Raft runtime/storage/network. [Manifest](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/Cargo.toml#L11-L29), [factory](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/src/lib.rs#L217-L248), [advertised name](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/src/lib.rs#L426-L440).

Therefore this revision is a related HA candidate, **not a publicly implemented Negroni Raft engine**. External etcd3 may use Raft for DCS metadata; it does not replicate PG SQL/WAL. Native PostgreSQL recovery/MVCC/WAL and HA lifecycle remain separate from any future embedded consensus. No internal payload, durable term/vote, commitment, snapshot or membership protocol can be attributed to an empty feature.

Bounded manifest/factory/call-site review, no Cargo/tests/services run (Cargo unavailable). Q4/Q8–Q10/Q13–Q17: useful proof of feature wiring versus advertising; deeper non-Raft HA research is outside this implementation pass. SQL visibility/fencing/retry/read guarantees not established here. Revisit when a real backend appears.

## Source/license boundary

- `jcfdeb/negroni`: public source; license evidence: [LICENSE (MIT)](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/LICENSE).
