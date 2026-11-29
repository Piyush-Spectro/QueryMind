"""A single, bounded LangGraph state machine, not a multi-agent system."""
from time import perf_counter
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from querymind.config import Settings
from querymind.database import compact_schema, discover_schema, execute_query
from querymind.insights import generate_insights
from querymind.llm import AnalyticsModel, ModelUnavailable
from querymind.validation import validate_sql
from querymind.visualization import select_visualization


class AgentState(TypedDict, total=False):
    question: str
    schema: str
    sql: str
    attempts: list[dict[str, Any]]  # each SQL, phase, error, validity and result
    result: Any  # QueryResult or None; DataFrame is constructed only when needed
    error: str
    retry_count: int  # correction calls, at most Settings.max_retries (0..2)
    insights: list[str]
    insight_mode: str
    visualization: dict
    status: str
    validated: bool
    fatal: bool
    latency: dict[str, float]


class QueryMind:
    def __init__(self, settings: Settings, model: AnalyticsModel, *, analyze=True):
        self.settings, self.model, self.analyze = settings, model, analyze
        graph = StateGraph(AgentState)
        nodes = {"discover_schema": self.discover, "generate_sql": self.generate,
                 "validate_sql": self.validate, "execute_sql": self.execute,
                 "correct_sql": self.correct, "generate_insights": self.insights,
                 "select_visualization": self.visualize, "return_error": self.fail}
        for name, function in nodes.items():
            graph.add_node(name, self.timed(name, function))
        graph.add_edge(START, "discover_schema")
        graph.add_conditional_edges("discover_schema", lambda s: "return_error" if s["error"] else "generate_sql")
        for name in ("generate_sql", "correct_sql"):
            graph.add_conditional_edges(name, lambda s: self.route_error(s) if s["error"] else "validate_sql")
        graph.add_conditional_edges("validate_sql", lambda s: self.route_error(s) if s["error"] else "execute_sql")
        graph.add_conditional_edges("execute_sql", lambda s: self.route_error(s) if s["error"] else "generate_insights")
        graph.add_edge("generate_insights", "select_visualization")
        graph.add_edge("select_visualization", END)
        graph.add_edge("return_error", END)
        self.graph = graph.compile()

    @staticmethod
    def timed(name, function):
        def wrapped(state):
            start = perf_counter()
            update = function(state)
            latency = dict(state.get("latency", {}))
            latency[name] = latency.get(name, 0) + perf_counter() - start
            return {**update, "latency": latency}
        return wrapped

    def route_error(self, state):
        return ("correct_sql" if not state.get("fatal") and
                state["retry_count"] < self.settings.max_retries else "return_error")

    def discover(self, state):
        try:
            return {"schema": compact_schema(discover_schema(self.settings.db_path)), "error": ""}
        except Exception as exc:
            return {"error": str(exc), "fatal": True}

    def _generate(self, state, correction=False):
        retries = state["retry_count"] + int(correction)
        try:
            sql = self.model.generate_sql(state["question"], state["schema"],
                                          state.get("sql", "") if correction else "",
                                          state["error"] if correction else "")
            attempt = {"sql": sql, "phase": "generated", "error": "", "validated": False,
                       "result": None}
            return {"sql": sql, "error": "", "validated": False, "retry_count": retries,
                    "attempts": state["attempts"] + [attempt], "status": "generated"}
        except Exception as exc:
            attempt = {"sql": "", "phase": "generation", "error": str(exc)[:500],
                       "validated": False, "result": None}
            return {"sql": "", "error": attempt["error"], "retry_count": retries,
                    "attempts": state["attempts"] + [attempt], "validated": False,
                    "fatal": isinstance(exc, ModelUnavailable)}

    def generate(self, state):
        return self._generate(state)

    def correct(self, state):
        return self._generate(state, correction=True)

    @staticmethod
    def update_attempt(state, **changes):
        return state["attempts"][:-1] + [{**state["attempts"][-1], **changes}]

    def validate(self, state):
        try:
            sql = validate_sql(state["sql"])
            return {"sql": sql, "validated": True, "error": "",
                    "attempts": self.update_attempt(state, validated=True, phase="validated")}
        except Exception as exc:
            return {"error": str(exc)[:500], "validated": False,
                    "attempts": self.update_attempt(state, phase="validation", error=str(exc)[:500])}

    def execute(self, state):
        try:
            result = execute_query(self.settings.db_path, state["sql"],
                                   self.settings.max_rows, self.settings.query_timeout)
            return {"result": result, "error": "", "status": "executed",
                    "attempts": self.update_attempt(state, phase="executed", result=result)}
        except Exception as exc:
            return {"error": str(exc)[:500], "attempts": self.update_attempt(
                state, phase="execution", error=str(exc)[:500])}

    def insights(self, state):
        if not self.analyze:
            return {"insights": [], "insight_mode": "Disabled for SQL benchmark"}
        statements, mode = generate_insights(state["question"], state["result"], self.model)
        return {"insights": statements, "insight_mode": mode}

    def visualize(self, state):
        return {"visualization": select_visualization(state["result"].dataframe()),
                "status": "success"}

    def fail(self, state):
        return {"status": "error", "error":
                f"Analysis stopped after {len(state['attempts'])} SQL attempts. {state['error']}"}

    def run(self, question: str, on_update=None) -> AgentState:
        if not question.strip() or len(question) > 2000:
            raise ValueError("Enter a question between 1 and 2,000 characters.")
        state = {"question": question.strip(), "schema": "", "sql": "", "attempts": [],
                 "result": None, "error": "", "retry_count": 0, "insights": [],
                 "visualization": {"kind": "table"}, "status": "running", "validated": False,
                 "fatal": False, "latency": {}}
        start = perf_counter()
        for update in self.graph.stream(state, stream_mode="updates", config={"recursion_limit": 30}):
            for node, values in update.items():
                state.update(values)
                if on_update:
                    on_update(node, state)
        state["latency"]["total"] = perf_counter() - start
        return state
