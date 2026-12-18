# pgElephant/pgraft

[English](README.md) | Русский

Углублённая проверка выполнила exact etcd Ready lifecycle: без Advance повторной выдачи Ready нет. Persistence-failure return не содержит explicit retry; предположение automatic retry неверно. См. разбор и experiment artifacts.

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`bc816afee21018a6836356fcc8d2cbf44753be54`](https://github.com/pgElephant/pgraft/tree/bc816afee21018a6836356fcc8d2cbf44753be54). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgElephant--pgraft`. Исходники проекта не изменялись.

## Архитектура и реальный scope

C PGXS extension и Go bridge к etcd Raft v3.6.0. Консенсус относится к собственному entry/KV API. Worker получает shared-memory access и стартует при consistency, но не имеет database connection/transaction. JSON KV apply предусмотрен; SQL для non-JSON entries явно отклоняется. SPI-код за этим guard не делает application tables реплицируемыми. [src/pgraft.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L199-L209) [src/pgraft_apply.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_apply.c#L70-L107)

```text
SQL API расширения -> Go Propose -> etcd Raft Ready
 -> JSON persistence + peer messages -> C apply queue -> shared-memory KV
native SQL/WAL PostgreSQL остаётся отдельным механизмом
```

## Persistence и интеграция библиотеки

Ready сначала сохраняет snapshot, entries и HardState, затем отправляет messages, применяет и вызывает Advance. JSON writer синхронизирует файл и каталог после replacement. Это собственный storage вокруг `MemoryStorage`, не persistence всего etcd server. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L395-L416)

**Recovery:** `NewPersistentStorage` логирует любую ошибку load/decode и продолжает с пустым state. Voter может забыть обещанный term, если отдельный admission fence не запретит запуск. Проверить corrupted/truncated state при живом кластере. При Ready persistence failure код возвращается без Advance; явного повтора сохранённого Ready в цикле не видно. Harness настоящего etcd3.6.0 подтвердил отсутствие redelivery до Advance; требуется explicit retry path. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L272-L318) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055)

## Commitment, apply и snapshot gap

Успех `Propose` означает submission, не commitment/SQL completion. Для committed entries Go ставит работу в C-очередь и продвигает `appliedIndex`, даже если enqueue сообщил ошибку. Worker может пропустить неудачный apply. Этот cursor опережает реальный эффект C и не может удостоверять snapshot БД. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L771-L796) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2131-L2182) [src/pgraft.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L639-L657)

Автоматический snapshot вызывает `CreateSnapshot(applied,&confState,nil)`, затем compaction. KV bytes в snapshot нет; receiving Ready продвигает index без восстановления C store. Отдельный KV dump делает fwrite/fclose непосредственно в файл, без atomic replacement/fsync в этой функции. Сценарий: задержать/сломать C queue, вызвать compaction, установить snapshot на пустой recipient. Требовать одинаковые keys/progress: metadata недостаточно. Это gap по исходникам, не выполненный кластерный тест. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2791-L2839) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055) [src/pgraft_kv.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_kv.c#L460-L508)

## Membership, PG и клиент

Committed ConfChange/V2 передаются membership API библиотеки. Это не координирует synchronous standbys PG, replay и promotion. Mandatory publication/replay gate и physical repair не установлены. SQL follower не становится линеаризуемым чтением Raft API автоматически. Durable serial/result deduplication произвольного SQL не установлен.

## Проверки и применимость

Source review и выполненный harness настоящего etcd3.6.0 Ready/Advance; сборка расширения и PG integration test не выполнялись. Полный аудит внутренних механизмов etcd не проводился. Библиотека не исправляет отсутствие FSM bytes в snapshot и преждевременный applied progress.

Q4/Q8/Q9 требуют атомарной связи storage и applied-state recovery; Q15 — передавать FSM, не только index/term/config; Q16/Q17 — данная интеграция не добавляет native-WAL commit/visibility barrier. Копию antioff проверять отдельно: guards/fixes между forks автоматически не переносятся.

## Доступность и лицензия

- `pgElephant/pgraft`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
