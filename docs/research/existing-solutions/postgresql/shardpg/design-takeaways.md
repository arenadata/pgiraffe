# ShardPG / pg_partdist: Architectural takeaways for PGiraffe

English | [Русский](design-takeaways.ru.md)

**Basis:** static source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## 💡 Certify physical bytes as well as positions

RDL ingress binds identity, PLSN and unfinished work; descriptor commit does not prove a separate store's bytes exist. PGiraffe can reuse an explicit recovery contract between history representations. Cost: a ParWAL payload copy in RDL, hex (two characters per byte), serialization, extra write/sync and reconciliation; actual costs were not measured. [Contract][identity], [RDL writer][rdl], [payload encoding][entry-encode].

## 💡 Separate baseline data, readiness and voting

OPEN → END_SEEN → checkpoint → COMPLETE → receipt → ACTIVE are checkable stages. ACTIVE neither grants a vote nor authorizes donor cleanup. Useful bootstrap/admission pattern; maintenance locks and transport assumptions matter. [Baseline][baseline], [proof][proof], [admission][admission].

## 💡 Publish the applied cursor after durable SQL COMMIT

The current callback flushes `XactLastCommitEnd` before advancing a shared cursor; failure fences the group. PGiraffe should explicitly join external progress with native transaction lifecycle. Idempotent replay/recovery after effect but before saved cursor remain necessary. [Callback][apply], [API][apply-api].

## ⚠️ Fail-closed COMMIT does not undo physical changes

Quorum failure may leave a relation truncate. The project marks divergence and requires baseline repair. Repair state and semantic visibility must be designed separately. [Failure][replicate].

## ⚠️ Cost of custom MVCC and multiple groups

Shard XIDs, TSO, Citus and core WAL/visibility patches introduce different semantics and maintenance surface. This is not a ready platform choice for PGiraffe's “one PG” goal. Individual mechanisms need separate applicability decisions. [Visibility][mvcc], [restriction][access], [patches][patches].

## ❓ Remaining obligations

Full concurrency composition, all DDL/forks, end-to-end data-group membership, mixed-version upgrade and every client/read outcome remain unproved. Earlier successful module tests do not certify them. [Register](source-verification.md).


## 💡 Separate term certification from fresh authority

A committed epoch/no-op certifies the current term; a new read barrier collects its own replies and rechecks term/config/floor. An absent DTX outcome additionally requires settlement of the previously captured prefix. These are separate proof obligations, not one “leader ready” flag. Cost: quorum exchanges and serialization. [Epoch][data-term], [read probe][read-probe], [decision prefix][decision-settle].

**Boundary of the earlier takeaway:** the post-COMMIT callback certifies an applied cursor after WAL flush, but ProcArray exit has already happened. This must not be described as atomic first publication of every SQL effect. [Native order][pg-callback-order].

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[apply-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L21340-L21365
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[mvcc]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L524-L595
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[proof]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3920
[rdl]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855

[data-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26332-L26414

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[decision-settle]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32256-L32298

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

**Clarification:** repair-signal durability and coverage before its installation are separate obligations. The marker has a file-sync/rename protocol but is created after an observed error; baseline temporarily blocks the relation. These conditions matter when comparing PGiraffe repair costs. [Marker][divergence-sync], [baseline][baseline-lock-scope].

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930
