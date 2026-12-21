# Rishabhdewang/raftlab-nestjs-sequelize-pg

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919`](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/tree/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/Rishabhdewang--raftlab-nestjs-sequelize-pg`. Исходники проекта не изменялись.

## Имя repository не доказывает Raft
Unpinned application example, HEAD разрешён 2026-12-17. NestJS регистрирует auth/user/database modules; Sequelize подключается к PG, user service делает CRUD напрямую. Source/dependency search не находит RequestVote/AppendEntries/consensus runtime. `package.json` называет app `raft` и задаёт `UNLICENSED`; это не Raft+PG adapter. [Wiring](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/blob/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919/src/app.module.ts#L1-L11), [PG provider](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/blob/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919/src/core/database/database.provider.ts#L1-L28), [CRUD](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg/blob/4ea829e9b1bdf2e0efaee0bdb07f0f1bbcef9919/src/modules/user/user.service.ts#L7-L37).

Исключить из implementations. Payload/WAL mapping/durable quorum/apply/membership/snapshot/fencing/§8 не реализованы этим app path и не появляются из Sequelize. Build/npm/DB connection не выполнялись. Q1–Q20 не установлены. Вернуться при появлении protocol source.

## Доступность и лицензия

- `Rishabhdewang/raftlab-nestjs-sequelize-pg`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
