# PolarDB X-Paxos: Обзор проекта

[English](project-overview.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

**Публичный PolarDB X-Paxos/DMA связывает физический WAL PostgreSQL с отдельным consensus-position log и ожиданием внутри ядра.** В отличие от payload-ledger Dirac, обычная consensus entry указывает WAL LSN/TLI: ACK обязан удостоверять соответствующие physical bytes. Исследуется конкретный PG11.2-based fork с X-Paxos v1.9.9.8, не закрытый Parallel-RAFT.

## Состав и роли

Postmaster управляет SQL/backend/recovery и дочерним DMA-процессом с vendored C++ X-Paxos и его потоками. Data nodes хранят PGDATA; logger может принимать журнал без полного SQL state. PostgreSQL walsender/walreceiver переносят physical WAL; отдельный consensus transport передаёт descriptors/operations. Число копий descriptors само по себе не доказывает наличие user data. [Producer][producer], [receiver][wal-flush], [adapter][adapter], [roles][pm].

## Интеграция и версия

**Класс 4:** consensus wait, recovery gates и postmaster transitions встроены в core. Это не extension на штатном PG и не настройка только `synchronous_standby_names`. `configure.in` задаёт PG11.2; vendored VERSION — X-Paxos v1.9.9.8. [PG baseline][version], [engine][engine], [wait][wait-fail].

Fork также содержит distributed transaction/CSN machinery. При default compile definitions terminal status следует рассматривать через CTS/CSNLOG; `TransactionIdCommitTree` в соответствующем месте закрыт `ENABLE_DISTR_DEBUG`. Слова «native PG WAL/MVCC» здесь означают данный fork, не побайтовую/семантическую совместимость со stock PG11. [Definitions][compile], [commit][commit].

## Что сравниваем с PGiraffe

Положение commit barrier ближе к native XLogFlush, а история consensus имеет собственные index/term. Recovery/promotion и storage ACK связаны с PG core, но отдельные physical repair и metadata durability обязанности остаются. [Подробности](commit-barrier-analysis.ru.md), [реестр](source-verification.ru.md).


**Logger role:** logger может инициализироваться как consensus peer или learner; engine отдельно обрабатывает log-type leader и его auto-transfer. Это не готовность обслуживать SQL как data primary. Одновременно periodic engine stepdown не равен немедленной доставке downgrade в PG: relay имеет собственные условия. [Init][logger-init], [transfer][logger-transfer], [relay][pg-role-relay].

[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[engine]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/VERSION#L1-L1
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[producer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1418
[version]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/configure.in#L18-L34
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[wal-flush]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1495

[pg-role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327

[logger-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L896-L936

[logger-transfer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L3067-L3082
