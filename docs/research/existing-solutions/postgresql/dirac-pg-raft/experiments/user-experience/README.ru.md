# Проверки пользовательского пути Dirac

[English](README.md) | Русский

2026-12-21; Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`, PG/libpq 18.7. [Результаты и ограничения](results.json), [контроллер libpq](user_experience_probe.py).

## Конфигурация и область

Использован прежний неизменённый C++ [lifecycle fixture](../lifecycle/client_lifecycle_probe.cc): три настоящих PG и Raft-узла, hooks + `fsync`, `leader_sync=follower_sync=true`, epoll proxy с двумя потоками. Python вызывает libpq через ctypes. Сборка — прежняя PG18.7/OpenSSL и оригинальный hook-модуль; адаптации зависимостей описаны в [прежнем стенде](../commit-barrier/README.ru.md). Исходный checkout Dirac не изменялся.

Тестовый SCRAM-пользователь и общий временный TLS-сертификат настроены контроллером только в приватных PGDATA стенда. Сертификат содержит localhost/127.0.0.1; клиент проверяет его через `sslmode=verify-full`. Это не штатное автоматическое provisioning сертификатов проектом.

## Что проверено

| Сценарий | Наблюдение полного прогона |
| --- | --- |
| Обычный SQL и транзакция | COMMIT сохраняет строку, явный ROLLBACK не добавляет строку; другое соединение видит результат |
| Extended protocol | `PQexecParams`, `PQprepare` и `PQexecPrepared` с текстовым параметром вернули 42 |
| COPY | Text COPY IN/OUT прошёл через proxy, подтверждены три строки |
| Состояние сессии | Session GUC, temp table, SQL/protocol prepared statements, `WITH HOLD` cursor и advisory lock работают в прежней сессии; NOTIFY получен |
| Отмена обычного запроса | Отдельный CancelRequest прервал `pg_sleep` с `57014`; соединение осталось рабочим |
| Fixed-node standby | Первоначально схема ещё не видна; после replay видны три строки, INSERT отвергнут с `25006` |
| Аутентификация и TLS | SCRAM и TLS verify-full работают; сохранены конкретные ошибки неверного пароля и hostname; новое TLS-подключение после handover успешно |
| Управляемая смена primary | Idle-соединение, выполняющийся `pg_sleep` и сессия с открытой транзакцией получили fatal result / CONNECTION_BAD без SQLSTATE |
| Новая сессия | Сверены ID и значения трёх подтверждённых строк; INSERT без COMMIT отсутствует; custom GUC/temp/prepared/cursor/LISTEN отсутствуют; прежний advisory lock можно получить заново |
| Восстановление session setup | Старое имя prepared statement дало `26000`, курсор — `34000`; новый LISTEN снова принимает NOTIFY |

Первый запуск завершился на слишком сильном assertion контроллера: ожидался read-only отказ `25006`, но на standby ещё не появилась таблица и PG вернул `42P01`. Cleanup завершился с кодом 0. В исправленном сценарии сначала отдельно фиксируется видимость схемы и ожидается catch-up, затем проверяется read-only отказ. Полный второй прогон прошёл; исходное наблюдение и hashes обоих контроллеров сохранены в `results.json`. Это демонстрация отставания replay, а не установленный дефект Dirac.

При глубокой перепроверке выполнен ещё один успешный прогон с усиленными assertions: полное содержимое строк сравнивается до переключения, на догнавшей standby и после reconnect; проверяются runtime-версии PG/libpq, SCRAM-формат verifier только тестовой роли и использование пароля libpq. Отрицательные подключения проверяют и сохраняют именно password-authentication и certificate-hostname errors. Прежний полный прогон сохранён в `previous_completed_run`; текущий — в `completed_run`. Обычные SQL/COPY/cancel используют `sslmode=disable`, TLS проверяется отдельно до и после handover.

## Что не доказано

Один полный сценарий не является матрицей всех capture/wait режимов и relay engines. Не проверены другие драйверы/ORM, binary COPY/параметры, pipeline mode, GSS/client-certificate auth, ротация TLS, COPY во время failover, потерянный ответ COMMIT, partial partition, power loss, proxy HA и линеаризуемые чтения. Отмена обычного `pg_sleep` не устанавливает поведение отмены COMMIT wait.

Это controlled `stepdown`, не авария. Продолжительность усиленного запуска 25.33 с — время всего сценария, не метрика failover или производительности. Отмена запроса через TLS отдельно не проверялась.

## Воспроизведение

Сохранённая сборка: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb`. Полные результаты, логи, старый контроллер и приватные данные: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-user-experience-k879_8ww` (`run-1`, `run-2`). Закрытый ключ тестового сертификата не включён в репозиторий.

Перепроверка и усиленный прогон: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-ux-recheck-d6sumrnj` (`before/`, `run/`).

Контроллер требует новый пустой рабочий каталог. Он проверяет доступность fixture-портов 27430–27432, 27440–27442, 27450–27453, 27460 и local sender sockets 47430–47432; посторонние процессы не останавливает. Во время запуска создаёт и завершает только собственный fixture. Если готового бинаря нет, порядок сборки `client_lifecycle_probe` приведён в [lifecycle README](../lifecycle/README.ru.md).

Из корня PGiraffe, под обычным пользователем, с установленными Python3/OpenSSL и сохранённой сборкой:

```bash
python3 docs/research/existing-solutions/postgresql/dirac-pg-raft/experiments/user-experience/user_experience_probe.py \
  --probe /home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb/pg-raft-build-copy/bin/gcc-13/debug/cxxstd-23-iso/link-static/visibility-hidden/client_lifecycle_probe \
  --pg-install /home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb/pg-install \
  --install-layout /home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb/pg-test-install \
  --work-dir /home/gremsnoort/ARENADATA/research-cache/pgiraffe/ux-new-run
```

Контроллер создаёт `results.json` и `cluster.log` в выбранном каталоге. При неуспехе сохраняет частичные результаты; не заменять ими опубликованный полный прогон без указания его статуса.
