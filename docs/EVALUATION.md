# Evaluation protocol

## What the experiment isolates

The baseline and QueryMind both receive the full compact schema and identical SQL prompts. Their only configured difference is the number of allowed corrections: zero versus two. QueryMind corrects format, validation and execution errors. It does **not** consult reference answers and cannot recognize incorrect business logic in SQL that executes successfully.

`evaluation.run` makes independent model calls, alternates which configuration runs first per question/repeat and performs one warmup call. Keep the machine, Ollama service, model digest and settings constant. Close competing GPU workloads. Repeat experiments when comparing models. Temperature zero plus a fixed seed is not a guarantee of bit-for-bit determinism. First-attempt accuracy may differ across independent runs; investigate that before attributing every accuracy difference to correction.

The 30 development questions are hand-authored, English, single-turn and specific to Chinook. They include deterministic tie-breaking instructions for ranking queries. They are not held-out Spider/BIRD tests. There are ten easy, ten medium and ten hard questions. The SQL judge does not score arbitrary chat explanations.

## Exact metric definitions

All denominators include failed questions unless explicitly described otherwise. Repeated runs count as separate observations.

| Metric | Definition |
|---|---|
| Execution success rate | Final queries successfully executed / all questions |
| Execution accuracy | Final results equivalent to reference / all questions |
| First-attempt accuracy | Initial results equivalent to reference / all questions |
| Error correction success rate | Initially invalid or SQL-execution-failed queries that eventually execute / those initial SQL errors; QueryMind only |
| Error correction accuracy | Initially invalid or SQL-execution-failed queries eventually matching the reference / those initial SQL errors |
| Mean / median latency | Wall time from schema discovery through SQL and deterministic chart selection, across all questions |
| Average retries | Number of correction calls / all questions |
| Rejection rate | Questions with at least one AST rejection or SQLite authorization rejection / all questions |

A zero-sized correction denominator is `null`, not 0% or 100%. Baseline correction rates are `null` because correction is disabled. Generation/transport failures remain failures in overall metrics but are excluded from SQL-error recovery denominators. Format failures can be corrected by the graph but are recorded separately as generation errors. Rejection rate is not an adversarial security score: the benchmark contains ordinary business questions, and AST rejections can include syntax errors as well as prohibited operations. Per-attempt errors permit further analysis.

Successful but truncated SQL counts toward execution success, **never** result accuracy. Insights are disabled in both benchmark configurations so their extra LLM call does not confound SQL correction timing. UI total latency includes insights. SQLite `execution_seconds` measures execute/fetch inside the worker; graph execution-node time also includes process startup and IPC.

## Value comparison

- Column names/aliases are ignored, but column count and position must match the question's requested projection.
- NULL equals only NULL. Text is case-sensitive and distinct from numeric types.
- Integers and floats compare with `math.isclose(rel_tol=1e-5, abs_tol=1e-6)`.
- Ordered answers require positional equality. Ties in reference rankings use the specified stable secondary key.
- Unordered answers use bipartite matching; duplicates retain their multiplicity. This avoids greedy matching errors with nearby floats. It is quadratic in pair comparisons and intended for this small benchmark.
- Empty results are equal only if both are empty and column counts match.
- Truncated answers are always rejected as incomplete.

All current questions request stable output ordering except scalar answers; the comparator also has dedicated unordered-result and duplicate tests. No SQL-string exact matching or reference-query prompting is used.

## Artifacts and reproduction

Run from a clean checkout:

```bash
uv sync --frozen --extra dev --python 3.11
uv run python -m evaluation.run --validate-only
ollama pull qwen2.5:3b
# Start ollama serve if needed, then:
uv run python -m evaluation.run --output evaluation/results/qwen3b-run1 --repeats 3
```

Record the Ollama version (`ollama --version`), CPU/GPU model and available memory alongside the generated files. The output contains the model tag/digest, platform, package versions, generation settings, dataset version and hashes, benchmark hash, Git revision, row/retry overrides and comparison tolerances. Use a different output directory for every experiment; the CLI replaces files with matching names in that directory. Results are ignored by Git by default so incomplete experiments are not mistaken for published measurements.

The output chart is self-contained HTML and works offline. `results.json` preserves generated SQL and every attempt's phase/error, so incorrect answers can be inspected manually. Reference validation checks that SQL executes, not that an external oracle has proven each natural-language interpretation; manually review reference queries when modifying the benchmark.

## Reporting honestly

No real-model scores are included in the initial repository. A successful automated test with a scripted model is software verification, not evidence of Qwen accuracy. After running the experiment, report the dataset size, model tag/digest, hardware, repetitions and both execution and result accuracy. A correction can improve execution without improving accuracy. Report regressions and no-change cases too.
