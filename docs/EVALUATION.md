# Evaluation

The benchmark checks whether error correction helps the model answer SQL questions. It contains 30 Chinook questions: ten easy, ten medium and ten hard. They cover filters, sorting, aggregates, joins, subqueries, CTEs, dates and window functions.

Each question includes reference SQL, a difficulty, a category and a flag for whether row order matters. Ranking questions specify how to break ties.

## Comparison

| Configuration | SQL attempts |
|---|---|
| Baseline | One attempt |
| QueryMind | One attempt and up to two corrections |

Both use the same model, schema, prompts, seed and SQL checks. Reference answers are never sent to the model. Corrections use validation or execution errors; a wrong query that runs successfully will not be retried.

The runner warms the model once and alternates which configuration runs first. The two configurations make separate model calls. Temperature zero and a fixed seed reduce variation but do not guarantee identical answers. Multiple repeats help show how consistent the results are.

## Run it

Check that every reference query executes:

```bash
python -m evaluation.run --validate-only
```

Start Ollama, pull the configured model, then run:

```bash
python -m evaluation.run --output evaluation/results/qwen3b-run1 --repeats 3
```

Use a new output folder for each experiment. Running again with the same folder replaces the existing files. For matching package versions, install with `uv sync --frozen --extra dev --python 3.11`.

## Metrics

Results are reported overall and for each difficulty. Each repeat counts as another observation.

| Metric | Calculation |
|---|---|
| Execution success | Queries that eventually run / all questions |
| Result accuracy | Final results matching the reference / all questions |
| First-attempt accuracy | First results matching the reference / all questions |
| Correction success | Initial SQL errors that eventually run / initial SQL errors |
| Correction accuracy | Initial SQL errors that eventually give the right result / initial SQL errors |
| Mean and median latency | Time taken per question |
| Average retries | Correction calls / all questions |
| Rejection rate | Questions with at least one SQL validation or authorization rejection / all questions |

Correction rates apply only to QueryMind. They are `null` when there are no initial SQL errors. Model connection and output-format errors count as failures in the overall metrics but are excluded from the SQL-error correction denominator.

A query that runs but returns truncated results counts as an execution success, not a correct answer. Rejection rate includes syntax failures as well as blocked operations; it is not a security benchmark.

Timing includes schema discovery, SQL generation, validation, execution and chart selection. The summary model call is disabled for both configurations. In the app, total response time includes that call too. SQL execution time measures only the query and row fetching inside the worker.

## Comparing results

The comparison uses returned values, not SQL text:

- Column aliases can differ, but column count and position must match.
- NULL matches only NULL. Strings are case-sensitive and do not match numbers.
- Numbers use a relative tolerance of `1e-5` and an absolute tolerance of `1e-6`.
- Ordered results are compared row by row.
- Unordered results match rows while preserving duplicates. The matcher handles cases where several nearby numbers are within tolerance.
- Empty results match if their column counts agree.
- Truncated results never count as correct. A truncated reference stops the evaluation.

The evaluation uses a 10,000-row limit for both configurations. Current questions request ordered results except for scalar answers. Unordered matching is also covered by tests.

## Saved files

| File | Contents |
|---|---|
| `results.json` | Settings, model details, metrics and every SQL attempt |
| `results.csv` | Results for each question and configuration |
| `summary.csv` | Overall metrics and metrics by difficulty |
| `comparison.html` | Result accuracy chart, viewable offline |

Metadata records the model name and digest, generation settings, package versions, Python and SQLite versions, platform, Git commit, dataset and benchmark hashes, row limit and retry settings. Also note your Ollama version, CPU/GPU and available memory when comparing runs.

## Results and limits

Model benchmark results have not been recorded yet. The automated tests use fixed model responses to check the code; they do not measure Qwen's accuracy.

This is a small benchmark for one database. Matching a reference result on Chinook does not prove that two queries are equivalent on every dataset. Reference validation checks that the SQL runs, so review the question and SQL together when editing the benchmark. Keep execution success and result accuracy separate: a correction can improve one without improving the other.
