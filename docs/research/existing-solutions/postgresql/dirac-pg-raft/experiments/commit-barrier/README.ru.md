# Проверки commit barrier: результаты и воспроизведение

[English](README.md) | Русский

2026-12-18; Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Выводы и ссылки на исходники: [разбор commit barrier](../../commit-barrier-analysis.ru.md).

## Выполненные проверки

- [56 upstream component cases](component-results.json): ledger 23, rematerialization 1, tracker 7, rebuild 5, FUSE ops 20. Implementation sources не изменялись. Ensemble fixture использует `no_sync=true`.
- [Четыре трёхузловых запуска](node-smoke-results.json): FUSE/hooks × fsync/sync_rep, реальные PG18.7 и proxy, запись/replay и передача лидерства, 800 и затем 1200 history rows. Sync-флаги ledger оставлены по умолчанию. В FUSE-тестах использован тот же patched PG binary с неактивными hooks; отдельный stock binary не собирался.
- [Два дополнительных Raft/tracker cases](tracker_barrier_probe.cc): перед новым flush остановлены оба followers. В fsync-режиме ожидание не завершается, segment не материализуется; закрытие leader возвращает ошибку. В sync_rep local flush возвращается, но commit wait ждёт и получает ошибку при fencing. Это реальные Raft/tracker с upstream fixture `no_sync`, без PostgreSQL и модели отказа диска.
- [Настоящий FUSE mount](fuse-results.json), [probe](fuse_barrier_probe.cc): на Linux `6.17.0-23-generic` записи `O_DSYNC/O_SYNC` не вызывают tracker fsync, явный fsync вызывает. Create окончательного имени остаётся passthrough, temp-close-rename-reopen подключает capture. Recording tracker проверяет достижимость callbacks, а не консенсус. После выполненных assertions libfuse выдал diagnostic bad-device-descriptor при unmount; probe завершился с кодом 0.
- [Шесть проверок PG callers](native-results.json), [probe](native_hook_probe.py): native SyncRep cancel; hook F при fdatasync/open_datasync; hook C cancel/запись страницы checkpoint; обход C через local/off. Один native case выполнен без module, пять — с оригинальным `pg_raft_wal` в patched PG. Для F-проверок сохранён фактический `wal_sync_method` из проверяемого backend и проверена доставка cancel. Управляемый Unix endpoint **заменяет Raft**, его ответ — тестовое разрешение, не решение кворума.

Эти результаты не доказывают устойчивость при потере питания, полный repair speculative PGDATA или прерванную установку snapshot/backup. Успешная передача лидерства не заменяет эти fault tests. Точная область, hashes архивов/зависимостей и изменения build-copy — в [evidence-summary.json](evidence-summary.json). [Проверка native sources](native-source-checks.json) сопоставляет пять immutable PG source files с проверенным release tarball.

## Сохранённый стенд

Логи, архивы, зависимости, patched PG source/build/install, C++ build-copy и данные проверок оставлены в:

`/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb`

Исходный pinned checkout чистый. Пользовательские PostgreSQL не использовались. Component tests успешно выполнены с внешним cache `TMPDIR`; первоначальный build-time запуск использовал upstream default temporary directory и очистил его при выходе. PG probes используют уникальные временные Unix sockets и cache-local PGDATA. Node tests используют upstream loopback ports; перед повтором проверьте, что свободны 15530–15532, 15540–15542, 15550, 15660–15664 и имена local sender sockets `.s.PGSQL.35530`–`.35532`.

Сборка: Ubuntu GCC13/C++23, Boost 1.90.0 с двумя проектными serialization patches, cxxopts 3.3.1, toml11 4.4.0, libfuse 2.9.9, liburing 2.5 и системный OpenSSL. Архивы проверены по project checksums; Ubuntu dev packages распакованы в cache, без глобальной установки. Изменения build-copy: пути зависимостей, снятие `-Werror` для GCC diagnostic `#pragma once` при сборке PCH, два дополнительных probe targets. Implementation sources не исправлялись.

PG18.7 tar SHA256: `19c2dc7d8520e10532d082b43c36c4d2dcc6cd9e40506c6f598e7338f84bbde7`. Tag commit: `f5c41f6681c910b3f69951bf6fb97c6d74605d25`. Применены оба проектных PG patch, PG и `pg_raft_wal` собраны в `pg-install`; ссылка `pg-test-install/18` предоставляет ожидаемый upstream tests layout. Подготовка сохранена в cache scripts/logs: `prepare-build.py`, `boost-resume.log`, `build-postgres.sh`, `pg-build/`, `pg-raft-build-2.log`, `probe-build.log`, `node-smoke-build-3.log`.

При перепроверке дельты Mermaid-схемы прошли parser 11.12.2; повторно прошли шесть усиленных PG probes и `node_test` в FUSE/fsync с явной записью параметров. Новые логи сохранены в `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-barrier-delta-review-gs8hrc1b`; сведения включены в `evidence-summary.json`. Остальные результаты относятся к первоначальным прогонам.

## Повтор на готовой сборке

Для probes нужны новые рабочие каталоги; PG probe ожидает новый PGDATA. Команды могут выполняться несколько минут. Область доказательства остаётся указанной выше.

```bash
pgiraffe_cb_cache=/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb
pgiraffe_cb_repo=/home/gremsnoort/ARENADATA/github/orioledb/postgres/PGiraffe
pgiraffe_cb_evidence="$pgiraffe_cb_repo/docs/research/existing-solutions/postgresql/dirac-pg-raft/experiments/commit-barrier"
pgiraffe_cb_variant=gcc-13/debug/cxxstd-23-iso/link-static/visibility-hidden
export TMPDIR="$pgiraffe_cb_cache/component-runtime"
export LD_LIBRARY_PATH="$pgiraffe_cb_cache/deps/lib"

"$pgiraffe_cb_cache/pg-raft-build-copy/bin/$pgiraffe_cb_variant/tracker_barrier_probe" \
  --run_test=probe_fsync_without_quorum,probe_sync_rep_without_quorum

"$pgiraffe_cb_cache/pg-raft-build-copy/bin/$pgiraffe_cb_variant/fuse_barrier_probe" \
  "$(mktemp -d "$pgiraffe_cb_cache/recheck-fuse-XXXXXXXX")"

python3 "$pgiraffe_cb_evidence/native_hook_probe.py" \
  --pg-bin "$pgiraffe_cb_cache/pg-install/bin" \
  --work-dir "$(mktemp -d "$pgiraffe_cb_cache/recheck-native-XXXXXXXX")"

# Upstream three-node test; choose one of the four capture/wait combinations.
PG_RAFT_INSTALL_DIR="$pgiraffe_cb_cache/pg-test-install" \
PG_RAFT_WAL_CAPTURE=hook PG_RAFT_COMMIT_WAIT=sync_rep \
  "$pgiraffe_cb_cache/pg-raft-build-copy/src/node/bin/$pgiraffe_cb_variant/node_test"
```

Пять component binaries находятся в `pg-raft-build-copy/src/{raft,node,wal_fuse}/bin/<variant>/`; их имена перечислены в `component-results.json`.

Для пересборки probes в другой подготовленной source copy скопируйте `.cc` файлы в `probes/` и добавьте в её `Jamroot.jam` (не в pinned checkout):

```text
exe fuse_barrier_probe : probes/fuse_barrier_probe.cc src/wal_fuse//libs ;
exe tracker_barrier_probe : probes/tracker_barrier_probe.cc src/node//libs src/raft//raft_test src/base//testing ;
```

Сборка через подготовленный b2: `b2 -j1 fuse_barrier_probe tracker_barrier_probe variant=debug`. Assertions должны оставаться включены. `tracker_barrier_probe.cc` импортирует upstream tracker fixture; запускаются только два `probe_*` cases, как выше. Эти файлы не автоматизируют сборку всех зависимостей на новом хосте.
