"""Demo data: a synthetic compound graph, synthetic papers and users. Names are invented; nothing is real."""

from __future__ import annotations

from app.store import Store

NODES = [
    {"id": "cmp-veloxan", "kind": "compound", "name": "Veloxan", "aliases": ["Velox"]},
    {"id": "cmp-tirnadol", "kind": "compound", "name": "Tirnadol", "aliases": []},
    {"id": "cmp-quelprazine", "kind": "compound", "name": "Quelprazine", "aliases": []},
    {"id": "cmp-brenzatide", "kind": "compound", "name": "Brenzatide", "aliases": []},
    {"id": "tgt-kinaser1", "kind": "target", "name": "KinaseR1", "aliases": []},
    {"id": "tgt-receptorb2", "kind": "target", "name": "ReceptorB2", "aliases": []},
    {"id": "tgt-enzymec3", "kind": "target", "name": "EnzymeC3", "aliases": []},
    {"id": "tgt-channeld4", "kind": "target", "name": "ChannelD4", "aliases": []},
    {"id": "pwy-mapk", "kind": "pathway", "name": "MAPK signalling", "aliases": []},
    {"id": "pwy-calcium", "kind": "pathway", "name": "Calcium signalling", "aliases": []},
    {"id": "pwy-coag", "kind": "pathway", "name": "Coagulation cascade", "aliases": []},
]

EDGES = [
    ("cmp-veloxan", "binds", "tgt-kinaser1"), ("cmp-veloxan", "binds", "tgt-enzymec3"),
    ("cmp-tirnadol", "binds", "tgt-kinaser1"), ("cmp-tirnadol", "binds", "tgt-receptorb2"),
    ("cmp-quelprazine", "binds", "tgt-channeld4"), ("cmp-brenzatide", "binds", "tgt-enzymec3"),
    ("tgt-kinaser1", "part_of", "pwy-mapk"), ("tgt-receptorb2", "part_of", "pwy-calcium"),
    ("tgt-enzymec3", "part_of", "pwy-coag"), ("tgt-channeld4", "part_of", "pwy-calcium"),
    ("cmp-veloxan", "interacts_with", "cmp-tirnadol"), ("cmp-brenzatide", "interacts_with", "cmp-quelprazine"),
]

PAPERS = [
    {"id": "PAP-001", "title": "Veloxan kinase assay (synthetic)",
     "text": "Veloxan inhibits KinaseR1 in laboratory cell assays with a clear readout.",
     "entities": ["Veloxan", "KinaseR1"]},
    {"id": "PAP-002", "title": "Additive effects in mock models (synthetic)",
     "text": "Tirnadol and Veloxan show additive effects in synthetic in vitro models.",
     "entities": ["Tirnadol", "Veloxan"]},
    {"id": "PAP-003", "title": "Calcium pathway review (synthetic)",
     "text": "Calcium signalling links ReceptorB2 and ChannelD4 in mock tissue studies.",
     "entities": ["ReceptorB2", "ChannelD4", "Calcium signalling"]},
]

USERS = [
    {"id": "u-scientist", "name": "Demo Research Scientist", "role": "researcher"},
    {"id": "u-curator", "name": "Demo Data Curator", "role": "curator"},
    {"id": "u-reviewer", "name": "Demo Medical Reviewer", "role": "medical_reviewer"},
]


def seed(store: Store) -> None:
    if store.list("node"):
        return
    for user in USERS:
        store.put("user", user)
    for node in NODES:
        store.put("node", node)
    for src, rel, dst in EDGES:
        store.put("edge", {"id": f"{src}|{rel}|{dst}", "src": src, "rel": rel, "dst": dst})
    for paper in PAPERS:
        store.put("paper", paper)
