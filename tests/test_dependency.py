# -*- coding: utf-8 -*-
"""Unit tests for dependency-set extraction.

这些测试是【验收标准】：你实现的 dependency.py 需要通过全部测试。
测试同时也告诉你依赖集合应该长什么样 —— 先读测试再动手。
"""
from dependency import extract_location_deps, extract_summary_deps
from state_graph import StateGraph


def _world():
    nodes = [
        {"id": 1, "class_name": "kitchen", "category": "Rooms", "states": []},
        {"id": 2, "class_name": "livingroom", "category": "Rooms", "states": []},
        {"id": 7, "class_name": "cabinet", "states": ["CLOSED"]},
        {"id": 11, "class_name": "countertop", "states": []},
        {"id": 12, "class_name": "plate", "states": ["CLEAN"]},
        {"id": 14, "class_name": "mug", "states": ["CLEAN"]},
        {"id": 36, "class_name": "character", "states": []},
    ]
    edges = [
        {"from_id": 7, "relation_type": "IN", "to_id": 1},
        {"from_id": 11, "relation_type": "IN", "to_id": 1},
        {"from_id": 12, "relation_type": "ON", "to_id": 11},
        {"from_id": 12, "relation_type": "IN", "to_id": 1},
        {"from_id": 14, "relation_type": "IN", "to_id": 2},
        {"from_id": 36, "relation_type": "IN", "to_id": 1},
    ]
    return StateGraph(nodes, edges)


def test_location_deps_include_hold_token():
    """The character's HOLDS_RH edge on the target must always be watched,
    even when the object is not currently held."""
    g = _world()
    deps = extract_location_deps(g, "plate", "fine")
    assert "edge:36:HOLDS_RH:12" in deps
    assert "edge:12:ON:11" in deps
    assert "edge:12:IN:1" in deps
    # other objects' location edges excluded
    assert "edge:14:IN:2" not in deps


def test_location_deps_grab_invalidates():
    """Grabbing the plate must intersect the cached dependency set."""
    g = _world()
    deps = extract_location_deps(g, "plate", "fine")
    nodes = list(g.nodes.values())
    edges = [e for e in g.edges if not (e[0] == 12 and e[1] == "ON")]
    edges.append((36, "HOLDS_RH", 12))
    g2 = StateGraph(nodes, [
        {"from_id": f, "relation_type": r, "to_id": t} for f, r, t in edges])
    diff = g.diff(g2)
    assert deps & diff.changed


def test_location_deps_unrelated_change_safe():
    """Moving the mug must NOT invalidate the plate entry."""
    g = _world()
    deps = extract_location_deps(g, "plate", "fine")
    edges = [e for e in g.edges if not (e[0] == 14 and e[1] == "IN")]
    edges.append((14, "IN", 1))
    g2 = StateGraph(list(g.nodes.values()), [
        {"from_id": f, "relation_type": r, "to_id": t} for f, r, t in edges])
    diff = g.diff(g2)
    assert not (deps & diff.changed)


def test_coarse_location_deps_room_only():
    g = _world()
    deps = extract_location_deps(g, "mug", "coarse")
    assert deps == frozenset({"room:2"})


def test_summary_deps_cover_salient_objects():
    g = _world()
    deps = extract_summary_deps(g, ["plate", "cabinet"], "fine")
    assert any(t.startswith("node:12") for t in deps)
    assert any(t.startswith("node:7") for t in deps)
