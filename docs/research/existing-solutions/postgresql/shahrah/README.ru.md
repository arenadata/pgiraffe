# rs-alireza/shahrah

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`ac057a6c7bf45395f33e74ff47d61486bd03ddfb`](https://github.com/rs-alireza/shahrah/tree/ac057a6c7bf45395f33e74ff47d61486bd03ddfb). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/rs-alireza--shahrah`. Исходники проекта не изменялись.

## Архитектура и optional path
Rust PG-wire sharding proxy с опциональным OpenRaft topology coordination. Команды `SetTopology(TOML)` и `KeyMoved(key)` меняют routing/cache, не WAL/транзакции PG. Main запускает cluster при конфигурации, иначе topology берётся из файла. [Payload](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/types.rs#L1-L29), [startup](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/main.rs#L263-L283). `Node::start` создаёт OpenRaft storage/network, watcher принимает topology/moved-key notices. [Runtime](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/node.rs#L76-L119), [consumer](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/cluster.rs#L96-L156).

JSON image содержит vote, entries, purge boundary, FSM. Apply меняет topology/membership и flush до success; snapshot переносит metadata. [Vote](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L154-L165), [apply](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L245-L294). Но `flush` только пишет temp и делает rename: **нет file/directory fsync**. Поэтому stable state Figure 2 при power loss не следует из успешного return. [Flush](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L77-L88). Restart с потерей голоса — конкретное условие риска, здесь не воспроизведённое.

SQL маршрутизируется в независимые PG backends с собственными WAL/commit/MVCC. Consensus routing не реплицирует строки, не fences failed primary и не фиксирует атомарно cross-shard SQL. Raft membership/snapshot — proxy-control, не PG bootstrap. SQL ReadIndex/client deduplication из metadata log не следуют. Q4/Q8–Q10/Q13–Q17: полезно разделение routing/control; Q1–Q3/Q19 data safety остаётся внешним. Deep source review включает exact OpenRaft0.9.25 callbacks, reset-to-empty при load/decode failure и is_initialized как initialization status, не authority. Relocation требует первое announcement, но при failed final announcement лишь warning. Rust build/PG runtime test не выполнялись. Далее: durable recovery и relocation-crash/stale-cache tests.

## Доступность и лицензия

- `rs-alireza/shahrah`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
