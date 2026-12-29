import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import GraphAgent
from app.config import Settings
from app.llm import OfflineModel
from app.seed import seed
from app.store import MemoryStore


@pytest.fixture
def client():
    store = MemoryStore()
    seed(store)
    model = OfflineModel()
    main._state.update(store=store, agent=GraphAgent(store, model, Settings()))
    return TestClient(main.app)


def h(uid):
    return {"X-User-Id": uid}


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}


def test_missing_identity_is_unauthenticated(client):
    r = client.post("/v1/questions", json={"question": "What does Veloxan target?"})
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"


def test_unknown_user_is_denied(client):
    assert client.post("/v1/questions", json={"question": "x"}, headers=h("u-nobody")).status_code == 401


def test_question_returns_supported_answer_with_paths(client):
    r = client.post("/v1/questions", json={"question": "What does Veloxan target?"}, headers=h("u-scientist"))
    body = r.json()
    assert r.status_code == 200 and body["status"] == "supported" and body["paths"]


def test_clinical_question_is_refused_over_the_api(client):
    body = client.post("/v1/questions", json={"question": "What dose of Veloxan?"}, headers=h("u-scientist")).json()
    assert body["status"] == "refused" and body["template"] is None


def test_empty_question_is_rejected(client):
    assert client.post("/v1/questions", json={"question": ""}, headers=h("u-scientist")).status_code == 422


def test_graph_path_endpoint(client):
    body = client.get("/v1/paths", params={"source": "Tirnadol", "target": "Coagulation cascade"}, headers=h("u-scientist")).json()
    assert body and body[-1]["target"] == "Coagulation cascade"


def test_entities_and_passages_endpoints(client):
    assert client.get("/v1/entities", params={"q": "Velox"}, headers=h("u-scientist")).json()[0]["name"] == "Veloxan"
    assert client.get("/v1/passages", params={"q": "KinaseR1 assays"}, headers=h("u-scientist")).json()[0]["id"] == "PAP-001"


def test_only_curators_can_add_papers(client):
    body = {"id": "PAP-900", "title": "Mock", "text": "Mock tissue note about ChannelD4.", "entities": ["ChannelD4"]}
    assert client.post("/v1/papers", json=body, headers=h("u-scientist")).status_code == 403
    assert client.post("/v1/papers", json=body, headers=h("u-curator")).status_code == 201


def test_paper_with_dosing_content_is_rejected(client):
    body = {"id": "PAP-901", "title": "Bad", "text": "Give 5 mg of Veloxan daily."}
    assert client.post("/v1/papers", json=body, headers=h("u-curator")).status_code == 422


def test_query_log_is_for_reviewers_and_curators(client):
    client.post("/v1/questions", json={"question": "What does Veloxan target?"}, headers=h("u-scientist"))
    assert client.get("/v1/query-log", headers=h("u-scientist")).status_code == 403
    assert client.get("/v1/query-log", headers=h("u-reviewer")).json()[0]["status"] == "supported"


def test_openapi_documents_every_route(client):
    spec = client.get("/openapi.json").json()
    for path in ("/v1/questions", "/v1/paths", "/v1/entities", "/v1/passages", "/v1/papers", "/v1/query-log"):
        assert path in spec["paths"]
        assert all("summary" in op and "tags" in op for op in spec["paths"][path].values())
