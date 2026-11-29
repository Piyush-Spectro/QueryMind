"""LLM-selected, deterministically rendered facts: no free-form numeric claims."""
import math

import pandas as pd


def number(value) -> str:
    return format(float(value), ".6g")


def build_facts(frame: pd.DataFrame) -> dict[str, str]:
    if frame.empty:
        return {"rows": "The query returned no rows."}
    facts = {"rows": f"The displayed result contains {len(frame)} rows."}
    labels = [c for c in frame if not pd.api.types.is_numeric_dtype(frame[c])]
    for col in frame.select_dtypes(include="number").columns:
        series = frame[col].dropna()
        if series.empty or not all(math.isfinite(float(x)) for x in series):
            continue
        if len(frame) == 1:
            facts[f"{col}:value"] = f"{col}: {number(series.iloc[0])}."
            continue
        high, low = series.idxmax(), series.idxmin()
        suffix = f" ({str(frame.loc[high, labels[0]])[:160]})" if labels else ""
        facts[f"{col}:max"] = f"Among returned rows, the highest {col} is {number(series.max())}{suffix}."
        suffix = f" ({str(frame.loc[low, labels[0]])[:160]})" if labels else ""
        facts[f"{col}:min"] = f"Among returned rows, the lowest {col} is {number(series.min())}{suffix}."
        facts[f"{col}:mean"] = f"The mean {col} across non-null returned values is {number(series.mean())}."
    return facts


def generate_insights(question, result, model) -> tuple[list[str], str]:
    facts = build_facts(result.dataframe())
    mode = "AI-selected verified facts"
    try:
        ids = model.choose_facts(question, facts) if result.rows else ["rows"]
        ids = list(dict.fromkeys(key for key in ids if key in facts))[:3]
        if not ids:
            raise ValueError("No usable fact IDs")
    except Exception:
        ids = list(facts)[:3]
        mode = "Computed summary (AI selection unavailable)"
    statements = [facts[key] for key in ids]
    if result.truncated:
        statements.insert(0, "Results are truncated. These facts describe only the displayed rows.")
    return statements, mode
