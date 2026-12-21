# Corpus consistency review before commit

English | [Русский](commit-review.ru.md)

2026-12-18. Reviewed the accumulated research delta: registries, bilingual dossiers, summaries, saved experiments and `raft.pdf`. This checks material consistency with targeted corrections; it does not repeat a complete source audit of every project.

## Result

- Reconciled **58 dossiers / 59 checkouts**, including **39 deep analyses and 19 reviews with limited scope**. The manifest, coverage and recheck registries contain the same project set.
- Checked RU/EN pairs, external citation parity, local files and Markdown anchors, pinned source paths and line ranges. All 59 checkouts match the manifest and are unchanged.
- Parsed JSON and syntax-checked Python harnesses. The `raft.pdf` hash matches the previously used specification. Reviewed delta contents: builds and source checkouts are not added to this repository.

Exact counts, results and limits are in the [machine-readable report](commit-review-checks.json).

## Corrections

1. **Dirac:** aligned the brief dossier and deep analysis with project-overview. Promotion checks local standby flush, then recovery exit and new timeline commitment; a successful checkpoint is not a mandatory gate and its failure is only logged.
2. **Navigation:** corrected Russian summary links to existing Russian checkpoint documents.
3. **Reproducibility:** the Python wrapper and Gorgona harnesses accept an explicit `--source`, verify the required file's SHA-256 before execution and no longer depend on an author's absolute path. Successful reruns and rejection of incorrect sources were confirmed.
4. **Packaging:** explicitly included `pgelephant-pgraft/experiments/go.mod`, hidden by a broad `.gitignore` rule. Reran the Ready/Advance harness with etcd/raft 3.6.0 and Go 1.26.2 without downloading new dependencies.

## Review limits

Wrapper tests use transport/DAO doubles; Gorgona mocks service execution; Ready/Advance exercises the library in memory. These reruns neither started nor stopped real PostgreSQL instances, networking or system services. Previous cluster results remain records of their earlier runs.

Twelve historical discovery README references lack a local checkout for verification; one historical raw URL remains mutable. The report explicitly records them and they do not support new safety conclusions. Source-link checks establish revision identity and range existence, rather than the truth of every protocol claim.

Earlier JSON reports and hashes describe their respective stage snapshots; they should not be read as hashes of every file after subsequent edits. The current packaging and consistency check is recorded here. Open architecture obligations remain in the [substantive recheck](architecture-recheck.md) and [study queue](study-priorities.md).
