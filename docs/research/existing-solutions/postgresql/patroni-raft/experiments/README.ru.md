# Повтор теста голосования на минимальной версии зависимости

[English](README.md) | Русский

Исходный harness во внешнем cache выполнялся на PySyncObj0.3.8. После копирования в досье относительный путь к dependency перестал работать и мог допустить подстановку установленного package. Перепроверка2026-12-18 заменила его обязательным source argument и проверкой каждого Python-файла package по точному git artifact до import.

Получить source `bakwc/PySyncObj` на commit `296a54db38d47d66c1d13527e98be19f291292d5` (исследованный tag0.3.8), затем выполнить из этой директории:

```sh
python pysyncobj_restart_vote.py --source /absolute/path/to/PySyncObj
```

[Hashes package](pysyncobj-source-hashes.json), [harness](pysyncobj_restart_vote.py), [новый результат](pysyncobj-portable-rerun.log). Все assertions голосования/reopen и отказ второму кандидату в том же процессе прошли на точном source. Missing/wrong source отвергается до import. Bytecode в source checkout не записывается. Capturing transport заменяет сеть; vote handler и файловый journal настоящие. Это пересоздание объекта в одном процессе, не process-kill/power-loss/PG integration/Patroni split-brain test. Вывод относится к разрешённому минимуму зависимости, не ко всем installed PySyncObj versions.
