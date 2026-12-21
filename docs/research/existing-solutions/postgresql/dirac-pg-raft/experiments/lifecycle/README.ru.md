# Проверки клиента и восстановления Dirac

[English](README.md) | Русский

2026-12-21; Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`, PostgreSQL/libpq 18.7. [Результаты и область проверки](results.json). Файлы реализации исходного checkout и build-copy совпадают. Сборка использует прежние адаптации зависимостей; в этой проверке добавлены отдельный probe и build target. Это дополнение к [прежним проверкам барьера](../commit-barrier/README.ru.md).

## Что выполнено

| Проверка | Результат | Ограничение |
| --- | --- | --- |
| `proxy_test`: 3 cases | Asio, epoll и io_uring: ожидание обслуживающего лидера, закрытие primary-port соединения, новое подключение, отдельные node ports и истечение окна ожидания | Настоящий Raft, но backend — echo server, не PostgreSQL |
| `raft_ensemble_needs_backup_test`: 1 case | `needs_backup` переживает restart; узел не начинает выборы, но продолжает голосовать и реплицировать | Fixture использует `no_sync=true`, это не проверка диска |
| `node_backup_test`: 1 case | Реальная standby создала и проверила backup, восстановленная БД содержит 100000 строк `pgbench_accounts` | Hooks/fsync, sync-флаги ledger по умолчанию false; штатное завершение |
| `node_recovery_test`: 1 case | Полностью стёртый каталог существующего участника восстановлен; в логе наблюдались InstallSnapshot и повторный restore, затем replay догнал primary, совпали 1200 строк истории | Тот же фиксированный состав из трёх узлов; это не добавление четвёртого и не прерывание установки |
| Собственный libpq probe: 1 сценарий | Реальные PG, epoll proxy, управляемый stepdown при открытой транзакции; результаты ниже | Только hooks/fsync, оба sync-флага true; не потеря питания и не потерянный ответ COMMIT |

Тесты не пропущены. Сообщения pgbench «table does not exist, skipping» не являются пропуском теста.

## Наблюдение libpq

[Кластерный probe](client_lifecycle_probe.cc) поднимает три узла и proxy, затем по команде вызывает штатный `stepdown`. [Контроллер](client_lifecycle_probe.py) использует libpq напрямую:

- До смены роли: подтверждена строка `id=1`; заданы custom GUC, temp table и prepared statement; в открытой транзакции вставлена `id=2` без COMMIT.
- Старое соединение после переключения: `PGRES_FATAL_ERROR`, `CONNECTION_BAD`, серверное поле SQLSTATE отсутствует; текст — разрыв соединения.
- В новом соединении через тот же proxy endpoint: `id=1` есть, `id=2` нет; GUC отсутствует, temp table не найдена, prepared statement отсутствует; PG обслуживает как primary.

Это проверка конкретного libpq-сценария. Она не устанавливает единственный SQLSTATE для всех драйверов/отказов, не проверяет дедупликацию и не решает неизвестный исход потерянного COMMIT reply.

## Воспроизведение

Сохранённая сборка и зависимости: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb`. Полные логи новых запусков и рабочие данные probe: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-all-questions-414raxks`. Данные штатных tests очищены их собственным fixture. Все PG — изолированные экземпляры; пользовательские БД не использовались.

Перед повтором нужны свободные порты upstream tests: 15640–15643; 15560–15562, 15570–15572, 15580–15581; 15600–15602, 15610–15612, 15620. Raft fixture выбирает свои HA-порты. Probe использует 27430–27432, 27440–27442, 27450–27453, 27460 и local sender sockets 47430–47432. Проверить доступность этих имён/портов; не останавливать посторонние процессы.

Для upstream tests в подготовленной build-copy, с cache-local `TMPDIR` и `LD_LIBRARY_PATH=<cache>/deps/lib`, установить `PG_RAFT_INSTALL_DIR=<cache>/pg-test-install`, `PG_RAFT_WAL_CAPTURE=hook`, `PG_RAFT_COMMIT_WAIT=fsync`. Собирать и запускать через b2 по одному target из `results.json`; это шесть cases, не весь upstream suite.

Для собственного probe скопировать `.cc` в `probes/` build-copy и добавить в её `Jamroot.jam`:

```text
exe client_lifecycle_probe : probes/client_lifecycle_probe.cc src/node//libs src/proxy//libs ;
```

Собрать `b2 -j1 client_lifecycle_probe variant=debug`, затем выполнить контроллер:

```text
python3 client_lifecycle_probe.py \
  --probe <build-copy>/bin/gcc-13/debug/cxxstd-23-iso/link-static/visibility-hidden/client_lifecycle_probe \
  --pg-install <cache>/pg-install \
  --install-layout <cache>/pg-test-install \
  --work-dir <новый-пустой-каталог>
```

Probe завершает созданный кластер и оставляет результаты и PGDATA в своём каталоге. Установку зависимостей на новом хосте эти команды не автоматизируют.

**Не проверено:** power loss, авария посреди restore/install, все write/publication paths PostgreSQL и все клиентские библиотеки. Безопасная динамическая смена состава не тестировалась: такого механизма в исследованных config/protocol-путях не найдено.
