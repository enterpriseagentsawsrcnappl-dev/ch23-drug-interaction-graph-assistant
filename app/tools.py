"""Tools for the graph assistant: entity lookup, template queries, path finding, passage search, logging.

Every function is plain Python; the agent, the REST API and the MCP server all call these.
Graph queries come only from the fixed template library in `run_template`; no free-form query text runs.
"""

from __future__ import annotations

import re
from collections import defaultdict, deque
from datetime import UTC, datetime
from typing import Any

from app.llm import tokens
from app.store import Store

REFUSAL_RE = re.compile(
    r"\bdos(?:e|es|age|ing)\b|\bmg\b|\bmilligrams?\b|\bhow (?:much|many)\b|\bshould i take\b|"
    r"\bprescri(?:be|ption)\b|\bclinical advice\b|\bdiagnos\w*|\bmy patient\b|\bpregnan\w*|\btreat (?:me|my)\b",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def utcnow() -> datetime:
    return datetime.now(UTC)


def is_clinical(question: str) -> bool:
    """Dosing and clinical-advice questions are refused before any routing happens."""
    return bool(REFUSAL_RE.search(question))


def mask(text: str) -> str:
    return EMAIL_RE.sub("[email masked]", text)


def find_entities(store: Store, text: str) -> list[dict[str, Any]]:
    """Nodes named in the text, in the order they appear in the question."""
    low = text.lower()
    hits: list[tuple[int, dict[str, Any]]] = []
    for node in store.list("node"):
        names = [node["name"], *node.get("aliases", [])]
        positions = [low.find(n.lower()) for n in names if n.lower() in low]
        if positions:
            hits.append((min(positions), node))
    return [node for _, node in sorted(hits, key=lambda h: h[0])]


def _hop(source: dict[str, Any], relation: str, target: dict[str, Any]) -> dict[str, str]:
    return {"source": source["name"], "relation": relation, "target": target["name"]}


def shortest_path(store: Store, source_id: str, target_id: str, max_depth: int) -> list[dict[str, str]]:
    """Breadth-first search over edges in either direction. Returns [] when no path exists within max_depth."""
    nodes = {n["id"]: n for n in store.list("node")}
    adjacency: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for e in store.list("edge"):
        adjacency[e["src"]].append((e["dst"], e))
        adjacency[e["dst"]].append((e["src"], e))
    queue: deque[tuple[str, list[dict[str, str]]]] = deque([(source_id, [])])
    seen = {source_id}
    while queue:
        node_id, path = queue.popleft()
        if node_id == target_id and path:
            return path
        if len(path) >= max_depth:
            continue
        for nxt, edge in adjacency[node_id]:
            if nxt in seen:
                continue
            seen.add(nxt)
            queue.append((nxt, path + [_hop(nodes[node_id], edge["rel"], nodes[nxt])]))
    return []


def run_template(store: Store, template: str, entities: list[dict[str, Any]], max_depth: int = 3) -> list[list[dict[str, str]]]:
    """The fixed template library. Each template returns graph paths (lists of hops), possibly none."""
    nodes = {n["id"]: n for n in store.list("node")}
    edges = store.list("edge")
    compounds = [e for e in entities if e["kind"] == "compound"]
    targets = [e for e in entities if e["kind"] == "target"]

    if template == "targets_of":
        return [[_hop(nodes[e["src"]], "binds", nodes[e["dst"]])]
                for c in compounds for e in edges if e["rel"] == "binds" and e["src"] == c["id"]]
    if template == "pathways_of":
        return [[_hop(nodes[b["src"]], "binds", nodes[b["dst"]]), _hop(nodes[p["src"]], "part_of", nodes[p["dst"]])]
                for c in compounds for b in edges if b["rel"] == "binds" and b["src"] == c["id"]
                for p in edges if p["rel"] == "part_of" and p["src"] == b["dst"]]
    if template == "interactions_of":
        if len(compounds) >= 2:  # two named compounds: only the edge between them answers the question
            ids = {compounds[0]["id"], compounds[1]["id"]}
            found = [e for e in edges if e["rel"] == "interacts_with" and {e["src"], e["dst"]} == ids]
        else:                    # one compound: all of its interaction partners
            found = [e for c in compounds for e in edges
                     if e["rel"] == "interacts_with" and c["id"] in (e["src"], e["dst"])]
        return [[_hop(nodes[e["src"]], "interacts_with", nodes[e["dst"]])] for e in found]
    if template == "compounds_for_target":
        return [[_hop(nodes[e["src"]], "binds", nodes[e["dst"]])]
                for t in targets for e in edges if e["rel"] == "binds" and e["dst"] == t["id"]]
    if template == "connection" and len(entities) >= 2:
        path = shortest_path(store, entities[0]["id"], entities[1]["id"], max_depth)
        return [path] if path else []
    return []


def format_path(path: list[dict[str, str]]) -> str:
    return " ; ".join(f"{h['source']} -{h['relation']}-> {h['target']}" for h in path)


def search_passages(store: Store, question: str, entity_names: list[str], limit: int = 3) -> list[dict[str, Any]]:
    """Papers that share words with the question, with extra weight for named entities."""
    q_tokens = tokens(question)
    scored = []
    for paper in store.list("paper"):
        text_tokens = tokens(paper["text"] + " " + " ".join(paper.get("entities", [])))
        score = len(q_tokens & text_tokens) + 2 * sum(name.lower() in paper["text"].lower() for name in entity_names)
        if score:
            scored.append((score, paper))
    scored.sort(key=lambda s: (-s[0], s[1]["id"]))
    return [{"id": p["id"], "title": p["title"], "text": p["text"], "score": s} for s, p in scored[:limit]]


def log_query(store: Store, question: str, template: str | None, status: str, path_count: int, passage_count: int,
              trace: list[str]) -> dict[str, Any]:
    return store.put("query_log", {
        "question": mask(question)[:300], "template": template, "status": status,
        "path_count": path_count, "passage_count": passage_count, "trace": trace, "at": utcnow().isoformat(),
    })
