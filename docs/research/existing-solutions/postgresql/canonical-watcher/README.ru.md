# canonical/postgresql-watcher-operator

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6`](https://github.com/canonical/postgresql-watcher-operator/tree/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/canonical--postgresql-watcher-operator`. Исходники проекта не изменялись.

## Patroni witness packaging, не второй engine
Во входе нет pinned revision; HEAD разрешён 2026-12-17. Juju operator управляет **Patroni raft-controller без PG** как дополнительным control vote малого PG deployment. Python вызывает systemd, service запускает snap `patroni-raft-controller`, не новый local Raft. [Management](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/src/raft_controller.py#L83-L126), [executable](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/templates/watcher.service.j2#L6-L16).

Persistent directory/config/PySyncObj API относятся к DCS quorum. Witness **не хранит PG WAL** и не считается data durability replica из-за голоса. Journal/dump/membership/protocol принадлежат конкретному packaged Patroni. Bootstrap/rewind/data eligibility/sync/fencing/client outcomes требуют отдельного deployment proof. Health `SELECT 1` не сертификат committed prefix/SQL ReadIndex.

Bounded packaging/call-path review без charm hooks/systemd/deployment/tests. Q4/Q8–Q10/Q13–Q17: **control voter != data replica**; общая модель [Patroni](../patroni-raft/README.ru.md). Snap revisions закреплены ниже; internal Patroni/PySyncObj source mapping недоступен, новые fixes отдельного Patroni checkout не переносятся автоматически.

## Доступность и лицензия

- `canonical/postgresql-watcher-operator`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/LICENSE).

## Закреплённая упаковка, 2026-12-18

`refresh_versions.toml` закрепляет charmed-postgresql workload 16.16 и snap revisions: x86_64 464, aarch64 466. `_install_snap_package` без explicit revision читает файл, ставит указанную revision и hold; refresh может передать другую. Прежняя неопределённость package revision закрыта. Это **не** сопоставляет packaged Patroni/PySyncObj с отдельно исследованным Patroni SHA. Содержимое snap не загружалось и не запускалось. [Pins](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/refresh_versions.toml#L1-L11), [installation](https://github.com/canonical/postgresql-watcher-operator/blob/8f8ae2dcaa91e8769b8c8b06ff6b0754110067b6/src/charm.py#L244-L278).

Controller хранит persistent files в snap common directory и перезапускается systemd, не хранит PG data. Дополнительный vote восстанавливает control quorum двух database nodes, но не подтверждает WAL. Journal/dump recovery при restart относится к packaged library. Удаление директории — reset consensus state, не PG clone. Charm hooks/systemd/deployment tests не выполнялись. Для packaging это достаточная граница; отдельный пустой engine analysis не создаётся.
