# Architecture

The app has three main parts: the Streamlit interface, a LangGraph workflow, and the SQLite query runner. The UI calls the workflow and displays its output.

## Query flow

1. Read the database schema, including columns, types, primary keys and foreign keys.
2. Send the schema and question to the model. The response must contain SQL in a JSON object.
3. Parse the SQL with SQLGlot and check that it is a single read-only query.
4. Run it through the restricted SQLite connection.
5. If validation or execution fails, send the SQL and error back to the model. Allow at most two corrections, checking each new query before running it.
6. Calculate summary facts and choose a chart from the results.

The workflow stops with an error if the database is unavailable or the retry limit is reached. Known model connection errors also stop the run. The graph has a separate step limit as a backup against loops.

## Main files

| File | Purpose |
|---|---|
| `config.py` | Settings and their allowed ranges |
| `database.py` | Schema discovery and query execution |
| `validation.py` | SQL parsing and checks |
| `llm.py` | Ollama calls and structured responses |
| `prompts.py` | SQL and summary prompts |
| `agent.py` | Graph nodes, routing and state |
| `insights.py` | Summary facts |
| `visualization.py` | Chart selection |

## Workflow state

The state carries the question, schema, latest SQL, previous attempts, result, error, retry count, summary, chart settings and timings. Each attempt stores its SQL, validation status, error and result.

This keeps the steps easy to follow and lets the UI show what happened during each attempt. The benchmark uses the same records to check first-attempt accuracy and correction results.

## Schema and SQL

Chinook has only 11 tables, so the full schema fits in the prompt. A separate schema search or vector database would add little value here.

The SQL prompt includes two useful business rules. Artist and genre revenue comes from `InvoiceLine.UnitPrice * Quantity`. Country sales use `Invoice.BillingCountry`, while customer location uses `Customer.Country`. Summing invoice totals after joining invoice lines would count the same invoice more than once.

## Query safety

SQLGlot checks the query structure rather than looking for a list of words. It rejects writes, multiple statements, internal tables and unsupported operations. Read-only CTEs and set operations are allowed.

SQLite adds separate checks:

- The file opens in read-only mode, with `query_only` enabled.
- An authorizer allows reads from known tables and a list of analytical functions.
- Queries run in a separate process that can be stopped after a timeout.
- Row count, output size, query complexity and SQLite instruction limits control resource use.
- Linux also applies a process address-space limit. The same hard memory limit is not available on macOS.

The separate process adds some startup time. It also lets the app stop a query even when SQLite's progress callback is not running. These checks are intended for local use with trusted databases, not public multi-user hosting.

## Summaries and charts

Python calculates counts, scalar values, maxima, minima and means from the returned rows. The model chooses up to three fact IDs. The app renders the matching facts and ignores unknown IDs. If the model cannot choose facts, it shows a computed summary instead.

This keeps the numbers tied to the results. It does not prove that the SQL answered the question correctly. Summaries always describe the returned rows, including when a result is truncated.

Chart selection uses simple rules:

| Result shape | Display |
|---|---|
| One numeric value | Metric |
| Dates and a numeric measure | Line chart |
| Unique categories and a numeric measure | Bar chart |
| One numeric column with several values | Histogram |
| Empty or unsuitable data | Table |

Repeated categories, more than 40 categories and other ambiguous shapes fall back to a table. The model does not generate plotting code.

## Current scope

The app handles one question at a time and keeps the latest result until reset. It has no conversation memory, authentication or fine-tuning. The prompts and benchmark target Chinook; another database may need different business rules and evaluation questions.
