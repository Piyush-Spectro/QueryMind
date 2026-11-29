"""Deterministic chart selection; model output is never executable plotting code."""
import re

import pandas as pd
import plotly.express as px


def select_visualization(frame: pd.DataFrame) -> dict:
    if frame.empty or frame.columns.duplicated().any():
        return {"kind": "table"}
    numbers = list(frame.select_dtypes(include="number").columns)
    if frame.shape == (1, 1) and numbers:
        return {"kind": "kpi", "value": numbers[0]}
    temporal = []
    for col in frame:
        values = frame[col].dropna().astype(str)
        if len(values) and (pd.api.types.is_datetime64_any_dtype(frame[col]) or
            (re.search(r"date|month|year|period", str(col), re.I) and
             values.str.fullmatch(r"\d{4}(-\d{2})?(-\d{2})?( .*)?").all())):
            temporal.append(col)
    measures = [c for c in numbers if c not in temporal]
    if temporal and measures and frame[temporal[0]].is_unique:
        return {"kind": "line", "x": temporal[0], "y": measures[0]}
    categories = [c for c in frame if c not in numbers and c not in temporal]
    if categories and numbers and len(frame) <= 40 and frame[categories[0]].is_unique:
        return {"kind": "bar", "x": categories[0], "y": numbers[0]}
    if len(frame.columns) == 1 and numbers and len(frame) > 1:
        return {"kind": "histogram", "x": numbers[0]}
    return {"kind": "table"}


def create_chart(frame: pd.DataFrame, config: dict):
    kind = config["kind"]
    try:
        if kind == "line":
            chart = px.line(frame.sort_values(config["x"]), x=config["x"], y=config["y"], markers=True)
        elif kind == "bar":
            chart = px.bar(frame, x=config["x"], y=config["y"])
        elif kind == "histogram":
            chart = px.histogram(frame, x=config["x"])
        else:
            return None
        chart.update_layout(template="plotly_white", colorway=["#176B59"],
                            margin=dict(l=10, r=10, t=20, b=20), height=390)
        return chart
    except (KeyError, ValueError, TypeError):
        return None
