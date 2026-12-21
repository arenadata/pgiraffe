# aravindgopall/libraft

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`ac6776a17aa87c7f7f2701af99972ff08cc28dea`](https://github.com/aravindgopall/libraft/tree/ac6776a17aa87c7f7f2701af99972ff08cc28dea). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/aravindgopall--libraft`. Исходники проекта не изменялись.

## Архитектура

Haskell Raft с log adapter RaftPostgresT. SQL entries содержат index, term, command, issuer, hashes. Adapter реализует read/append/delete; persistent term/vote и FSM делегированы внешнему monad. PG WAL обеспечивает local SQL durability, не является replicated payload. Имя модуля не доказывает PG-backed StableStore.

[src/Raft/Log/PostgreSQL.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs#L139-L195) [postgres/entries.sql](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/postgres/entries.sql#L2-L9)

## Протокольные находки

Follower freshness term-first, append проверяет predecessor. Пустой AppendEntries не продвигает commit follower: idle follower может не узнать решение через heartbeat. Существеннее: Leader.incrCommitIndex проверяет term последней записи, продвигая N=commitIndex+1. Figure 2 требует term(log[N]), не term вершины. Сценарий: старый N у большинства, current-term tip только на лидере; helper может преждевременно commit N — риск §5.4.2. Это контрпример по исходникам, не выполненный distributed test.

[src/Raft/Follower.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L43-L95) [src/Raft/Follower.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L105-L135) [src/Raft/Leader.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Leader.hs#L188-L219)

## Исполнение и recovery

Event loop сохраняет изменённые term/vote до actions, затем применяет committed entries. Range query PG adapter не содержит ORDER BY; suffix transport не должен полагаться на физический порядок SQL rows. Атомарная транзакция delete/append, FSM effect и durable applied progress не установлена. Fixed node config, client serial/cache и heartbeat-confirmed reads относятся к generic library; native PG promotion/rejoin/миграции PG session adapter не реализует. Таблица журнала не означает database bootstrap/snapshot.

[src/Raft.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L304-L324) [src/Raft/Log/PostgreSQL.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs#L139-L178) [src/Raft.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L548-L580)

## Проверки и применимость

Локальный source review, без Haskell build/tests. Q4/Q8/Q9: persistent interfaces нужно явно скомпоновать; Q16: application persistence отличается от log persistence. Далее: old-term majority с нереплицированным no-op, idle commit notice, переставленные SQL rows, crash при suffix replacement, recovery dedup cache. BSD3 относится к проверенной копии, доступность upstream — отдельный вопрос.

## Доступность и лицензия

- `aravindgopall/libraft`: публичные исходники; основание лицензии: [LICENSE (BSD-style)](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
