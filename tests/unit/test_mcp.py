import asyncio

import pytest

from app import mcp_server
from app.llm import OfflineModel
from app.seed import seed
from app.store import MemoryStore


@pytest.fixture(autouse=True)
def bound():
    store = MemoryStore()
    seed(store)
    mcp_server.bind(store, OfflineModel())


def test_mcp_server_exposes_the_three_graph_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"graph.query", "graph.path", "passages.search"}


def test_mcp_graph_query_returns_a_path_or_refusal():
    result = asyncio.run(mcp_server.mcp.call_tool("graph.query", {"question": "What does Veloxan target?"}))
    assert "supported" in str(result)
    refused = asyncio.run(mcp_server.mcp.call_tool("graph.query", {"question": "What dose of Veloxan?"}))
    assert "refused" in str(refused)


def test_mcp_graph_path_tool_finds_a_bridge():
    result = asyncio.run(mcp_server.mcp.call_tool("graph.path", {"source": "Tirnadol", "target": "Coagulation cascade"}))
    assert "Coagulation cascade" in str(result)
