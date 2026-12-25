from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from .policy import (
    Evaluation,
    Finding,
    baseline_issue,
    eligible,
    evidence_gaps,
    measured_comparison,
    missing_topics,
    norm,
    preflight,
    quoted,
    research_plan,
    score,
    supported_advance,
    suspect,
)


class State(TypedDict, total=False):
    docs: list
    trace: list[str]
    decision: str
    reason: str
    finding: Finding
    evidence_gaps: dict[str, str]
    evaluation: Evaluation
    scores: dict
    research_plan: dict


def stop(reason, decision="review"):
    return {"decision": decision, "reason": reason}


def build(research, infer, now, threshold):
    if not 0 <= threshold <= 100:
        raise ValueError

    def verify(s):
        primary = s["docs"][0]
        issue = preflight(primary, now)
        if issue:
            return stop(issue, "reject" if issue in ("stale", "routine") else "review")
        if primary.kind != "primary":
            return stop("primary evidence unavailable")
        return {}

    def investigate(s):
        primary = s["docs"][0]
        finding = infer(Finding, [primary], now)
        if not quoted(finding.support, primary.body) or suspect(
            finding.model_dump_json()
        ):
            return stop("unsupported summary")
        if finding.novelty == "routine":
            return stop("routine", "reject")
        return {"finding": finding}

    def corroborate(s):
        p = s["docs"][0]
        studies = research(p)
        conflicts = [x for x in studies if x.kind == "conflict" and x.date <= now]
        if conflicts:
            return {**stop("conflicting evidence"), "docs": [p, *conflicts]}
        independent = [x for x in studies if eligible(p, x, now)]
        if not independent:
            return {
                **stop("no independent replication"),
                "research_plan": research_plan(p, s["finding"].baseline),
            }
        # Prefer a pair that can support all mandatory checks. Never rank
        # by size of the reported improvement or by model-generated scores.
        baseline = s["finding"].baseline
        primary_gain = measured_comparison(p.body, baseline)

        def coverage(study):
            measured = measured_comparison(study.body, baseline)
            gaps = missing_topics([p, study])
            return (primary_gain or measured, -len(gaps), measured)

        selected = max(independent, key=coverage)
        return {"docs": [p, selected]}

    def compare(s):
        f = s["finding"]
        if any(
            norm(v) in ("unknown", "n/a", "none", "not specified")
            for v in f.model_dump().values()
        ):
            return stop("incomplete comparison")
        issue = baseline_issue(s["docs"][0], f.baseline)
        if issue:
            return stop(issue)
        if not any(measured_comparison(d.body, f.baseline) for d in s["docs"]):
            return stop("missing quantified comparison")
        gaps = missing_topics(s["docs"])
        if gaps:
            return {**stop("missing indicator evidence"), "evidence_gaps": gaps}
        if not supported_advance(s["docs"][0], f):
            return stop("unsupported advance")
        evaluation = infer(Evaluation, s["docs"], now)
        try:
            scores = score(evaluation, s["docs"], f.baseline)
        except ValueError as exc:
            return {**stop(str(exc)), "evidence_gaps": evidence_gaps(evaluation)}
        return {"scores": scores, "evaluation": evaluation}

    def decide(s):
        if s["scores"]["overall"] < threshold:
            return stop("below threshold", "reject")
        return stop("passed evidence and score checks", "publish")

    graph = StateGraph(State)
    nodes = {
        "verify": verify,
        "research": investigate,
        "corroborate": corroborate,
        "compare_and_score": compare,
        "decide": decide,
    }

    def wrap(name, fn):
        def step(s):
            return {**fn(s), "trace": [*s["trace"], name]}

        return step

    def route(target):
        return lambda s: END if s.get("decision") else target

    previous = START
    for name, fn in nodes.items():
        graph.add_node(name, wrap(name, fn))
        if previous == START:
            graph.add_edge(START, name)
        else:
            graph.add_conditional_edges(previous, route(name))
        previous = name
    graph.add_edge(previous, END)
    return graph.compile()


@tracing_context(enabled=False)
def assess(primary, research, infer, now, threshold=75):
    return build(research, infer, now, threshold).invoke(
        {"docs": [primary], "trace": []}
    )
