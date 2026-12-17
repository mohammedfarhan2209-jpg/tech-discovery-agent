"""Offline orchestration contract. Only the host supplies lookup tools."""

from collections.abc import Callable
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    origin: str = Field(pattern=r"^[a-z-]{1,40}$")
    kind: Literal["primary", "corroboration", "conflict"]


class State(TypedDict):
    evidence: list[Evidence]
    trace: list[str]
    attempts: int
    decision: str


def build_graph(lookup: Callable[[str], Evidence | None]):
    def assess(state: State):
        facts = state["evidence"]
        originals = {f.origin for f in facts if f.kind == "primary"}
        independent = {f.origin for f in facts if f.kind == "corroboration"} - originals
        if any(f.kind == "conflict" for f in facts):
            decision = "Review conflict"
        elif originals and independent:
            decision = "Ready for analysis"
        elif state["attempts"] >= 2:
            decision = "Defer"
        else:
            decision = (
                "Find independent evidence" if originals else "Find original source"
            )
        return {"decision": decision, "trace": [*state["trace"], decision]}

    def research(state: State):
        item = lookup(state["decision"])
        evidence = list(state["evidence"])
        if item is not None:
            evidence.append(Evidence.model_validate(item))
        return {"evidence": evidence, "attempts": state["attempts"] + 1}

    graph = StateGraph(State)
    graph.add_node("assess", assess)
    graph.add_node("research", research)
    graph.add_edge(START, "assess")
    graph.add_conditional_edges(
        "assess", lambda s: "research" if s["decision"].startswith("Find ") else END
    )
    graph.add_edge("research", "assess")
    return graph.compile()


Scenario = Literal["supported", "missing", "conflict"]


@tracing_context(enabled=False)
def simulate(case: Scenario):
    def fixture(request: str):
        if request == "Find original source":
            return Evidence(origin="lab", kind="primary")
        if case == "missing":
            return None
        return Evidence(
            origin="journal", kind="conflict" if case == "conflict" else "corroboration"
        )

    result = build_graph(fixture).invoke(
        {"evidence": [], "trace": [], "attempts": 0, "decision": ""}
    )
    return {k: result[k] for k in ("decision", "trace", "attempts")}
