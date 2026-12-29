"""MCP server exposing the graph assistant tools (Model Context Protocol, official Python SDK / FastMCP).

Run over stdio for an MCP client:  python -m app.mcp_server
Tools share the same functions and rules as the REST API: every tool takes a user_id that must name a
known user, and every tool that takes text refuses dosing or clinical requests before it runs.
Graph queries run only through the fixed template library.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from app import tools as graph_tools
from app.agent import REFUSAL_TEXT, GraphAgent
from app.config import get_settings
from app.llm import RouterModel, build_model
from app.store import Store, build_store

mcp = FastMCP("drug-interaction-graph")
_ctx: dict[str, Any] = {}


def bind(store: Store, model: RouterModel) -> None:
    _ctx["store"] = store
    _ctx["agent"] = GraphAgent(store, model, get_settings())


def _bind_default() -> None:
    if "store" not in _ctx:
        settings = get_settings()
        store = build_store(settings.database_url)
        bind(store, build_model(settings))


def _identify(user_id: str) -> None:
    """Same check as the REST X-User-Id header: the user must exist."""
    _bind_default()
    if not user_id or _ctx["store"].get("user", user_id) is None:
        raise ValueError("unauthenticated: user_id must name a known user")


def _refuse_clinical(*texts: str) -> None:
    """Same refusal as the REST API and the agent: dosing or clinical text stops the call."""
    if any(graph_tools.is_clinical(text) for text in texts):
        raise ValueError(f"refused: {REFUSAL_TEXT}")


@mcp.tool(name="graph.query")
def graph_query(question: str, user_id: str) -> dict[str, Any]:
    """Answer a research question with graph paths and passages, or mark it unsupported. Dosing questions are refused."""
    _identify(user_id)
    result = _ctx["agent"].ask(question)
    return {"status": result.status, "answer": result.answer, "template": result.template,
            "paths": result.paths, "passages": result.passages}


@mcp.tool(name="graph.path")
def graph_path(source: str, target: str, user_id: str) -> list[dict[str, str]]:
    """Shortest graph path (up to 3 hops) between two named entities. Empty when none exists."""
    _identify(user_id)
    _refuse_clinical(source, target)
    store = _ctx["store"]
    entities = graph_tools.find_entities(store, source) + graph_tools.find_entities(store, target)
    if len(entities) < 2:
        return []
    return graph_tools.shortest_path(store, entities[0]["id"], entities[1]["id"], get_settings().max_depth)


@mcp.tool(name="passages.search")
def passages_search(query: str, user_id: str) -> list[dict[str, Any]]:
    """Supporting papers that match the query words."""
    _identify(user_id)
    _refuse_clinical(query)
    return graph_tools.search_passages(_ctx["store"], query, [])


if __name__ == "__main__":
    mcp.run()
