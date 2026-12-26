# Phase 6 • Local evaluation

The agent passed the controlled verification checks. A separate model trial found two false emerging signals, both routine software edits. The revised decision rules withheld both on replay. These small, selected examples exercise the processing steps. They cannot estimate the quality of a continuous discovery feed.

## What was tested

| Test | Inputs | Observed outcome |
| --- | --- | --- |
| Verification | 20 fixed cases with controlled model outputs | 3 true positives, 17 true negatives, 0 false positives and 0 missed verifications. All 20 classifications matched. |
| Citation checks | 66 retained quote occurrences, including repeated uses | All matched the supplied documents. The agent withheld the cases with invented passages, an invented primary quote and a fabricated confirmation. |
| Duplicate matching | 10 PostgreSQL inputs, 6 known duplicates | All 6 duplicates detected. No false merges across the 4 distinct items. Replaying the 363 existing observations added zero candidates. |
| Independent replication language | 8 previously labelled, version-pinned paper abstracts | 7 correct. The matcher missed [one LightGCN result](https://arxiv.org/abs/2312.16183v1). It refers to original findings and discusses the named method in a separate clause. The matcher requires a direct link between the name and the result. |
| Local Qwen3 extraction | 4 historical primary papers, 4 masked variants and 6 synthetic primary documents | No publication or score without an independent source. All 14 selected quotes matched. |

The verification set uses deterministic responses and calls the production retrieval adapters, LangGraph decision workflow, score calculation and replay. The resulting 100% verification accuracy applies only to these controlled cases. Verification means a database decision. The benchmark does not publish anything or add live assessments.

### Emerging signals and model hindsight

The positive labels were the four historical papers and two synthetic advances. The negative labels were two routine edits, a proposal and a negative result. The four masked variants are paired controls and do not increase the sample size.

| Run | True signals | False signals | Missed signals | Correctly withheld |
| --- | ---: | ---: | ---: | ---: |
| Initial model run | 6 | 2 | 0 | 2 |
| Same model responses with revised rules | 6 | 0 | 0 | 4 |

The two false positives were GridView and ArrayKit. The model even attributed a spelling fix to machine learning without support. Exact quotations alone cannot establish the truth of a paraphrase. Generic sources now need an explicit capability statement or a measured improvement against a named baseline. The release-specific rule still requires support in the selected sentence. A reported limitation of “not applicable” no longer satisfies the complete-comparison check. These fixes were developed on the test examples, so the second row measures regression behavior on familiar data.

A fresh run of all six synthetic cases after the fix detected both advances and kept the two routine edits, the proposal and the negative result in review. No case received a score.

The historical documents were the first arXiv versions of [BERT](https://arxiv.org/abs/1810.04805v1), [Deep Residual Learning](https://arxiv.org/abs/1512.03385v1), [Attention Is All You Need](https://arxiv.org/abs/1706.03762v1) and [Language Models are Few-Shot Learners](https://arxiv.org/abs/2005.14165v1). Each cutoff was the timestamp of that version. The model received no later studies, saved findings or URLs. Masking replaced the title, authors and selected model names. No classification changed and the simple checks for later years and retrospective wording raised no flags. Distinctive abstract text remains recognizable. The model may have seen these papers and later results during training.

### Safeguards and scope

Report version 9 makes earlier emerging signals eligible for a manual recheck. It preserves extraction version 4 because this change affects decisions, not the stored finding format. The agent now excludes future studies before duplicate matching, claim counting and the decision to refine a crowded search. The saved-score audit also checks the order of primary, study and cutoff timestamps. The test harness rejects future documents at the inference boundary. A historical run needs frozen inputs because a current live source can omit older results or return different rankings.

Tests cover instructions embedded in release notes, exaggerated claims, redirects, untrusted URLs, invalid hosts and refused write requests. They use fixtures and mock transports. The local database checks use the restricted account and roll back test data. Sequence counters can advance. The development API has no user sign-in. Authentication, scheduling and deployment remain outside this phase.

## Running the checks

With the project environment and populated development database ready, run from the project root.

```sh
sh scripts/check-phase6.sh
```

For just the deterministic decision benchmark without PostgreSQL, run `PYTHONPATH=. .venv/bin/python tests/evaluation.py`. Adding `--database` includes duplicate trials. The program exits unsuccessfully for incorrect decisions, unmatched citations, unsupported publication, false merges or escaped duplicates.

For the model and abstract trials, start the existing [local model](intelligence.md#local-trial) separately. Pass the absolute path to the private records directory as the sole argument to the check script. Stop the model when finished. The script makes no public searches and downloads nothing.

- Store each historical record as `<arXiv-version-id>.json` using the exact original Atom record parsed with `backend.intelligence.research.papers` and serialized with `model_dump_json()` without a trailing newline. The benchmark checks the complete file digest, title, version URL and day before any inference.
- The two replication samples use `pair-<arXiv-version-id>.json` and `fresh-<arXiv-version-id>.json` respectively. See `tests/replication_trial.py` for the IDs and abstract checksums. The second sample reports misses so they remain visible.
- Run `PYTHONPATH=. .venv/bin/python tests/model_evaluation.py /absolute/path/to/records` for just the local model. Use `--verbose` only for private review. The script reports false signals, misses and hindsight flags and fails on unsupported scoring, publication or unmatched quotes. Keep record files and generated findings outside Git.

## Resources

The deterministic benchmark took a median of 4.67 ms per case and a maximum of 58.59 ms in one run, including score replay where applicable. The benchmark process peaked at roughly 106 MiB.

The 14 local inferences took a median of 20.69 seconds and a maximum of 33.66 seconds per case, excluding server startup. Peak resident memory was about 3.35 GiB for the inference server and 73 MiB for the client. Timings vary with concurrent work. The model file occupied about 1.03 GiB, Python dependencies 147 MiB, frontend dependencies 150 MiB and the local database about 9 MiB. These figures exclude container layers and workspace overhead. The workspace had about 80 MiB free. Additional capacity is needed before sustained collection.
