from app import tools


def test_find_entities_returns_nodes_in_question_order(store):
    names = [n["name"] for n in tools.find_entities(store, "Does Tirnadol interact with Veloxan?")]
    assert names == ["Tirnadol", "Veloxan"]


def test_alias_matches_the_same_node(store):
    assert tools.find_entities(store, "What does Velox target?")[0]["id"] == "cmp-veloxan"


def test_targets_of_returns_one_path_per_binding(store):
    paths = tools.run_template(store, "targets_of", tools.find_entities(store, "Veloxan"))
    assert sorted(p[0]["target"] for p in paths) == ["EnzymeC3", "KinaseR1"]


def test_pathways_of_returns_two_hop_paths(store):
    paths = tools.run_template(store, "pathways_of", tools.find_entities(store, "Veloxan"))
    assert {p[1]["target"] for p in paths} == {"Coagulation cascade", "MAPK signalling"}
    assert all(len(p) == 2 for p in paths)


def test_compounds_for_target_uses_binding_direction(store):
    paths = tools.run_template(store, "compounds_for_target", tools.find_entities(store, "KinaseR1"))
    assert {p[0]["source"] for p in paths} == {"Veloxan", "Tirnadol"}


def test_interactions_return_the_stored_partner(store):
    paths = tools.run_template(store, "interactions_of", tools.find_entities(store, "Tirnadol"))
    assert paths and paths[0][0]["relation"] == "interacts_with"


def test_shortest_path_finds_a_bridge_within_depth(store):
    path = tools.shortest_path(store, "cmp-tirnadol", "pwy-coag", max_depth=3)
    assert path and path[-1]["target"] == "Coagulation cascade"


def test_shortest_path_respects_depth_limit(store):
    assert tools.shortest_path(store, "cmp-quelprazine", "pwy-mapk", max_depth=2) == []


def test_unknown_template_returns_no_paths(store):
    assert tools.run_template(store, "free_text_cypher", tools.find_entities(store, "Veloxan")) == []


def test_passages_rank_by_shared_words_and_entities(store):
    hits = tools.search_passages(store, "Veloxan KinaseR1 assays", ["Veloxan", "KinaseR1"])
    assert hits[0]["id"] == "PAP-001"


def test_log_masks_email_addresses(store):
    rec = tools.log_query(store, "mail reviewer@example.invalid about Veloxan", "targets_of", "supported", 1, 0, [])
    assert "reviewer@example.invalid" not in str(rec) and rec["status"] == "supported"
