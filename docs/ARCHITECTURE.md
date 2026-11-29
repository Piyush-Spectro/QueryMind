# Architecture and interview guide

## One-minute explanation

QueryMind turns a business question into structured SQL using a local Qwen model. A LangGraph state machine makes schema discovery, validation, execution and bounded retries explicit. SQLGlot rejects non-read-only syntax, and SQLite independently enforces restricted read-only access in a time-limited process. Successful results become Pandas DataFrames, deterministic Plotly charts and LLM-selected facts computed from real values. A 30-question benchmark compares single-pass generation with the same workflow allowed two corrections.

## Read the implementation in this order

1. `config.py`: typed, bounded environment configuration.
2. `database.py`: compact schema and the read-only execution boundary.
3. `validation.py`: AST checks before any model SQL reaches SQLite.
4. `prompts.py` and `llm.py`: model contract and structured JSON.
5. `agent.py`: the state and routing decisions.
6. `insights.py` and `visualization.py`: deterministic presentation.
7. `evaluation/compare.py`, `evaluation/run.py`: what counts as a correct result.
8. `app.py`: thin UI around those reusable components.

## Agent state

| Field | Meaning |
|---|---|
| `question` | The original business question, capped at 2,000 characters |
| `schema` | Compact tables/columns/types/PK/FK text |
| `sql` | Latest generated statement |
| `attempts` | SQL, phase, validation flag, error and QueryResult for each attempt |
| `result` | Final QueryResult: columns, tuples, truncation flag and execute/fetch time |
| `error` | Latest actionable failure message |
| `retry_count` | Number of correction calls, never more than two |
| `validated` | Whether the latest statement passed AST validation |
| `fatal` | Connection/model preconditions that should stop rather than retry |
| `insights`, `insight_mode` | Rendered facts and whether AI selection or fallback was used |
| `visualization` | A small chart specification, never executable model code |
| `status` | Running, generated, executed, success or error |
| `latency` | Accumulated seconds per node plus total wall time |

Nodes return state updates. Each failed SQL routes to `correct_sql` if budget remains; otherwise `return_error`. Every correction revisits validation. A separate LangGraph recursion limit is a backstop, while the retry counter is the actual application contract. Schema failures and recognized model unavailability stop immediately. Structured-output errors can use the correction budget.

## Decisions you should be able to defend

**Why LangGraph instead of a free-running agent?** The sequence and retry limit are requirements, so explicit nodes and conditional edges are easier to inspect and test than unconstrained tool choice. A direct Python loop could also work; LangGraph makes state transitions and future instrumentation clear without introducing multiple agents.

**Why no RAG/vector database?** Chinook has only 11 tables. A compact full schema provides complete joins at low complexity. For hundreds of tables, schema selection would become a separate retrieval problem, requiring its own recall evaluation.

**Why SQLGlot and SQLite restrictions?** AST parsing handles comments, nested queries and CTE structure better than keyword filtering. Parser validation is not a security sandbox; an SQLite authorizer and read-only file connection enforce a second boundary. Unknown functions fail closed. Ordinary unknown columns are caught by SQLite and supplied to correction.

**Why a query process?** A progress callback only runs during SQLite VM execution. A parent-enforced deadline can terminate a worker even if it is stuck elsewhere. The tradeoff is process-startup latency. Linux has an additional address-space cap; macOS uses instruction/time/output limits without an equivalent hard process-memory guarantee. This is not production isolation.

**Why facts instead of unconstrained summaries?** A prompt asking a model not to hallucinate is insufficient. The model chooses relevant, precomputed facts; numbers and factual sentence templates are controlled by Python. This reduces expressive freedom and cannot prove that the original SQL answered the business question, but every displayed numerical statement is traceable to returned values.

**Why compare results instead of SQL strings?** Different joins/CTEs can be semantically equivalent. Compare projection values and multiplicity, respect requested ordering, preserve NULLs and tolerate floating-point noise. This still tests equivalence only on one database instance; coincidental agreement remains possible.

**Why not retry semantically wrong SQL?** Without a trusted business oracle, the application cannot reliably distinguish it from a correct result. Error correction receives actual validation/execution errors, not reference answers. The benchmark measures the remaining semantic failures honestly.

## Two-day preparation path

**Day 1:** run the app, trace one successful question, then use the scripted correction test to follow an unsafe statement, an unknown column and a corrected SELECT. Read the SQL safety tests. Manually write the top-artist revenue join and explain why summing invoice totals across invoice lines overcounts revenue.

**Day 2:** run the real-model benchmark, inspect five incorrect queries and compare execution success with accuracy. Explain the recovery denominator, truncation handling, ordering and float tolerance. Read the license notice and privacy/security limitations. Try a larger model on the same benchmark and report the measured tradeoff, including latency.

## Honest resume phrasing before measurements

“Built QueryMind, a local natural-language analytics application using LangGraph, Qwen2.5/Ollama and SQLite, with AST validation, read-only execution, bounded SQL correction and a 30-question result-based evaluation framework.”

After measuring, replace vague performance claims with the actual model, benchmark size, baseline score and corrected score. Do not present software test pass rates as model accuracy.

## Deliberately deferred

Multi-user deployment, authentication, production isolation, fine-tuning, large-schema retrieval and cross-database SQL dialects are outside this initial implementation. Potential extensions should be driven by observed errors in the evaluation, not added merely to expand the technology list.
