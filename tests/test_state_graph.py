# -*- coding: utf-8 -*-
"""Unit tests for state graph canonical tokens and diffing."""
from state_graph import StateGraph


def _graph():
    nodes = [
        {"id": 1, "class_name": "kitchen", "category": "Rooms", "states": []},
        {"id": 12, "class_name": "plate", "states": ["CLEAN"]},
    ]
    edges = [{"from_id": 12, "relation_type": "IN", "to_id": 1}]
    return StateGraph(nodes, edges)


def test_elements_token_formats():
    g = _graph()
    toks = g.elements()
    assert "node:12" in toks
    assert "node:12:class:plate" in toks
    assert "node:12:state:CLEAN" in toks
    assert "edge:12:IN:1" in toks


def test_diff_state_flip():
    g1 = _graph()
    nodes = [
        {"id": 1, "class_name": "kitchen", "category": "Rooms", "states": []},
        {"id": 12, "class_name": "plate", "states": ["DIRTY"]},
    ]
    g2 = StateGraph(nodes, [{"from_id": 12, "relation_type": "IN", "to_id": 1}])
    diff = g1.diff(g2)
    assert "node:12:state:CLEAN" in diff.removed
    assert "node:12:state:DIRTY" in diff.added
    assert not diff.is_empty()


def test_diff_edge_change():
    g1 = _graph()
    g2 = StateGraph(
        [n for n in g1.nodes.values()],
        [{"from_id": 36, "relation_type": "HOLDS_RH", "to_id": 12}],
    )
    diff = g1.diff(g2)
    assert "edge:12:IN:1" in diff.removed
    assert "edge:36:HOLDS_RH:12" in diff.added


def test_room_of_walks_in_chain():
    nodes = [
        {"id": 1, "class_name": "kitchen", "category": "Rooms", "states": []},
        {"id": 7, "class_name": "cabinet", "states": []},
        {"id": 12, "class_name": "plate", "states": []},
    ]
    edges = [
        {"from_id": 12, "relation_type": "IN", "to_id": 7},
        {"from_id": 7, "relation_type": "IN", "to_id": 1},
    ]
    g = StateGraph(nodes, edges)
    assert g.room_of(12) == 1


def test_ego_subgraph_includes_neighbors():
    g = _graph()
    sub = g.ego_subgraph("plate", radius=1)
    assert 12 in sub.nodes and 1 in sub.nodes
