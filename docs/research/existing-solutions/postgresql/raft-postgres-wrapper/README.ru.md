# tarunannapareddy/raft-postgres-wrapper

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`3977d25f93559bf5e33a0ff994dfed72670bda93`](https://github.com/tarunannapareddy/raft-postgres-wrapper/tree/3977d25f93559bf5e33a0ff994dfed72670bda93). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/tarunannapareddy--raft-postgres-wrapper`. Исходники проекта не изменялись.

## Реальная архитектура

Python Flask Raft-like wrapper над CartDAO/psycopg2. Term/log/staged/commitIdx находятся в памяти. Followers сохраняют staged commands; CartDAO в commit() исполняет только узел со status LEADER. Поэтому нет репликации PG application state на каждой FSM и нет physical-WAL Raft. Общее описание индекса command-after-consensus нужно уточнить этим ограничением.

[node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L12-L25) [node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L243-L301) [CartDAO.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/CartDAO.py#L23-L32)

## Протокол и ACK

Vote requests используют commitIdx и наличие staged вместо durable last-entry term/index; persisted votedFor отсутствует. Confirmation loop засчитывает любой HTTP response без проверки term или append-success. После нужного числа ответов лидер исполняет DAO и асинхронно уведомляет followers. Нет эквивалента predecessor term/index, durable matching prefix и current-term commit rule Figure 2. Ответ более высокого term может засчитываться; его «majority» нельзя считать установленным consensus.

[node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L60-L101) [node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L167-L200) [node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L234-L281) [server.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/server.py#L55-L60)

## Recovery, клиент и применимость

PG сохраняет local DAO commits нативными транзакциями, не consensus state. Restart обнуляет progress; catch-up отправляет только последнюю запись без state snapshot. Peer list статический; durable membership, serial/result dedup и fresh-read quorum barrier не установлены. Native PG sessions/replay вне wrapper. Flask/PG cluster не запускался. AST harness выполнил реальные spread_update/commit с transport/DAO doubles: truthy rejection засчитывается как confirmation, follower не вызывает DAO, DAO failure следует за cursor advancement. Негативный пример Q4/Q8/Q9/Q15/Q16 и §8, не crash-safe cluster. Сетевые/PG tests higher-term reply, follower contents, restart и lost-reply create_cart не выполнены.

[node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L117-L129) [server.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/server.py#L10-L40)

## Доступность и лицензия

- `tarunannapareddy/raft-postgres-wrapper`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
