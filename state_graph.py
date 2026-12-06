"""VirtualHome state graph representation and diffing utilities.

VirtualHome represents the environment as a graph:
  - nodes: objects with id, class_name, states (e.g. OPEN, CLOSED), properties
  - edges: (from_id, relation_type, to_id) with relations like ON, IN, CLOSE_TO, HOLDS_RH

This module provides canonical serialization and set-based diffing so that
cache dependency sets can be compared against state changes exactly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class Diff:
    """Result of diffing two graphs: sets of added/removed canonical tokens."""
    added: frozenset[str]
    removed: frozenset[str]

    @property
    def changed(self) -> frozenset[str]:
        return self.added | self.removed

    def is_empty(self) -> bool:
        return not self.added and not self.removed


class StateGraph:
    """A VirtualHome environment graph with canonical token support."""

    def __init__(self, nodes: list[dict], edges: list[dict]):
        self.nodes = {n["id"]: n for n in nodes}
        self.edges = {(e["from_id"], e["relation_type"], e["to_id"]) for e in edges}

    # ------------------------------------------------------------------
    # constructors
    # ------------------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict) -> "StateGraph":
        return cls(data.get("nodes", []), data.get("edges", []))

    def to_dict(self) -> dict:
        return {
            "nodes": list(self.nodes.values()),
            "edges": [
                {"from_id": f, "relation_type": r, "to_id": t}
                for f, r, t in sorted(self.edges)
            ],
        }

    # ------------------------------------------------------------------
    # canonical tokens
    # ------------------------------------------------------------------
    def elements(self) -> frozenset[str]:
        """Return all canonical state-element tokens for this graph.

        Token formats:
          node:{id}                       -> node exists
          node:{id}:state:{STATE}         -> node has a state
          node:{id}:class:{class_name}    -> node class (stable identity)
          edge:{from}:{rel}:{to}          -> relation between two nodes
        """
        tokens: set[str] = set()
        for nid, node in self.nodes.items():
            tokens.add(f"node:{nid}")
            tokens.add(f"node:{nid}:class:{node.get('class_name', '')}")
            for st in node.get("states", []):
                tokens.add(f"node:{nid}:state:{st}")
        for f, r, t in self.edges:
            tokens.add(f"edge:{f}:{r}:{t}")
        return frozenset(tokens)

    def diff(self, other: "StateGraph") -> Diff:
        """Return the set difference from self -> other.

        A state flip like CLOSED -> OPEN appears as:
          removed: node:12:state:CLOSED
          added:   node:12:state:OPEN
        which naturally intersects dependency token sets.
        """
        mine = self.elements()
        theirs = other.elements()
        return Diff(added=theirs - mine, removed=mine - theirs)

    # ------------------------------------------------------------------
    # graph queries
    # ------------------------------------------------------------------
    def node_by_class(self, class_name: str) -> dict | None:
        for n in self.nodes.values():
            if n.get("class_name") == class_name:
                return n
        return None

    def neighbors(self, node_id: int) -> set[int]:
        out = set()
        for f, _, t in self.edges:
            if f == node_id:
                out.add(t)
            if t == node_id:
                out.add(f)
        return out

    def relations_of(self, node_id: int) -> list[tuple[int, str, int]]:
        return [e for e in self.edges if e[0] == node_id or e[2] == node_id]

    def room_of(self, node_id: int) -> int | None:
        """Walk up IN edges (outgoing from object) until reaching a room node."""
        visited = set()
        stack = [node_id]
        rooms = {
            n["id"]
            for n in self.nodes.values()
            if n.get("category") == "Rooms" or n.get("class_name", "").endswith("room")
            or n.get("class_name") in ("kitchen", "bedroom", "bathroom", "livingroom", "living_room")
        }
        while stack:
            cur = stack.pop()
            if cur in rooms:
                return cur
            if cur in visited:
                continue
            visited.add(cur)
            for f, r, t in self.edges:
                if r == "IN" and f == cur and t not in visited:
                    stack.append(t)
        return None

    def ego_subgraph(self, object_name: str, radius: int = 1) -> "StateGraph":
        """Return the subgraph containing the named object and nearby context.

        Includes: the object node, all edges touching it, its container/support
        chain, and the room it is in.
        """
        obj = self.node_by_class(object_name)
        if obj is None:
            return StateGraph([], [])
        keep_nodes = {obj["id"]}
        keep_edges: set[tuple[int, str, int]] = set()

        # BFS up to radius
        frontier = {obj["id"]}
        for _ in range(radius):
            nxt = set()
            for nid in frontier:
                for e in self.relations_of(nid):
                    keep_edges.add(e)
                    keep_nodes.add(e[0])
                    keep_nodes.add(e[2])
                    nxt.add(e[0])
                    nxt.add(e[2])
            frontier = nxt

        # add room and container chain
        room = self.room_of(obj["id"])
        if room is not None:
            keep_nodes.add(room)
        for nid in list(keep_nodes):
            for e in self.relations_of(nid):
                if e[1] in ("IN", "ON"):
                    keep_edges.add(e)
                    keep_nodes.add(e[0])
                    keep_nodes.add(e[2])

        nodes = [self.nodes[nid] for nid in keep_nodes if nid in self.nodes]
        edges = [{"from_id": f, "relation_type": r, "to_id": t}
                 for f, r, t in keep_edges]
        return StateGraph(nodes, edges)

    # ------------------------------------------------------------------
    # helpers for rendering prompts
    # ------------------------------------------------------------------
    def describe_node(self, node_id: int) -> str:
        n = self.nodes[node_id]
        states = f"[{', '.join(n.get('states', []))}]" if n.get("states") else ""
        return f"{n.get('class_name')}({node_id}){states}"

    def to_text(self, node_ids: Iterable[int] | None = None) -> str:
        """Render a compact text description for prompt serialization."""
        if node_ids is None:
            node_ids = sorted(self.nodes.keys())
        lines = []
        id_set = set(node_ids)
        for nid in sorted(id_set):
            if nid not in self.nodes:
                continue
            lines.append(self.describe_node(nid))
        for f, r, t in sorted(self.edges):
            if f in id_set and t in id_set:
                lines.append(f"{r}({self.nodes[f].get('class_name')}({f}), "
                             f"{self.nodes[t].get('class_name')}({t}))")
        return "\n".join(lines)
