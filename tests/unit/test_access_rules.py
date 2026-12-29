"""Access and refusal rules must hold on every route and tool that takes text, not only the question endpoint."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.llm import OfflineModel
from app.seed import seed
from app.store import MemoryStore


@pytest.fixture
def client():
    store = MemoryStore()
    seed(store)
    main._state.update({"store": store, "agent": main.GraphAgent(store, OfflineModel(), main.get_settings())})
    return TestClient(main.app)


def h(user_id):
    return {"X-User-Id": user_id}


@pytest.mark.parametrize("route, params", [
    ("/v1/paths", {"source": "Give 5 mg of Veloxan", "target": "Tirnadol"}),
    ("/v1/entities", {"q": "What dose of Veloxan"}),
    ("/v1/passages", {"q": "Is Veloxan safe in pregnancy"}),
])
def test_clinical_text_is_refused_on_every_text_route(client, route, params):
    r = client.get(route, params=params, headers=h("u-scientist"))
    assert r.status_code == 422 and r.json()["code"] == "refused"


def test_text_routes_still_work_for_research_questions(client):
    assert client.get("/v1/entities", params={"q": "Velox"}, headers=h("u-scientist")).status_code == 200
    assert client.get("/v1/passages", params={"q": "KinaseR1 assays"}, headers=h("u-scientist")).status_code == 200


def test_text_routes_still_require_a_known_user(client):
    assert client.get("/v1/passages", params={"q": "KinaseR1 assays"}).status_code == 401
    assert client.get("/v1/entities", params={"q": "Velox"}, headers=h("nobody")).status_code == 401
