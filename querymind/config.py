"""Explicit configuration shared by the UI, agent and evaluation CLI."""
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseModel):
    db_path: Path = ROOT / "data/Chinook.sqlite"
    model: str = "qwen2.5:3b"
    ollama_url: str = "http://localhost:11434"
    max_retries: int = Field(default=2, ge=0, le=2)
    max_rows: int = Field(default=500, ge=1, le=10000)
    query_timeout: float = Field(default=5, ge=0.05, le=30)
    llm_timeout: float = Field(default=120, ge=1, le=600)
    seed: int = 42
    num_ctx: int = Field(default=8192, ge=2048, le=32768)
    num_predict: int = Field(default=1024, ge=128, le=4096)
    temperature: float = 0.0

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / ".env", override=False)
        names = {"db_path": "QUERYMIND_DB", "model": "QUERYMIND_MODEL",
                 "ollama_url": "OLLAMA_BASE_URL", "max_retries": "QUERYMIND_MAX_RETRIES",
                 "max_rows": "QUERYMIND_MAX_ROWS", "query_timeout": "QUERYMIND_QUERY_TIMEOUT",
                 "llm_timeout": "QUERYMIND_LLM_TIMEOUT", "seed": "QUERYMIND_SEED",
                 "num_ctx": "QUERYMIND_NUM_CTX", "num_predict": "QUERYMIND_NUM_PREDICT"}
        values = {k: os.environ[v] for k, v in names.items() if v in os.environ}
        if "db_path" in values and not Path(values["db_path"]).is_absolute():
            values["db_path"] = ROOT / values["db_path"]
        return cls(**values)
