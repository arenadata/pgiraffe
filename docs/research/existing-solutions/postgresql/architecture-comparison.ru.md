# Архитектуры консенсуса PostgreSQL: сравнение по исходникам

[English](architecture-comparison.md) | Русский

**Содержательная перепроверка 2026-12-18:** [оценка глубины и исправления](architecture-recheck.ru.md), [по всем 58 досье](architecture-recheck-matrix.ru.md). Корпус полезен для сравнения конкретных путей; полный lifecycle и весь доступный source равномерно не закрыты.

Обновлено 2026-12-18 после deep source pass. 59 pinned checkout / 58 двуязычных каталогов; 39 получили пары углублённого анализа, 19 — ограниченные проверки исключений/доступности. Это не 39 работающих Raft engines и не полные safety audits. [Охват и продолжение](deep-coverage.ru.md), [корневые проблемы](integration-problems.ru.md), [выполненные проверки](deep-tests.ru.md), [независимые перепроверки](independent-review.ru.md), [закрытые реализации](closed-implementation-boundaries.ru.md).

## Основа сравнения

Предоставленная расширенная статья Raft, Figure 2/3 и §§5–8 ([локальный PDF](../../../../raft.pdf), SHA-256 `5a5c679b6a7c88007faeff8c3eef19a77e9e5caa8bd7390922584fe8ecf0ce1f`). Это не RFC. Свойства относятся к согласуемому объекту. Neon/PolarDB — Paxos-подобные аналоги; Multigres имеет собственный протокол. Точные commits/dependency contracts, actual build/runtime wiring, errors/restart и Q1–Q20 — в досье. Наличие библиотеки или успешный local callback сами по себе не доказывают end-to-end guarantee.

## Устройство журналов и реальные обязательства

```mermaid
flowchart TD
  A[Physical WAL bytes] --> B[Consensus ledger / term / index]
  B --> C[Committed WAL materialization]
  C --> D[PG recovery and publication]
  E[Native WAL or PartWAL] --> F[Consensus descriptors and matching data evidence]
  F --> D
  G[Command or transaction verdict] --> H[Consensus log]
  H --> I[PG execution or prepared participant finish]
  J[Primary lease / rules / routing] --> K[Control consensus]
  K --> L[Native SyncRep / eligibility / fencing / rejoin]
  M[Raft storage API] --> N[PG transaction and local WAL]
```

| Вариант | Исследованные примеры | Что должен удостоверять success | Дополнительная граница |
|---|---|---|---|
| WAL payload ledger | [dirac](dirac-pg-raft/architecture-analysis.ru.md) | Durable matching ledger prefix в выбранном sync mode | Derived WAL, speculative PG pages, physical restore/publication |
| WAL/PartWAL + descriptors | [ShardPG](shardpg/architecture-analysis.ru.md), [PolarDB X-Paxos](polardb-x-paxos/architecture-analysis.ru.md) | Descriptor и matching flushed physical bytes/history | Multi-store restart, native core gates, baseline/configuration |
| Raw WAL acceptors + history | [Neon](neon-safekeepers/architecture-analysis.ru.md), ограниченный [Quan](quan-postgres-db/architecture-analysis.ru.md) | Accepted/flushed WAL по фактическому history/election protocol | Acceptor truncation отличается от compute/PG heap repair |
| Commands до PG execution | [ProtectDB](protectdb/architecture-analysis.ru.md) | Committed command, затем recoverable deterministic effect | Missing pinned ledger implementation; SQL effect/progress/dedup, complete snapshots |
| Transaction decisions + participant WAL | [Orochi](orochi-db/architecture-analysis.ru.md); документация [PGD](closed-implementation-boundaries.ru.md) | Durable verdict и восстанавливаемые participant outcomes | Worker/backend disconnect/fail-open Orochi; source PGD закрыт |
| HA control + native WAL | [pgbattery](pgbattery/architecture-analysis.ru.md), [pg-ha](seraphico-pg-ha/architecture-analysis.ru.md), [Patroni](patroni-raft/architecture-analysis.ru.md), [pg-agent](pg-agent-rs/architecture-analysis.ru.md), [ClusterGuard](clusterguard-ha/architecture-analysis.ru.md), [Stolon](stolon/architecture-analysis.ru.md) | Native ACK плюс candidate eligibility и enforceable exclusive authority | Control quorum сам по себе не удостоверяет data/sessions/fresh SQL view |
| Routing/catalog control | [Shahrah](shahrah/architecture-analysis.ru.md), [Geryon](geryon/architecture-analysis.ru.md), [DB Branch](db-branch/architecture-analysis.ru.md) | Recoverable control effect, не произвольный SQL commit | Routing/data reconciliation и внешние side effects |
| PG-backed Raft adapter | [pg_broker](pg-broker/architecture-analysis.ru.md), [Artur](raft-with-postgres-as-store/architecture-analysis.ru.md), [libraft](libraft-postgresql/architecture-analysis.ru.md) | Native SQL transaction выполняет storage callback contract | Ещё нужны network/FSM/install; это не consensus всего PG WAL |
| Собственные authority/rule protocols | [Multigres](multigres/architecture-analysis.ru.md), [Gorgona](gorgona/architecture-analysis.ru.md), [Hanzo](hanzo-sqlha/architecture-analysis.ru.md) | Собственные promise/CAS/policy contracts | Название Raft не переносит на них safety Figure 2 |

## Что изменилось относительно прежнего брифинга

| Прежняя неоднозначность | Результат deep pass и следствие |
|---|---|
| Отсутствие commit barrier само запрещает интеграцию | Normal SyncRep предшествует primary ProcArray removal. Cancellation, recovery и independent standby replay — отдельные escape paths. [Настоящий PG17.6 experiment](experiments/native-syncrep-boundaries.ru.md). Явно выбрать acknowledged durability или linearizable publication. |
| Raft dependency означает работающую интеграцию | PgVisor использует HTTP elections; worker-local state Orochi недоступен ordinary backend submit/RPC; SQL bridge antioff и runtime Aloha не связаны. Проверять executable paths, не только dependencies. |
| Persistence API означает stable ACK | Term/vote metadata PolarDB без fsync; detected write errors вызывают abort. Vote reset Geryon воспроизведён. PySyncObj0.3.8 — именно allowed floor, не любая установка Patroni. |
| Retry Ready исправляет persistence error | Настоящий etcd3.6.0 не повторяет тот же Ready до Advance. Путь останавливается; комментарий не реализует retry. |
| Любой control leader сохраняет data quorum | Patroni имеет explicit transition resolver; pg-ha/pgbattery — sync-policy stages. Reachable max pg-agent не доказывает общий ANY1 intersection для любой topology. |
| Snapshot гарантирует восстановление БД | Neon устанавливает staged acceptor state; ShardPG — baseline replay/checkpoint/admission. Control snapshot осознанно не содержит PGDATA; compacted memory FSM VALKV и KV handoff pgraft требуют отдельного recovery. |
| Fenced flag означает остановку старого PG | ClusterGuard реально проходит fence→verify→authorize→promote при agent-enforcement assumptions. PgVisor/Gorgona могут пометить fenced после failed stop. |
| Любой receiver counterexample доказывает SQL loss | Примеры Quan/dreamoutbox сужены: reachable sender schedule отделён от synthetic receiver input. Full SQL-loss experiment там не заявляется. |
| Proxy retry сохраняет client semantics | pgbattery различает idle migration и unknown in-flight outcomes. PgVisor может повторить write после потери reply; durable dedup/outcome lookup — отдельная задача. |

Это ограниченные source/experiment выводы, не рейтинг надёжности. [12 корневых проблем](integration-problems.ru.md) описывают причину, реальные механизмы, цену и различающий эксперимент для каждой.

## Применение к PGiraffe

Q1–Q10 выбирают представление для исследования; они не доказывают prefix identity, durability или current-term certification. Сравнить payload ledger, native WAL+metadata, command, decision и HA-control при одинаковых гарантиях. В частности:

- Q6/Q20: удостоверить inherited history до открытия SQL, без circular dependency promotion/certification.
- Q9/Q11–Q15: связать physical state, retained WAL, configuration и durable local voting identity; доказать завершение repair/install до admission.
- Q16–Q19: разделить dirty pages/local commit/publication/read authority/client reply. Control ReadIndex не обновляет existing SQL snapshot и не скрывает speculative effects/dependent writes.

В каждом deep dossier Q1–Q20 отвечены индивидуально. Конкретные оставшиеся lifecycle/fault tests — в [матрице](deep-coverage.ru.md); [журнал проверок](deep-tests.ru.md) различает real PG, actual library, unit/mock и source-only evidence. Full power-loss, patched-PG и whole-host-pause proofs остаются неполными. Commit/push и deployment пользовательских services не выполнялись.
