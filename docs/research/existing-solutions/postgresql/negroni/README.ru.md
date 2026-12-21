# jcfdeb/negroni

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc`](https://github.com/jcfdeb/negroni/tree/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/jcfdeb--negroni`. Исходники проекта не изменялись.

## Feature Raft ещё не backend
Rust HA workspace в стиле Patroni. `negroni-dcs` объявляет пустой `raft=[]`, добавляет имя в capabilities при feature, но реальная factory принимает etcd3/Kubernetes/memory и отвергает остальные schemes. В modules нет embedded Raft runtime/storage/network. [Manifest](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/Cargo.toml#L11-L29), [factory](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/src/lib.rs#L217-L248), [имя](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/src/lib.rs#L426-L440).

Ревизия — related HA candidate, **не публичный Negroni Raft engine**. External etcd3 может использовать Raft для DCS, не SQL/WAL PG. Native recovery/MVCC/WAL и HA lifecycle отделены от будущего embedded consensus. Empty feature не имеет payload/durable term/vote/commit/snapshot/membership protocol.

Bounded manifest/factory/call-site review без Cargo/tests/services (Cargo недоступен). Q4/Q8–Q10/Q13–Q17: проверка wiring против advertising; глубокий non-Raft HA вне этого прохода. SQL visibility/fencing/retry/read guarantees здесь не установлены. Вернуться при появлении backend.

## Доступность и лицензия

- `jcfdeb/negroni`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/LICENSE).
