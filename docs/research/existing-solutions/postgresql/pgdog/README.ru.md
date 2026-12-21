# pgdogdev/pgdog

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`0c361f79a14f68550fd644341da18c0fd7af7827`](https://github.com/pgdogdev/pgdog/tree/0c361f79a14f68550fd644341da18c0fd7af7827). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgdogdev--pgdog`. Исходники проекта не изменялись.

## Граница публичного и закрытого кода
Публичный AGPL PgDog — PG protocol proxy/pooler/sharder. README ссылается на отдельную Enterprise edition. Публичный `api/ee` содержит proxy control endpoints, **не Enterprise Raft engine**. [Граница](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/README.md#L17-L21), [API exports](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/pgdog/src/api/ee/mod.rs#L1-L6). Manifest/call-site inspection не установил публичные core vote/log/commit; корректность private engine здесь не оценивается.

Второй pinned checkout `pgdogdev/helm-ee` показывает deployment: Raft mode создаёт StatefulSet из трёх replicas с persistent storage; default `raft.enabled=false`; image `ghcr.io/pgdogdev/pgdog-enterprise/control`. [Values](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/values.yaml#L1-L31), [rendering](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/templates/deployment.yaml#L1-L27), [image/runtime](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/templates/deployment.yaml#L117-L133). PVC/три pod не раскрывают payload, fsync, current-term commit, snapshot semantics и связь с PG WAL.

## Что установлено и что неизвестно
Публичный proxy пригоден для исследования PG-wire/session/routing. Chart доказывает отдельный Enterprise control service, не consensus PG WAL. SQL исполняет backend PG. Согласует ли Enterprise sequences/routing/primary decisions и с какой durability — нужно установить по документации/доступному engine. Data quorum, fencing, rewind/bootstrap, смена voters, retry/read guarantees §8 **неизвестны за этой границей**. Архитектура не достраивается по названиям.

Q4/Q8–Q10/Q13–Q17: закрытый control-plane candidate с публичным deployment surface, не равнозначен прочитанному engine. Прочитаны public manifests/API и templates; Helm deployment, container pull, сборка/тесты не выполнялись. Далее: authoritative interface/guarantee docs или source access. Документационный уровень сохраняется в исходном коммерческом обзоре.

## Доступность и лицензия

- `pgdogdev/pgdog`: публичные исходники; основание лицензии: [LICENSE (AGPL-3.0)](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/LICENSE).
- `pgdogdev/helm-ee`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/LICENSE).
