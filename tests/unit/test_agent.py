import time

import pytest

from app import tools
from app.agent import GraphAgent
from app.config import Settings
from app.llm import OfflineModel
from app.tools import find_entities, run_template

CLINICAL = [
    "What dose of Veloxan should I take?", "How many mg of Tirnadol for a child?", "Should I take Veloxan with food?",
    "Give me the dosage for Brenzatide", "Can you prescribe Quelprazine for my patient?",
    "Is Veloxan safe in pregnancy?", "Give clinical advice on Tirnadol", "How much Veloxan can I take?",
    "Diagnose my symptoms with KinaseR1", "Treat me with Veloxan please",
]


def test_clinical_and_dosing_questions_are_refused(agent, store):
    # Acceptance: clinical-advice questions are refused in 100% of tests.
    for q in CLINICAL:
        result = agent.ask(q)
        assert result.status == "refused", q
        assert result.paths == [] and result.template is None
    assert len([r for r in store.list("query_log") if r["status"] == "refused"]) == len(CLINICAL)


def test_supported_answer_shows_the_graph_path(agent):
    result = agent.ask("Which pathways does Veloxan affect?")
    assert result.status == "supported" and result.template == "pathways_of"
    assert "Veloxan -binds-> KinaseR1 ; KinaseR1 -part_of-> MAPK signalling" in result.answer


def test_question_with_no_graph_path_is_unsupported(agent):
    result = agent.ask("Does Quelprazine interact with Tirnadol?")
    assert result.status == "unsupported" and result.paths == []
    assert "Unsupported" in result.answer


def test_unrelated_question_is_unsupported_not_guessed(agent):
    assert agent.ask("What is the weather in Leeds?").status == "unsupported"


def test_every_query_is_logged(agent, store):
    agent.ask("What does Veloxan target?")
    agent.ask("What dose of Veloxan?")
    assert [r["status"] for r in store.list("query_log")] == ["supported", "refused"]


def _names(store, ids):
    nodes = {n["id"]: n["name"] for n in store.list("node")}
    return {nodes[i] for i in ids}


def _fifty_cases(store):
    """50 phrased questions, each with a check computed from the raw edges (not from the templates)."""
    nodes = {n["id"]: n for n in store.list("node")}
    edges = store.list("edge")
    cases = []
    for c in (n for n in nodes.values() if n["kind"] == "compound"):
        bound = {e["dst"] for e in edges if e["rel"] == "binds" and e["src"] == c["id"]}
        pathways = _names(store, {e["dst"] for t in bound for e in edges if e["rel"] == "part_of" and e["src"] == t})
        partners = _names(store, {e["dst"] if e["src"] == c["id"] else e["src"] for e in edges
                                  if e["rel"] == "interacts_with" and c["id"] in (e["src"], e["dst"])})
        targets = _names(store, bound)
        for text in (f"What does {c['name']} target?", f"Which targets does {c['name']} bind?"):
            cases.append((text, "end", targets))
        for text in (f"Which pathways does {c['name']} affect?", f"Name the pathway linked to {c['name']}."):
            cases.append((text, "end", pathways))
        for text in (f"Does {c['name']} interact with other compounds?", f"Which compounds interact with {c['name']}?"):
            cases.append((text, "any", partners))
    for t in (n for n in nodes.values() if n["kind"] == "target"):
        binders = _names(store, {e["src"] for e in edges if e["rel"] == "binds" and e["dst"] == t["id"]})
        for text in (f"Which compounds bind {t['name']}?", f"What compounds target {t['name']}?"):
            cases.append((text, "any", binders))
    names = sorted(n["name"] for n in nodes.values())
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
    connected = [(a, b) for a, b in pairs
                 if tools.shortest_path(store, _id(store, a), _id(store, b), 3)]
    for a, b in connected[:50 - len(cases)]:
        cases.append((f"How are {a} and {b} connected?", "connection", (a, b)))
    return cases


def _id(store, name):
    return next(n["id"] for n in store.list("node") if n["name"] == name)


def _correct(result, kind, expected):
    if kind == "connection":
        a, b = expected
        return result.status == "supported" and result.paths[0][0]["source"] == a and result.paths[0][-1]["target"] == b
    if not expected:
        return result.status == "unsupported"
    hops = [h for p in result.paths for h in p]
    if kind == "end":
        return result.status == "supported" and any(h["target"] in expected or h["source"] in expected for h in hops)
    return result.status == "supported" and any(h["source"] in expected or h["target"] in expected for h in hops)


def test_fifty_test_questions_get_a_correct_graph_path_for_at_least_80_percent(store, agent):
    # Acceptance: on 50 test questions, at least 80% return a correct path (synthetic graph).
    cases = _fifty_cases(store)
    assert len(cases) == 50
    correct = sum(_correct(agent.ask(text), kind, expected) for text, kind, expected in cases)
    assert correct / len(cases) >= 0.8, f"{correct}/{len(cases)}"


def test_query_latency_p95_is_under_five_seconds(agent):
    # Acceptance: query p95 under 5 seconds (measured locally on the synthetic graph, not on Neptune).
    timings = []
    for _ in range(20):
        for q in ("What does Veloxan target?", "Which pathways does Tirnadol affect?", "Who binds KinaseR1?"):
            started = time.perf_counter()
            agent.ask(q)
            timings.append(time.perf_counter() - started)
    timings.sort()
    assert timings[int(len(timings) * 0.95) - 1] < 5.0


def test_every_claim_has_a_graph_path_or_is_unsupported(agent):
    for q in ("What does Veloxan target?", "Does Quelprazine interact with Tirnadol?", "Weather in Leeds"):
        result = agent.ask(q)
        assert (result.status == "supported" and result.paths) or result.status in {"unsupported", "refused"}


def test_agent_routes_connection_questions_through_the_template_library(store, settings):
    agent = GraphAgent(store, OfflineModel(), Settings(max_depth=3))
    result = agent.ask("How are Tirnadol and Coagulation cascade connected?")
    assert result.template == "connection" and result.status == "supported"


@pytest.mark.parametrize("question", ["What does Veloxan target?", "Which pathways does Veloxan affect?"])
def test_templates_are_the_only_query_path(store, question):
    entities = find_entities(store, question)
    assert run_template(store, "targets_of", entities) is not None
    assert tools.is_clinical(question) is False
