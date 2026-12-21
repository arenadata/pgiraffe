# pgElephant/rale

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`ca08d06723dd29614f4cf589641339dc35f7af32`](https://github.com/pgElephant/rale/tree/ca08d06723dd29614f4cf589641339dc35f7af32). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgElephant--rale`. Исходники проекта не изменялись.

## Смежная C coordination/KV library, PG adapter не установлен
`librale`/`raled`/CLI — отдельная coordination/KV система. Build targets/tree не связывают PG WAL/SQL hooks/physical replication. Local distributed log добавляет term/string в bounded per-node memory array; этот метод сам по себе не durable consensus commit. [Append](https://github.com/pgElephant/rale/blob/ca08d06723dd29614f4cf589641339dc35f7af32/librale/src/dlog.c#L124-L157).

Название/README claims не доказывают Figure 2 Raft и PG integration. Не найден путь PG log/apply/visibility/promote/rewind/bootstrap/client. Это adjacent dependency candidate, не ещё одна Raft-for-PG implementation. Полный protocol/durability audit standalone library остаётся отдельной задачей.

Bounded build/tree/log review, scripts/installers/daemons/tests не запускались. Q4/Q8–Q10/Q13–Q17: возможный external control-plane материал; data-plane применимость неизвестна. Корректность/производительность не принимаются на веру.

## Доступность и лицензия

- `pgElephant/rale`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
