# QueryMind

QueryMind lets you ask questions about a database in plain English. It writes a SQL query, checks it, runs it, and shows the answer as a table or chart.

It uses Qwen2.5 through Ollama, so it can run locally without a paid API. The sample database is Chinook, a small music store database with artists, albums, tracks, customers and sales.

## Features

- Reads the database schema before writing SQL.
- Checks queries with SQLGlot and runs SQLite in read-only mode.
- Tries up to two corrections when a query fails.
- Shows the SQL, results, charts and time taken for each analysis.
- Creates short summaries using facts calculated from the results.
- Exports results as CSV.
- Includes 30 questions for comparing single-pass generation with error correction.

## Tech stack

Python 3.11 · LangGraph · LangChain/ChatOllama · Qwen2.5 · SQLite · SQLGlot · Pandas · Plotly · Streamlit · Pytest

## Setup

Install Python 3.11 and [Ollama](https://ollama.com/), then:

```bash
git clone https://github.com/Piyush-Spectro/QueryMind.git
cd QueryMind
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
ollama pull qwen2.5:3b
```

On Windows, activate the environment with `.venv\Scripts\activate` and copy `.env.example` to `.env` manually.

Start Ollama if it is not already running:

```bash
ollama serve
```

Open another terminal, activate the environment, and start the app:

```bash
streamlit run app.py
```

Chinook is included in `data/Chinook.sqlite`. There is no separate database setup.

To use the exact dependency versions in `uv.lock`, you can run `uv sync --frozen --extra dev --python 3.11` and `uv run streamlit run app.py` instead.

## Example questions

- Which five artists generated the highest revenue?
- What are the ten best-selling tracks by units sold?
- Which countries have the highest total sales?
- What is the average invoice value by country?
- How does monthly revenue compare across the available years?
- Who are the top ten customers by total spending?
- Which music genres generate the highest revenue?
- Which ten albums have the most tracks?
- What is the year-over-year revenue growth?

The sample data has 11 tables and 3,503 tracks. Sales cover 2009–2013.

## How it works

```mermaid
flowchart TD
    A[Read schema] --> B[Generate SQL]
    B --> C[Validate SQL]
    C -->|Valid| D[Run query]
    C -->|Error| E{Retries left?}
    D -->|Error| E
    B -->|Invalid output| E
    E -->|Yes| F[Correct SQL]
    F --> C
    F -->|Invalid output| E
    E -->|No| G[Return error]
    D -->|Success| H[Summarize results]
    H --> I[Choose chart]
```

LangGraph handles the steps and retry count. The model gets the table names, columns, types and key relationships. If a query fails, it also gets the previous SQL and error message.

For summaries, Python calculates facts such as counts, averages and highest values. The model selects the relevant facts, and Python fills in the numbers. Charts follow simple rules: bar charts for categories, line charts for dates, histograms for a numeric distribution, and a metric for a single number.

See [architecture notes](docs/ARCHITECTURE.md) for the details.

## Configuration

Settings are loaded from `.env`. You can also change the model, endpoint and retry count in the sidebar.

| Setting | Default |
|---|---|
| `QUERYMIND_MODEL` | `qwen2.5:3b` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` |
| `QUERYMIND_DB` | `data/Chinook.sqlite` |
| `QUERYMIND_MAX_RETRIES` | `2` |
| `QUERYMIND_MAX_ROWS` | `500` |
| `QUERYMIND_QUERY_TIMEOUT` | `5` seconds |
| `QUERYMIND_LLM_TIMEOUT` | `120` seconds |
| `QUERYMIND_SEED` | `42` |
| `QUERYMIND_NUM_CTX` | `8192` |
| `QUERYMIND_NUM_PREDICT` | `1024` |

For harder questions, try `qwen2.5:7b` or `qwen2.5:14b` if your machine has enough memory. Pull the model with Ollama before changing the setting. Relative database paths are resolved from the project folder.

## Tests and evaluation

Run the tests without Ollama:

```bash
pytest -q
```

Check all 30 reference queries:

```bash
python -m evaluation.run --validate-only
```

With Ollama running, compare the baseline and QueryMind:

```bash
python -m evaluation.run --output evaluation/results/qwen3b --repeats 1
```

Both use the same model, schema and prompts. The baseline gets one attempt; QueryMind can make two corrections. The evaluation compares returned values with reference results and saves CSV, JSON and an HTML comparison chart.

Model benchmark results have not been recorded yet. See [evaluation notes](docs/EVALUATION.md) for the metrics and [testing notes](docs/TESTING.md) for test coverage.

## Limitations

- A query can run successfully and still answer the wrong question. Retries fix reported errors, not every mistake in the SQL logic.
- Results are capped at 500 rows by default. Summaries, charts and CSV exports use the returned rows; the app labels incomplete results.
- This is a local learning project, not a production database security system. It uses read-only connections, query checks, restricted functions and execution limits. It has no user accounts or row-level permissions.
- Use trusted database files. A remote Ollama endpoint or separately enabled tracing can send data outside your machine.

## Project structure

```text
app.py               Streamlit interface
querymind/           SQL generation, validation, execution and charts
evaluation/          Benchmark questions and evaluation code
tests/               Automated tests
data/                Chinook database and source details
docs/                Architecture, evaluation and testing notes
licenses/            Chinook license
```

## References

- [LangChain SQL agent](https://docs.langchain.com/oss/python/langchain/sql-agent)
- [LangGraph SQL workflow](https://docs.langchain.com/oss/python/langgraph/sql-agent)
- [ChatOllama](https://docs.langchain.com/oss/python/integrations/chat/ollama)
- [SQLGlot](https://github.com/tobymao/sqlglot)
- [Streamlit docs](https://docs.streamlit.io/)
- [Chinook database](https://github.com/lerocha/chinook-database)

## License

The project code uses the [MIT license](LICENSE). Chinook v1.4.5 is by Luis Rocha; its license is included in [licenses/Chinook-LICENSE.md](licenses/Chinook-LICENSE.md), with download details in [data/manifest.json](data/manifest.json).

Qwen2.5-3B uses the [Qwen Research License](https://ollama.com/library/qwen2.5:3b/blobs/b5c0e5cf74cf), which limits its grant to non-commercial research and evaluation. Model weights are downloaded separately. Check the license for the exact model you use.

LangChain, LangGraph, SQLGlot and Plotly use MIT licenses. Streamlit uses Apache-2.0, and Pandas uses BSD-3-Clause. These dependencies keep their own licenses.
