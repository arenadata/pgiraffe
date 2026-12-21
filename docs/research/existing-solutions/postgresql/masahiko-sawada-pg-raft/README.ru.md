# MasahikoSawada/pg_raft

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`320d2cb89a5a971ed2b3f9430b16a5ed20344da1`](https://github.com/MasahikoSawada/pg_raft/tree/320d2cb89a5a971ed2b3f9430b16a5ed20344da1). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/MasahikoSawada--pg_raft`. Исходники проекта не изменялись.

## Вывод

Локальная перепроверка [существующего исследования](../../masahiko-sawada-pg-raft.md): прототип выборов/расширения, не консенсус native WAL. Makefile собирает `worker.c`, `comm.c`; отдельный `raft.c` не является исполняемым путём протокола. SQL/libpq RPC передаются worker. [comm.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/comm.c#L250-L282)

## Состояние и исполнение

Term/vote columns и text entries находятся в SQL-таблицах, но updater заменяет лишь term: `replaces[2]={true}` оставляет voted_for прежним. Даже successful PG COMMIT не сохраняет новый granted vote. См. [независимое исправление](architecture-analysis.ru.md); PG restart/double-vote test не выполнялся. PG WAL через Raft не реплицируется. View с `committed` фильтрует только эти сообщения. Worker запускается при `BgWorkerStart_RecoveryFinished` и требует database connection: физическая standby в recovery не может непосредственно голосовать по этой схеме. [pg_raft.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L310-L351) [pg_raft--1.0.sql](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft--1.0.sql#L18-L32) [pg_raft.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L49-L78)

Leader proposal находится в `#ifdef UNUSED`; follower append оставляет применение полученных entries XXX-комментарием, но может вернуть success при matching predecessor. Такой ответ не доказывает persistence новой команды. Полный append/commit/apply и безопасный snapshot/membership path не установлены. [worker.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L690-L715) [worker.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L850-L920)

## Сопоставление с Figure 2

Vote требует одновременно не меньшие term и index вместо лексикографического term-first сравнения. Кандидат `(term 8,index 100)` отвергается voter `(term 7,index 150)` при остальных выполненных условиях: это ограничение liveness, само по себе не safety counterexample. Startup берёт advertised last-entry pair только из uncommitted rows, отдельно от committed progress; если есть только committed rows, tail становится invalid. [worker.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L850-L920) [worker.c](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L290-L342)

Из таблиц/RPC не следуют native SQL visibility, physical promotion, repair страниц, bootstrap и client retry/deduplication. SQL route с ReadIndex не установлен.

## Проверки и применимость

Только source review; сборка extension не выполнялась, election tests не запускались. Полезно для worker/RPC plumbing и негативных election-примеров; не доказывает решения Q1–Q10 или Q11–Q20. Далее: committed-only startup, canonical freshness, append success с payload, durable vote перед ответом. Незавершённость соответствует прототипу, не объявляется production failure.

## Доступность и лицензия

- `MasahikoSawada/pg_raft`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
