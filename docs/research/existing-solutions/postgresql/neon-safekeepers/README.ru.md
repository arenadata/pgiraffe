# neondatabase/neon

**Независимая перепроверка:** уточнены cancel/COMMIT semantics, проверка basebackup LSN против выбранной history и all-online условие основного bootstrap-sync пути. Term boundary не требует отдельного native WAL no-op. Retention hold прослежен с ранней cleanup-границей до создания context. [Цепочки и условия](commit-barrier-analysis.ru.md).

**Глубокая перепроверка, 2026-12-18:** Acceptor restart теперь прослежен через startup syncfs и retry-before-write truncation; pull bootstrap включает synced temporary files, validation и durable directory publication. Quorum feedback связан с native SyncRep; compute/pageserver publication, retention и полный membership lifecycle остаются частичными.

[Подробный архитектурный разбор](architecture-analysis.ru.md): цепочки, состояние, crash windows и ответы Q1–Q20.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-18; [`fa504217c61bbcaf5c512d75830564541f917f8f`](https://github.com/neondatabase/neon/tree/fa504217c61bbcaf5c512d75830564541f917f8f). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/neondatabase--neon`. Исходники проекта не изменялись.

## Scope и топология
**Paxos-derived WAL consensus analogue, не vanilla Raft.** PG compute запускает walproposer; safekeepers хранят raw physical WAL и durable control file с term/generation/history. Pageserver получает committed WAL и материализует page history. Второго replicated SQL-command payload log нет: согласуются WAL bytes/LSNs/term boundaries. Это pinned-source дополнение к [исследованию коллеги](../../neon.md).

```text
SQL compute -> WAL proposer -> safekeeper WAL quorum + control metadata
                                           -> committed WAL -> pageserver
```

## Проверенный election/append/commit path
Vote сначала flush уже полученного WAL, затем сохраняет больший term **до** выдачи голоса; возвращает flush LSN/term history. ProposerElected сверяет highest common history point, запрещает truncate committed WAL и удаляет несовместимый хвост **WAL storage**. Safekeeper не PG SQL executor с dirty heap pages. [Vote](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088), [history](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1166), [truncate](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1175-L1205).

Append отвергает несовместимые generation/term/nonsequential writes, пишет WAL/flush до required-flush response. Есть no-flush batching; feedback опирается на actual flush, не receipt. [Append](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1293-L1326), [write/flush](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1348-L1374). Control persistence делает durable rename, но есть no-sync mode: flags существенны. [Store](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230).

Quorum position walproposer игнорирует ACK ниже current term-start LSN. Generation-based joint config считает quorum каждого состава и берёт минимум, когда нужны оба. Это релевантно §5.4.2/§6, но не делает протокол идентичным Raft. [Расчёт](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035). Normal serving safekeeper ограничен commit LSN, recovery serving может идти до flush LSN. [Граница](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L735).

## PG boundary, repair, клиент
Safekeeper durability не означает SQL execution. Compute исполняет SQL до WAL agreement, pageserver materialization получает committed WAL. Ниже прослежены walproposer feedback и обычный COMMIT/ProcArray primary. **Полная композиция SQL-чтений, смены роли и crash recovery остаётся открытой**; исполнение до согласования не означает MVCC-публикацию до согласования. Truncate safekeeper не требует heap undo на нём; compute replacement/basebackup — другой lifecycle. Term history отличается от одного PG TLI.

Membership generation/history/horizon retention сложнее fixed-node модели. Raft InstallSnapshot SQL state не является bootstrap. Connection/proxy migration/idempotent retry отделены от accepted WAL, потерянный COMMIT response остаётся ambiguous без operation identity/outcome.

## Проверка и PGiraffe
Source review охватывает vote/elected/append, обычный SyncRep feedback, startup syncfs, interrupted truncation и acceptor pull installation. Rust/patched-PG build, авторские тесты и Neon services не запускались. Полные compute/pageserver publication, generation changes и retention failure paths остаются частичными.

Q1–Q4/Q8–Q10/Q13–Q17/Q19: полезны **WAL + metadata**, durable-before-vote, term-history recovery, current-term threshold, separate committed materialization. Это не доказательство возможности откатить heap обычной standby удалением уже replayed WAL.

## Перепроверка: quorum feedback связан со штатным синхронным COMMIT

`walprop_pg_process_safekeeper_feedback` передаёт quorum `commitLsn` как write/flush feedback, а pageserver `disk_consistent_lsn` — как apply feedback. Вызов `ProcessStandbyReply` обновляет walsender state и вызывает `SyncRepReleaseWaiters`. Promotion настраивает `synchronous_standby_names=walproposer`. Обычный SQL commit ждёт **штатный SyncRep с синтетической quorum standby**, а не новый SQL FSM. [Feedback](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2203), [настройка](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L90-L105), [штатный обработчик](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/walsender.c#L2109-L2190).

Точный PG16 gitlink — `a42351fcd41ea01edede1daed65f651e838988fc`: в предыдущем проходе загружены три файла; текущий разбор использует отдельную полную копию этой зависимости без изменения оригинальных gitlinks. `RecordTransactionCommit` ждёт до `ProcArrayEndTransaction`. Поэтому «compute сначала исполняет SQL» не означает «обычное чтение primary видит синхронный commit до quorum». [Ожидание](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1504-L1515), [публикация](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L2261-L2291). Текущий разбор дополнительно прослеживает отмену/настройки, compute bootstrap и публикацию pageserver; полная SQL-read authority композиция остаётся открытой; см. [границы PG](../pg-integration-boundaries.ru.md).

## Доступность и лицензия

- `neondatabase/neon`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/LICENSE).

## Полное досье: статический разбор 2026-12-22

Подготовлены RU/EN пары по общей рамке шести вопросов и продуктовым принципам. Это source analysis; новые сборки/тесты/эксперименты не выполнялись. Ранее сохранённые артефакты и даты не меняются.

**Neon отделяет PostgreSQL compute от согласуемого WAL и от хранения страниц.** Walproposer передаёт physical WAL safekeepers; их Paxos-derived протокол выбирает историю и даёт quorum LSN. Pageserver получает разрешённый поток и хранит версии страниц; в настроенной synchronous ветви native SyncRep связывает ответ SQL COMMIT с quorum feedback. Это не реализация Figure 2 Raft один к одному.

- [project-overview](project-overview.ru.md)
- [analysis-brief](analysis-brief.ru.md)
- [architecture-overview](architecture-overview.ru.md)
- [architecture-analysis](architecture-analysis.ru.md)
- [commit-barrier-analysis](commit-barrier-analysis.ru.md)
- [source-verification](source-verification.ru.md)
- [user-experience](user-experience.ru.md)
- [admin-experience](admin-experience.ru.md)
- [design-takeaways](design-takeaways.ru.md)
