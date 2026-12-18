# Native SyncRep, MVCC и crash recovery: выполненный эксперимент

[English](native-syncrep-boundaries.md) | Русский

2026-12-18. **PostgreSQL 17.6**, официальный container image с digest `postgres@sha256:f3bd19c606e442c3d7bdfa8002e03fe260a1023351e0ea4598032022b68dd6e3`; Debian 17.6-2.pgdg12+1, x86_64. Проверяется штатное поведение PG, **не реализация и не корректность Raft**.

## Условия и результат

В изолированной internal Docker network работали временные primary A и physical standby B. Host ports и пользовательские сервисы не затрагивались. На A: `synchronous_commit=on`, `synchronous_standby_names='ANY 2 (b,c)'`; подключена только b. Отсутствие c намеренно не позволяет выполнить настроенное условие. Это проверка условия, не алгоритма выборов или membership. Таблица `proof(id integer primary key)` создана до включения ожидания.

| Шаг | Новый snapshot A | Новый snapshot B | Исход writer |
| --- | --- | --- | --- |
| Insert row1/COMMIT; подтверждён wait_event=SyncRep | row1 отсутствует | row1 присутствует после replay | Ожидает настроенный набор remote ACK |
| `pg_cancel_backend` ожидающего writer | row1 присутствует | Уже присутствует | Warning о local commit/неподтверждённой репликации; psql возвращает COMMIT, status0 |
| B остановлен; insert row2/COMMIT на A; SyncRep подтверждён | row2 отсутствует | B остановлен | Ожидание без подключённых standby |
| SIGKILL A; restart того же PGDATA без B | row2 присутствует | B остановлен | Writer connection прервано (docker exec status137); success не установлен |

Первое сравнение подтверждает независимость публикации physical standby от ожидающего primary и задержку обычной primary publication. Cancellation и local crash recovery — отдельные пути выхода из этой задержки. У второго commit WAL уже локально flushed; restart PGDATA воспроизводит локальное решение. Окончательная распределённая история в эксперименте не выбирается.

## Воспроизведение и ограничения

[Скрипт](native_syncrep_probe.py), [JSON-наблюдения](native-syncrep.json), [успешный вывод](native-syncrep.log). Запускать только в изолированной исследовательской среде с Docker и указанным image: `python3 native_syncrep_probe.py`. Скрипт создаёт собственные containers/network, проверяет результаты и в `finally` удаляет только свои containers/anonymous volumes/network. Результаты пишутся рядом со скриптом; исследование запускало копию из внешнего cache.

Три первых попытки завершились на настройке стенда и сохранены: [первая](native-syncrep-first-attempt.log), [вторая](native-syncrep-second-attempt.log), [третья](native-syncrep-third-attempt.log). Readiness первоначально принимал временный socket-only initialization server Docker image; TCP readiness исключает его. Каталогу standby требовался явный mode0700. Для ограниченного времени basebackup выбран fast checkpoint. В успешной попытке assertions visibility/crash не ослаблялись. Это исправления стенда, не PG или Raft.

SIGKILL — crash процесса/container, не потеря persistent storage и не power loss. Не проверялись failover, fork timeline, rewind, quorum certificate, application retry и prepared transactions. Результат подтверждает [различие native границ](../pg-integration-boundaries.ru.md): **primary publication, standby replay, local durability и authoritative history требуют отдельных контрактов**. Из него не следуют ни «всё видно во время sync wait», ни «native sync wait уже даёт все гарантии Raft».
