# extio1/pg_leader

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`14a3e656552ec48bc07114a9d5280ba22d8e4756`](https://github.com/extio1/pg_leader/tree/14a3e656552ec48bc07114a9d5280ba22d8e4756). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/extio1--pg_leader`. Исходники проекта не изменялись.

## Эксперимент только с выборами
PGXS extension регистрирует background worker после `RecoveryFinished`. Term/leader ID находятся в shared memory, при её новой инициализации обнуляются. Есть randomized elections/heartbeats, **нет replicated log consensus и PG promotion**. Назначение лидера меняет только shared ID. [Регистрация](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L48-L77), [reset](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L95-L112), [assignment](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/node.c#L35-L41).

Follower голосует при request term выше volatile term. Candidate считает responses scalar increment без проверки term/distinct sender в этой точке. [Vote](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L192-L209), [подсчёт](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L242-L247). Restart забывает голос/term вопреки durable state Figure 2; duplicate/stale responses требуют теста. В routines нет user-data log, freshness index/term, current-term commit, FSM, snapshot, membership. Это заявленный election experiment: отсутствие SQL/WAL replication — граница scope, не дефект обещанной БД.

Native execution/WAL/replay/MVCC/commit/failover PG не изменены. Исправление применённого WAL-хвоста, PGDATA snapshot и SQL reconnect не решены. Q4: учебная проводка worker/socket elections; Q1–Q3/Q8/Q13–Q17/Q19 вне scope. Source review без PGXS build (`pg_config` недоступен) и без network/test-stand scripts. Согласование leader ID не равно безопасным выборам PG primary.

## Доступность и лицензия

- `extio1/pg_leader`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
