# Rishabhdewang/raftlab-nestjs-sequelize-pg

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919`](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/tree/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/Rishabhdewang--raftlab-nestjs-sequelize-pg`. No upstream files changed.

## Repository name does not establish Raft
Input's unpinned application example, HEAD resolved 2026-12-17. NestJS app registers auth/user/database modules; Sequelize opens a normal PG connection and user service executes CRUD directly. Search of source/dependencies finds no RequestVote/AppendEntries/consensus log runtime. `package.json` names the app `raft` and marks it `UNLICENSED`; this is not an implemented Raft+PG adapter. [App wiring](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/blob/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919/src/app.module.ts#L1-L11), [PG provider](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/blob/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919/src/core/database/database.provider.ts#L1-L28), [direct CRUD](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/blob/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919/src/modules/user/user.service.ts#L7-L37).

Exclude from implementation count. Payload/log/WAL mapping, durable quorum/apply, membership/snapshot, failover fencing and §8 guarantees are absent from this identified app path, not supplied by Sequelize. No build/npm scripts/database connection executed. Q1–Q20 unestablished. Revisit only when protocol source appears.

## Source/license boundary

- `Rishabhdewang/raftlab-nestjs-sequelize-pg`: public source; license evidence: no root license file identified; permission/terms not established.
