# Reproduce the allowed-floor vote test

English | [Русский](README.ru.md)

The original external-cache harness ran against PySyncObj0.3.8. Copying it into the dossier invalidated its relative dependency path and could permit an unintended installed-package fallback. The2026-12-18 quality recheck replaces that path with an explicit source argument and verifies every package Python file against the exact git artifact before import.

Obtain the source at `bakwc/PySyncObj` commit `296a54db38d47d66c1d13527e98be19f291292d5` (the reviewed0.3.8 tag), then run from this directory:

```sh
python pysyncobj_restart_vote.py --source /absolute/path/to/PySyncObj
```

[Package hashes](pysyncobj-source-hashes.json), [harness](pysyncobj_restart_vote.py), [fresh result](pysyncobj-portable-rerun.log). All three vote/reopen assertions and the same-process refusal passed on the exact source. A missing/wrong source is rejected before import. No bytecode is written into the source checkout. Capturing transport substitutes networking; the vote handler and file journal are real. This is object reconstruction in one process, not a process-kill, power-loss, PG integration or Patroni split-brain test. The result applies to this permitted dependency floor, not every installed PySyncObj version.
