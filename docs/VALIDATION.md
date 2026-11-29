# Initial validation

Validated on 29 November 2026 with Python 3.11.18 on macOS arm64 and the dependency resolution in `uv.lock`.

- 60 application tests passed in the full suite: SQL restrictions, authorizer, read-only access, query limits, retries, result comparison, chart selection, grounded summaries and Streamlit interactions.
- Two additional tests passed against the real ChatOllama adapter with mocked HTTP responses, covering structured output and malformed JSON.
- All 30 reference SQL queries executed successfully against the bundled Chinook v1.4.5 database.
- The Streamlit server started successfully and its health endpoint returned `ok`.
- Visual inspection through the browser automation tool was unavailable because the tool failed. Streamlit AppTest covered rendered widgets and interactions; it does not establish pixel-level visual quality.
- Ollama was not installed/running in the development environment. No real Qwen inference or model-performance benchmark was run. No accuracy, correction-improvement or inference-latency claims are made.

GitHub Actions runs the full test suite on Python 3.11/Linux for every push and pull request. The workflow status is the source of truth for remote CI results.
