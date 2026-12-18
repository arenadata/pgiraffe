# armantarkhanian/pg-raft


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`270dcdbe8700f88c6fe090575a91e227b8ceb56d`](https://github.com/armantarkhanian/pg-raft/tree/270dcdbe8700f88c6fe090575a91e227b8ceb56d). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/armantarkhanian--pg-raft`. No upstream files changed.

**Update 2026-12-18:** Verified identical store.rs plus distinct supervisor behavior: this0.7.2 pin lacks newer adoption/post-repoint timeline probing and uses the older watchdog path. Shared storage does not transfer0.7.7 supervisor behavior. No build/runtime test; complete branch safety and host-pause behavior remain partial.

## HyperionDB family, not dirac WAL Raft
The input named this alias without pinning a commit; HEAD resolved on 2026-12-17 is the revision above. It is `pg_replica` version **0.7.2**, versus **0.7.7** in the separately pinned HyperionDB review. Local comparison finds `src/store.rs` byte-identical but different supervisor/failover/runtime sources. Do not treat the family as one identical tree.

Actual runtime creates OpenRaft with persistent control adapters; command is `Decision {seq,primary}`, and candidate selection uses scalar LSN/role/ID. [Construction](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/raft_node.rs#L53-L82), [command/ranking](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/failover.rs#L34-L49). Fencing preserves outstanding sync waits, sets default read-only, configures sync names and unfences in that order. [Actions](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L532-L600). It does not insert SQL/WAL into Raft. Durable JSON vote/log/FSM/snapshot behavior is shared with the byte-identical [HyperionDB store review](../hyperiondb/README.md).

Native PG streaming/MVCC, script-based rejoin and lease/contact assumptions remain separate from control-log consensus. Default-read-only is not by itself proof against an existing read-write transaction or direct privileged override. No SQL ReadIndex/dedup/session migration established. Q4/Q8–Q10/Q13–Q17: relevant fork delta; native-WAL Q1–Q3 and visibility Q16–Q20 not solved by the alias.

## Source/license boundary

- `armantarkhanian/pg-raft`: public source; license evidence: [LICENCE (AGPL-3.0)](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/LICENCE).

**Helper source recheck:** shipped rejoin/watchdog helpers are now traced. Inplace stop failure is ignored; failed rewind can enter destructive reclone; final start failure may be masked by logging. Watchdog attempts read-only/reload, with no confirmed process/backend fence. Deployed helper settings remain unknown. [Trace](architecture-analysis.md).
