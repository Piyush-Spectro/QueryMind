# Testing

Run the tests from the project folder:

```bash
pytest -q
```

The tests cover:

- Read-only SQL, blocked operations and restricted functions.
- Schema discovery, row limits, timeouts and empty results.
- Successful queries, correction attempts and the retry limit.
- Result comparison, NULL values, duplicate rows and floating-point tolerance.
- Chart selection and summaries based on returned data.
- Streamlit example selection, analysis, reset and connection errors.
- ChatOllama structured output with mocked HTTP responses.

The tests do not need Ollama. Fixed model responses make failures repeatable. GitHub Actions runs the suite on Python 3.11 and Linux.

All 30 reference queries are checked against the included Chinook database. You can run that check separately:

```bash
python -m evaluation.run --validate-only
```

To test actual model answers, start Ollama and follow the [evaluation steps](EVALUATION.md). UI tests check widgets and interactions; check the layout in a browser when changing the interface.
