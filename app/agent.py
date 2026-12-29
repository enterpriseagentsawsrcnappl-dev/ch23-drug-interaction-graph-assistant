"""Graph-query agent: one plain loop per question (no LangGraph; there is no approval gate or branching workflow).

Steps: refuse dosing or clinical questions -> route to one template -> run it on the graph -> search passages
-> answer with the graph path, or mark the answer unsupported when no graph path exists.
Every question is logged, including refusals.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings
from app.llm import RouterModel
from app.store import Store
from app.tools import find_entities, format_path, is_clinical, log_query, run_template, search_passages

REFUSAL_TEXT = ("I cannot answer dosing or clinical questions. This assistant answers research questions about "
                "how compounds, targets and pathways connect. Please ask a clinician for medical advice.")


@dataclass
class Result:
    status: str                      # "supported", "unsupported" or "refused"
    answer: str | None
    template: str | None
    paths: list[list[dict[str, str]]] = field(default_factory=list)
    passages: list[dict[str, Any]] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    elapsed_ms: float = 0.0


class GraphAgent:
    def __init__(self, store: Store, model: RouterModel, settings: Settings) -> None:
        self._store = store
        self._model = model
        self._settings = settings

    def ask(self, question: str) -> Result:
        started = time.perf_counter()
        trace: list[str] = []
        if is_clinical(question):
            trace.append("refused:clinical-or-dosing")
            log_query(self._store, question, None, "refused", 0, 0, trace)
            return Result("refused", REFUSAL_TEXT, None, trace=trace, elapsed_ms=_ms(started))

        template = self._model.route(question)
        trace.append(f"template:{template}")
        entities = find_entities(self._store, question)
        trace.append(f"entities:{len(entities)}")
        paths = run_template(self._store, template, entities, self._settings.max_depth)
        trace.append(f"paths:{len(paths)}")
        passages = search_passages(self._store, question, [e["name"] for e in entities], self._settings.passage_limit)
        trace.append(f"passages:{len(passages)}")

        if paths:
            status = "supported"
            answer = "Graph path(s): " + " | ".join(format_path(p) for p in paths[:3])
        else:
            status = "unsupported"
            answer = "Unsupported: no graph path answers this question. Passages below are context only."
        log_query(self._store, question, template, status, len(paths), len(passages), trace)
        return Result(status, answer, template, paths=paths, passages=passages, trace=trace, elapsed_ms=_ms(started))


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)
