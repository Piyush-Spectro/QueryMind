# QueryMind

**Natural Language to SQL Analytics Agent**

Ask business questions about a music store and inspect the SQL, results, charts and evidence behind each answer. QueryMind is a local Python application using Qwen2.5 through Ollama, an explicit LangGraph workflow, SQLite and Streamlit. No paid API is required.

This is a **bounded agentic workflow**, not a multi-agent system. A query gets one initial attempt and at most two corrections. Successful SQL can still be semantically wrong; a result-based evaluation measures that separately from execution success.

## Quick start

Requires Python **3.11**, [Ollama](https://ollama.com/) and enough memory for your chosen model. The official Chinook v1.4.5 SQLite database is included, so no dataset download is needed.

```bash
git clone https://github.com/Piyush-Spectro/QueryMind.git
cd QueryMind
python3.11 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -e '.[dev]'
cp .env.example .env
ollama pull qwen2.5:3b
ollama serve  # skip if the Ollama application is already running
```

In another terminal, activate the same environment and launch:

```bash
streamlit run app.py
```

For the exact locked dependency versions, install [uv](https://docs.astral.sh/uv/) and use `uv sync --frozen --extra dev --python 3.11`, then `uv run streamlit run app.py`. The normal pip installation uses supported version ranges; `uv.lock` records the tested resolution.

The default model is `qwen2.5:3b`. To try a larger model, run `ollama pull qwen2.5:7b` and set `QUERYMIND_MODEL=qwen2.5:7b`. `qwen2.5:14b` is another option when hardware permits. Model names and endpoints are also editable in the sidebar. Pulling a different model is always an explicit terminal step.

**Model license:** Qwen2.5 **3B** uses the [Qwen Research License](https://ollama.com/library/qwen2.5:3b/blobs/b5c0e5cf74cf), which restricts its grant to non-commercial research/evaluation and calls for a separate license for commercial use. Model weights are not distributed in this repository. Check the license of the exact model tag you use; the application's MIT license does not relicense model weights.

## What you can ask

- Which five artists generated the highest revenue?
- What are the top ten best-selling tracks by units sold?
- Which countries have the highest total sales?
- Calculate the average invoice value by country.
- Compare monthly revenue across available years.
- Who are the top ten customers by total spending?
- Which music genres generate the highest revenue?
- Which ten albums have the most tracks?
- Calculate year-over-year revenue growth.

The bundled data contains 11 tables, 3,503 tracks and invoices dated **2009–2013**. Revenue by artist or genre uses `InvoiceLine.UnitPrice * Quantity`. Country sales use `Invoice.BillingCountry`; customer residence uses `Customer.Country`. Questions about current sales cannot be answered from this historical sample.

## Workflow

```mermaid
flowchart TD
    Start([START]) --> Schema[Discover schema]
    Schema --> Generate[Generate structured SQL]
    Generate --> Validate[Validate SQL AST]
    Validate -->|permitted| Execute[Execute read-only SQL]
    Generate -->|format error| Retry{Corrections remaining?}
    Validate -->|rejected| Retry
    Execute -->|SQL error| Retry
    Retry -->|yes, maximum two| Correct[Correct SQL using schema and error]
    Correct --> Validate
    Correct -->|format error| Retry
    Retry -->|no| Error[Return clear error]
    Schema -->|database unavailable| Error
    Execute -->|success| Insights[Select verified analytical facts]
    Insights --> Chart[Select deterministic visualization]
    Chart --> End([END])
    Error --> End
```

`querymind/agent.py` declares the state, nodes and conditional edges. Schema discovery includes column types, primary keys and foreign keys. All schema fits in a compact prompt, so there is no embedding index or vector database. Prompts live in `querymind/prompts.py`. The model returns a Pydantic-validated JSON object through `ChatOllama.with_structured_output(method="json_schema")`.

The Streamlit UI provides example questions, schema browsing, SQL highlighting, a result table, CSV export, Plotly charts, an analytical summary and per-attempt diagnostics. One analysis is retained across reruns until reset; this is not a conversational memory agent.

### Grounded analytical summaries

Python computes candidate facts from the actual returned DataFrame: row count, scalar values, maxima, minima and means. The LLM selects relevant fact IDs; Python renders their text and numbers. Unknown IDs and model-generated prose are discarded. A computed fallback remains available if insight generation fails. This deliberately limits the richness of the prose in exchange for verifiable numerical statements. It cannot fix a wrong SQL interpretation or claim causal explanations.

All multi-row statistics explicitly refer to returned rows. Empty and truncated results are labeled. Charts use deterministic rules: one numerical cell → KPI; temporal values plus a measure → line; unique categories plus a measure → bar; one numeric column with multiple values → histogram; otherwise → table. Unsupported or ambiguous shapes fall back to a table. No generated Python is executed.

### SQL protections and limits

1. SQLGlot parses a single SQLite SELECT/set operation, including read-only CTEs, and rejects mutating nodes, multiple statements, internal tables and table-valued functions.
2. SQLite opens with `mode=ro`, `query_only=ON` and `trusted_schema=OFF` independently of the parser.
3. The SQLite authorizer permits reads only from discovered user tables and an explicit list of analytical functions. Writes, attachments, PRAGMAs, extensions and file functions are denied for model queries.
4. Every query runs in a disposable process with a parent-enforced wall-clock deadline. SQLite also has a progress-handler instruction budget, parser/column/value limits and a 5 MB result budget. Linux applies an address-space cap; macOS lacks an equivalent reliable hard memory cap here.
5. The UI returns at most 500 rows by default, fetching one extra row to detect truncation. CSV exports neutralize formula-like text. Database strings are not rendered as HTML.

This is a **local educational prototype, not a production-grade database security system**. Use trusted database files and an authorized local user. Read-only access does not prevent disclosure of sensitive data, and prompt injection can still change query intent. There is no authentication, row-level access control, network isolation or production OS sandbox. Binding the UI or Ollama to a public interface requires a different deployment/security design. LangSmith tracing is not enabled by the project; externally enabled tracing or a remote Ollama endpoint may transmit data off-device.

## Evaluation

```bash
# No Ollama needed: execute every reference query against Chinook
python -m evaluation.run --validate-only

# Requires a running Ollama server and the configured model
python -m evaluation.run --output evaluation/results/qwen3b --repeats 1

# Automated correctness, safety and UI tests (no model download)
pytest -q
```

`evaluation/benchmark.json` contains **30 questions**, ten each at easy, medium and hard difficulty. Categories cover selection, filtering, ordering, aggregates, GROUP BY, joins, multi-table joins, subqueries, CTEs, date analysis and window functions. Each item has reference SQL and an ordering flag. Reference queries execute through the same safety layer; truncated references abort evaluation.

Both configurations use the **same schema, model, prompts, seed and SQL safeguards**:

| Configuration | Initial generation | Error corrections |
|---|---|---|
| Baseline | One schema-aware LLM call | None |
| QueryMind | Same initial generation process | At most two |

Runs alternate configuration order, warm the model once and never send reference answers to it. These are independent calls: a seed and temperature zero reduce variability but do not guarantee identical outputs across hardware or Ollama versions. Use multiple repeats and inspect per-question differences.

Recorded metrics include execution success, result accuracy, first-attempt accuracy, correction recovery, average/median latency, average retries and rejection rate, overall and by difficulty. Aliases are ignored; column position and row multiplicity are retained. Ordered results compare positionally; unordered results use matching with float tolerances (`rtol=1e-5`, `atol=1e-6`). NULL matches only NULL. Truncated results never count as correct. See [evaluation protocol](docs/EVALUATION.md) for exact denominators and limitations.

Each run exports `results.json` (metadata, attempts and metrics), `results.csv`, `summary.csv` and an interactive `comparison.html`. Metadata includes model digest, generation settings, package versions, database/benchmark SHA-256, Git commit, platform and Python/SQLite versions. The SQL benchmark excludes the insight LLM call from latency for both configurations; the app separately displays end-to-end response time.

**No real-model accuracy or latency claims are bundled.** Ollama was unavailable during initial development. Scripted model tests exercise the real graph and database but are not model performance measurements. Run the benchmark locally before adding numerical claims to a resume.

## Configuration

Copy `.env.example` to `.env`; real environment variables take precedence.

| Variable | Default | Purpose |
|---|---|---|
| `QUERYMIND_MODEL` | `qwen2.5:3b` | Installed Ollama model |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Inference endpoint |
| `QUERYMIND_DB` | `data/Chinook.sqlite` | Trusted SQLite database; relative to repository root |
| `QUERYMIND_MAX_RETRIES` | `2` | Corrections after initial generation, 0–2 |
| `QUERYMIND_MAX_ROWS` | `500` | Display limit, up to 10,000 |
| `QUERYMIND_QUERY_TIMEOUT` | `5` | Query worker wall-clock seconds, including startup |
| `QUERYMIND_LLM_TIMEOUT` | `120` | Per-request inference timeout in seconds |
| `QUERYMIND_SEED` | `42` | Ollama generation seed |
| `QUERYMIND_NUM_CTX` | `8192` | Model context window |
| `QUERYMIND_NUM_PREDICT` | `1024` | Maximum generated tokens |

Temperature is fixed to zero. The benchmark sets a 10,000-row limit and 0/2 retries for its two configurations, recording those overrides. The benchmark questions and business prompt conventions target Chinook; replacing the database requires adapting both.

## Repository map

```text
app.py                   Streamlit application
querymind/
  config.py              Environment and typed settings
  database.py            Schema discovery and restricted query worker
  validation.py          SQLGlot AST validation
  llm.py                 ChatOllama structured-output adapter
  prompts.py             SQL and fact-selection prompts
  agent.py               LangGraph state machine
  insights.py            Computed facts and grounded summary
  visualization.py       Deterministic Plotly selection
 evaluation/             30-question benchmark, comparator and CLI
 tests/                  Safety, graph, evaluation, chart and UI tests
 data/                   Chinook database and source/hash manifest
 docs/                   Architecture/interview notes and evaluation protocol
 licenses/               Original Chinook license
```

## Troubleshooting

- **Cannot reach Ollama:** start `ollama serve`, verify `OLLAMA_BASE_URL`, then run `ollama list`.
- **Model missing:** pull the exact configured tag. The app does not automatically download weights.
- **Malformed output / repeated SQL errors:** inspect attempts, simplify the question, or try a larger Qwen model. Correction does not detect a logically incorrect query that executes successfully.
- **Query timeout:** reduce query scope. The timeout includes worker startup; constrained machines may need a larger `QUERYMIND_QUERY_TIMEOUT` (maximum 30 seconds).
- **No chart:** a table is intentional for ambiguous columns, repeated categories, more than 40 categories or empty results.
- **Different model scores:** confirm model digest, settings, package lock, database hash and machine. Thirty questions are a small, hand-authored development benchmark, not a general Text-to-SQL leaderboard.

## References and attribution

Original implementation informed by the [LangChain SQL agent tutorial](https://docs.langchain.com/oss/python/langchain/sql-agent), [LangGraph custom SQL workflow](https://docs.langchain.com/oss/python/langgraph/sql-agent), [ChatOllama integration](https://docs.langchain.com/oss/python/integrations/chat/ollama), [Streamlit documentation](https://docs.streamlit.io/) and [SQLGlot](https://github.com/tobymao/sqlglot). No tutorial application was copied wholesale.

- [Chinook](https://github.com/lerocha/chinook-database), Luis Rocha, MIT-style license: bundled v1.4.5 database with the complete original notice in [licenses/Chinook-LICENSE.md](licenses/Chinook-LICENSE.md) and provenance in [data/manifest.json](data/manifest.json).
- [LangGraph](https://github.com/langchain-ai/langgraph/blob/main/LICENSE), [LangChain](https://github.com/langchain-ai/langchain/blob/master/LICENSE), [SQLGlot](https://github.com/tobymao/sqlglot/blob/main/LICENSE) and [Plotly.py](https://github.com/plotly/plotly.py/blob/main/LICENSE.txt): MIT licenses.
- [Streamlit](https://github.com/streamlit/streamlit/blob/develop/LICENSE): Apache-2.0; [Pandas](https://github.com/pandas-dev/pandas/blob/main/LICENSE): BSD-3-Clause. These are installed dependencies and retain their own distributions and notices.
- Qwen model weights are downloaded independently by the user; see the exact model license above.

QueryMind source code is MIT-licensed. Read [architecture and interview notes](docs/ARCHITECTURE.md) for a focused walkthrough of the implementation and tradeoffs.
