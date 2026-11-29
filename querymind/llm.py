"""Current ChatOllama integration; the workflow also accepts a tiny test double."""
import json
from typing import Protocol

import httpx
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from querymind.config import Settings
from querymind.prompts import INSIGHT_SYSTEM, SQL_SYSTEM


class SQLResponse(BaseModel):
    sql: str = Field(min_length=1, max_length=20000)


class FactSelection(BaseModel):
    fact_ids: list[str] = Field(default_factory=list, max_length=3)


class ModelUnavailable(RuntimeError):
    pass


class ModelOutputError(ValueError):
    pass


class AnalyticsModel(Protocol):
    def generate_sql(self, question: str, schema: str, previous_sql: str = "",
                     error: str = "") -> str: ...

    def choose_facts(self, question: str, facts: dict[str, str]) -> list[str]: ...


def check_ollama(settings: Settings) -> dict:
    """Preflight checks installed model and records its digest for reproducibility."""
    try:
        response = httpx.get(settings.ollama_url.rstrip("/") + "/api/tags", timeout=5)
        response.raise_for_status()
        models = response.json()["models"]
        wanted = settings.model if ":" in settings.model else settings.model + ":latest"
        match = next((m for m in models if m["name"] == wanted), None)
        if match is None:
            raise ModelUnavailable(f"Model missing. Run: ollama pull {settings.model}")
        return {"name": match["name"], "digest": match.get("digest"),
                "details": match.get("details", {})}
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise ModelUnavailable("Cannot reach Ollama. Start 'ollama serve' and check OLLAMA_BASE_URL.") from exc


class OllamaModel:
    def __init__(self, settings: Settings):
        self.model = ChatOllama(
            model=settings.model, base_url=settings.ollama_url,
            temperature=settings.temperature, seed=settings.seed,
            num_ctx=settings.num_ctx, num_predict=settings.num_predict,
            client_kwargs={"timeout": settings.llm_timeout},
        )

    def _structured(self, schema, system, payload):
        runnable = self.model.with_structured_output(schema, method="json_schema", include_raw=True)
        try:
            result = runnable.invoke([("system", system), ("human", json.dumps(payload))])
        except (httpx.HTTPError, ConnectionError, TimeoutError) as exc:
            raise ModelUnavailable("Ollama request failed or timed out; check the server and model.") from exc
        if result.get("parsed") is None:
            raise ModelOutputError("The model did not return the required JSON structure.")
        return result["parsed"]

    def generate_sql(self, question, schema, previous_sql="", error=""):
        result = self._structured(SQLResponse, SQL_SYSTEM, {
            "question": question, "schema": schema,
            "previous_sql": previous_sql, "error": error[:500],
        })
        return result.sql

    def choose_facts(self, question, facts):
        return self._structured(FactSelection, INSIGHT_SYSTEM, {
            "question": question, "facts": facts,
        }).fact_ids
