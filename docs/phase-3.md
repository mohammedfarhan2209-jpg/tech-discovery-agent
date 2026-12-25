# Phase 3 acceptance record

**Complete for the local development build.** The [roadmap](phase-0.md#security-and-acceptance) requires the intelligence agent to withhold unsupported reports and reproduce scores from cited evidence. The checks below exercise both requirements. No minimum number of discoveries is required.

## Repeat the checks

Use the existing project environment, an initialized local PostgreSQL development database through migration 003 and an ingested candidate set. From the project root run the following command.

```sh
sh scripts/check-phase3.sh
```

This runs lint, the backend tests, database permission and replay checks, assessment lifecycle checks and a read-only coverage report. The database fixtures roll back. Run when no scan or assessment batch is active. To include the synthetic model comparison, start the [loopback model](intelligence.md#local-trial) separately and run `sh scripts/check-phase3.sh --model`. Stop the model after the trial. The checks require no paid service, external search or scheduled job.

## Results

| Check | Observed outcome |
| --- | --- |
| Automated backend suite | 331 passed |
| Unsupported evidence | Missing, conflicting, off-topic, truncated and ungrounded evidence prevented verification. A revision of the same paper failed the independence test. |
| Scoring boundary | A controlled 75-point example qualified at 75 and was rejected at 76. Both decisions reproduced from PostgreSQL using stored citations and again with the original fixture documents. |
| Changed report | An altered score disappeared from verified results and the status count. An older decision stayed hidden. |
| Local Qwen3 trial | All 12 selected citations matched the assigned synthetic evidence. The three axes scored 50, 56.25 and 50. The unrounded mean was below 75 and the replay reproduced the rejection. |
| Discovery regression | Replaying 363 observations added no candidates. A simulated failure preserved the checkpoint. |
| Client regression | Two frontend tests passed. Type checking, production build and the six simulation checks at 390 and 1280 pixels passed. |

The live database contained 363 candidates. Of 15 assessed candidates, 10 remained in ordinary review and five were emerging signals. None had qualified for independent comparison or a verified score. These are separate from the synthetic scoring trials. The remaining 348 leads are pending research.

## Scope and limitations

The agent runs on demand. Evidence checks use bounded searches, sentence matching and local model judgments. The verification rules can miss relevant work, and reproducible arithmetic cannot establish that a rating is accurate. The [replay instructions](intelligence.md#offline-score-checks) distinguish checking a stored score from rechecking the original source documents. Full documents are not automatically archived.

This phase changed research retrieval, evidence matching, model constraints, decision rules, score checks, read-only reporting, tests and documentation. The dashboard, durable memory, broader historical evaluation and deployment remain later phases. No schedule or public service was enabled.

Proposed commit: `feat: complete Phase 3 evidence validation and reproducible scoring`
