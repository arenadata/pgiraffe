# evansuslovich/pg-ha-orchestrator

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`dd8e34518f24e116d291629c0c5443262bb8a4c0`](https://github.com/evansuslovich/pg-ha-orchestrator/tree/dd8e34518f24e116d291629c0c5443262bb8a4c0). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/evansuslovich--pg-ha-orchestrator`. Исходники проекта не изменялись.

## Учебный Raft, PG пока в плане
Go net/rpc simulation с integer FSM (`SET/ADD/SUBTRACT`). Автор прямо пишет, что PG containers/logical replication/provisioning ещё не начаты. [Граница](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/README.md#L1-L7), [apply](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/raft/log_replication.go#L199-L220). `Node` хранит term/vote/entries в Go fields, несмотря на комментарий persistent; stable-state/PG adapter на пути нет. [State](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/raft/server.go#L70-L91).

Показывает log matching/replication/ordered apply, но не durable crash/restart Raft Figure 2 и не выбор PG primary. Pause/resume процесса не равен восстановлению после потери volatile memory. WAL mapping, MVCC/commit gate, rewind/basebackup, membership data admission, snapshots, client SQL dedup/read не установлены.

Bounded protocol/FSM/source review без build/RPC: требуется Go 1.27+, локально 1.22.2. Q4: учебная реализация; Q1–Q3/Q8–Q10/Q13–Q17/Q19 — будущая интеграция. Вернуться при появлении PG code, planned orchestrator не считать рабочим PG solution.

## Доступность и лицензия

- `evansuslovich/pg-ha-orchestrator`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
