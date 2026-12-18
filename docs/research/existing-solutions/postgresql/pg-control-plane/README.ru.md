# pgElephant/pgControlPlane


[Подробный разбор архитектуры и executable paths](architecture-analysis.ru.md).

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7`](https://github.com/pgElephant/pgControlPlane/tree/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgElephant--pgControlPlane`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Разделены executable trees: root/prototype имеет promotion ACK stub; Makefile/Dockerfile выбирают cmd/server→internal/reconciler→cmd/agent с реальным pg_ctl promote, но demote stub. Внешняя копия подтвердила compiler errors internal/reconciler (unused query/concrete assertion); prototype unit test прошёл. Runnable selected server при pin не установлен.

## Management surface, не ещё один Raft engine
Go service хранит cluster catalog в обычном PostgreSQL. Optional pgraft setup генерирует GUC text, **только логирует его** и возвращает config object; этот метод не устанавливает/применяет config. [Каталог](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/cluster/manager.go#L23-L44), [setup](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/orchestrator/orchestrator.go#L228-L265).

Prototype reconciler выбирает reachable replica с наименьшим lag ниже 10 секунд и вызывает HTTP agent. Это не freshness Raft и не quorum certificate. [Выбор](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/reconciler/reconciler.go#L31-L63). Selected `internal/reconciler`/cmd-agent path и его build failure установлены выше; prototype client получает stub ACK, не PG promotion.

Установлена архитектура management catalog/HTTP agents + backend PG WAL с заявленной внешней интеграцией pgraft. В setup нет внутреннего log/vote/commit/apply/snapshot протокола. Management PG WAL/GUC text не создают WAL Raft, SQL visibility barrier, safe membership/bootstrap/fencing, §8 dedup или SQL linearizable reads.

## Доступность и лицензия

- `pgElephant/pgControlPlane`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
