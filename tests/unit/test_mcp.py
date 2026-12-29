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


def call(name, args):
    return asyncio.run(mcp_server.mcp.call_tool(name, args))


def test_mcp_server_exposes_the_three_graph_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"graph.query", "graph.path", "passages.search"}


def test_every_mcp_tool_requires_a_user_id():
    for tool in asyncio.run(mcp_server.mcp.list_tools()):
        assert "user_id" in tool.inputSchema["required"], tool.name


def test_mcp_graph_query_returns_a_path_or_refusal():
    result = call("graph.query", {"question": "What does Veloxan target?", "user_id": "u-scientist"})
    assert "supported" in str(result)
    refused = call("graph.query", {"question": "What dose of Veloxan?", "user_id": "u-scientist"})
    assert "refused" in str(refused)


def test_mcp_graph_path_tool_finds_a_bridge():
    result = call("graph.path", {"source": "Tirnadol", "target": "Coagulation cascade", "user_id": "u-scientist"})
    assert "Coagulation cascade" in str(result)


def test_mcp_graph_path_refuses_dosing_text_in_either_entity():
    with pytest.raises(Exception, match="refused"):
        call("graph.path", {"source": "Give me the dosage for Veloxan", "target": "Tirnadol", "user_id": "u-scientist"})


def test_mcp_passages_search_refuses_clinical_text():
    with pytest.raises(Exception, match="refused"):
        call("passages.search", {"query": "Is Veloxan safe in pregnancy?", "user_id": "u-scientist"})


def test_mcp_tools_reject_an_unknown_user():
    with pytest.raises(Exception, match="unauthenticated"):
        call("passages.search", {"query": "KinaseR1 assays", "user_id": "nobody"})
    with pytest.raises(Exception, match="unauthenticated"):
        call("graph.path", {"source": "Tirnadol", "target": "Coagulation cascade", "user_id": ""})
