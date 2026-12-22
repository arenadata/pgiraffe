# Patroni with the built-in Raft DCS

English | [Русский](README.ru.md)

Patroni is a control-plane baseline. Its deprecated built-in Raft distributed configuration store (DCS) replicates control commands. PostgreSQL streams WAL separately.

- [Project overview](project-overview.md): scope, versions and comparison baselines.
- [Analysis brief](analysis-brief.md): seven short answers. [Adoption](adoption.md): setup, migration and warehouse checks.
- [Architecture overview](architecture-overview.md): control, WAL and client paths.
- [Architecture analysis](architecture-analysis.md): six detailed answers, transitions and evidence limits.
- [User experience](user-experience.md): endpoint, session, transaction and retry behavior.
- [Administrator experience](admin-experience.md): setup, diagnosis and recovery.
- [Design takeaways](design-takeaways.md): what to reuse, reject and verify for pgiraffe.
- [Experiments](experiments.md): prior results and planned failure tests.
- [Original Patroni study](../../patroni.md): general Patroni baseline, including authority and native PostgreSQL behavior.

**Basis:** source review, 2026-12-17; [`b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab`](https://github.com/patroni/patroni/tree/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab). No upstream files changed.

**Update 2026-12-18:** Quorum resolver/catch-up and interrupted transitions traced; 19 pinned author unit tests passed. Exact allowed dependency floor PySyncObj0.3.8 was inspected and a real-journal restart double-vote harness reproduced forgotten vote state. This is not a claim about every current installed dependency or a Patroni cluster split brain.

## Architecture
Patroni's optional Python Raft DCS uses PySyncObj to replicate a TTL/CAS key-value store. PG SQL and physical WAL do not enter that log. The Raft leader, DCS leader-key holder and PostgreSQL primary are distinct roles. `KVStoreTTL` is actually constructed with `.journal`, `.dump`, dynamic membership and manual ticking. [Storage configuration](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L168). The exact allowed PySyncObj0.3.8 floor was separately reviewed as described above; installed-version durability remains a deployment-specific question. Neither dependency nor CAS proves data-plane consensus.

```text
Patroni leader/config/sync keys -> PySyncObj journal + dump
SQL -> stock PG WAL -> native streaming -> optional sync ACK
HA loop -> DCS lock + candidate policy -> promote/stop/rewind
```

Leader acquisition is a replicated set-if-absent with TTL, renewal requires the prior owner; `/sync` updates are version-CAS. Expiration is a replicated deletion checked against the exact previous value, not an unconditional local follower mutation. [Leader/sync APIs](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L479-L521), [expiry](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L293-L313). DCS snapshots contain keys, not PGDATA; new PG nodes require clone/backup/WAL. Raft membership does not automatically confer PG failover eligibility.

## Data quorum and visibility
`process_sync_replication` separates quorum and priority synchronous policy. Quorum mode orders changes to preserve overlap between possible WAL ACK sets and promotion evidence. Either PostgreSQL or `/sync` can change first, depending on the [quorum transition](architecture-analysis.md#data-eligibility-is-independent-of-dcs-elections). In priority mode, Patroni removes departing candidates from `/sync` before changing PostgreSQL and publishes new candidates after confirmation. [Priority transition code](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1154-L1184). [Promotion eligibility](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1874-L1886) is separate from the DCS lock.

Native `SyncRepWaitForLSN`, walsender/receiver, MVCC and replay are unchanged. Async mode permits acknowledged transaction loss; sync modes depend on session settings and the correct candidate policy. No data Raft commit-index/apply barrier is added. Native synchronous COMMIT normally waits before primary ProcArray removal; this existing publication ordering must be distinguished from cancellation/restart and independent standby replay ([details](../pg-integration-boundaries.md)). A physical follower can replay received WAL before any DCS record certifies it.

## Authority, recovery and client
Demotion has distinct fast/offline/immediate modes, triggers divergent-history checks and handles in-flight restart tasks. Watchdog keepalive is tied to successful lock renewal, rather than a blanket guarantee against all pauses. Rewind uses native `pg_rewind`, including missing-WAL restore options. [Demotion](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1904-L1941), [watchdog](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L435-L461), [rewind](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/rewind.py#L467-L505). Existing PG sockets/transactions do not migrate through a DCS change. Routing, reconnect and deduplicated retry need a client/proxy layer; §8 is not implemented for SQL by the metadata FSM.

## Source/license boundary

- `patroni/patroni`: public source; license evidence: [LICENSE (MIT)](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/LICENSE).
