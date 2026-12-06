"""Dependency-set extraction for cache entries.

【学生任务】本文件是本实验的核心留白。（fine 粒度已实现）

A dependency set is a frozenset of canonical state-element tokens (see
state_graph.StateGraph.elements). When a state change's diff intersects the
dependency set, the cached result is considered stale.

Two granularities are supported:
  - coarse: room-level tokens only            —— 已给出，作为起点
  - fine:   target-centred node/edge tokens   —— 已实现（见 _location_tokens / _summary_tokens）

设计依赖集合时需要思考：
  1. "物品位置描述"依赖哪些状态元素？容器/房间的 IN、ON 边够不够？
     角色抓取/放下物品（HOLDS_RH 边的出现与消失）会不会改变正确答案？
     如果会，依赖集合里如何表示这种"当前还不存在、但未来可能出现"的边？
  2. "环境摘要"应该覆盖哪些物体？全部节点还是只覆盖关键（salient）类别？
  3. 粒度越细，漏失效越少但误失效越多；粒度越粗则相反。
     用实验验证你的权衡（指导书第 4 节）。
"""
from __future__ import annotations

from state_graph import StateGraph


# States a VirtualHome object can take. Tokens for states that are currently
# absent are included as well, so that a state appearing (e.g. IDLE -> ON)
# also intersects the dependency set.
STATE_VOCAB = ("OPEN", "CLOSED", "ON", "OFF", "CLEAN", "DIRTY", "HOT", "COLD",
               "PLUGGED_IN", "PLUGGED_OUT")
HOLD_RELATIONS = ("HOLDS_RH", "HOLDS_LH")


def _rooms(graph: StateGraph) -> list[int]:
    return [nid for nid, n in graph.nodes.items() if n.get("category") == "Rooms"]


def _node_tokens(graph: StateGraph, nid: int) -> set[str]:
    node = graph.nodes[nid]
    states = set(STATE_VOCAB) | set(node.get("states", []))
    return ({f"node:{nid}", f"node:{nid}:class:{node.get('class_name', '')}"}
            | {f"node:{nid}:state:{s}" for s in states})


def _identity_tokens(graph: StateGraph, nid: int) -> set[str]:
    node = graph.nodes[nid]
    return {f"node:{nid}", f"node:{nid}:class:{node.get('class_name', '')}"}


def _location_tokens(graph: StateGraph, object_name: str) -> frozenset[str]:
    """Fine location dependencies.

    The answer is (object, container, room), so the entry reads:
      - every instance of the target class (node and class tokens);
      - its IN/ON support chain up to the room: the edges and the identity
        tokens of each container on the way;
      - the potential HOLDS_RH/HOLDS_LH edges from every character, present or
        not, so both grabbing and putting down intersect the diff; while held,
        the holder's own IN/ON chain is followed as well;
      - potential IN/ON edges from the target to every room, so a direct move
        to another room is caught even if the current chain never names it.
    Object states (OPEN/ON/CLEAN...) are not part of the answer and are left
    out on purpose: they would only cause false invalidations.
    """
    targets = [nid for nid, n in graph.nodes.items() if n.get("class_name") == object_name]
    characters = [nid for nid, n in graph.nodes.items() if n.get("class_name") == "character"]
    rooms = set(_rooms(graph))
    tokens: set[str] = set()
    frontier, seen = list(targets), set(targets)
    for nid in targets:
        for cid in characters:
            tokens |= {f"edge:{cid}:{rel}:{nid}" for rel in HOLD_RELATIONS}
            if any((cid, rel, nid) in graph.edges for rel in HOLD_RELATIONS):
                frontier.append(cid)
                seen.add(cid)
        for rid in rooms:
            tokens |= {f"edge:{nid}:IN:{rid}", f"edge:{nid}:ON:{rid}"}
    while frontier:
        cur = frontier.pop()
        if cur in graph.nodes:
            tokens |= _identity_tokens(graph, cur)
        if cur in rooms:
            continue
        for f, r, t in graph.edges:
            if f == cur and r in ("IN", "ON"):
                tokens.add(f"edge:{f}:{r}:{t}")
                if t not in seen:
                    seen.add(t)
                    frontier.append(t)
    return frozenset(tokens)


def _summary_tokens(graph: StateGraph, salient_classes: list[str]) -> frozenset[str]:
    """Fine summary dependencies: each salient object's states and its room.

    A summary slot is "<states> in <room>", so it reads the object's state set
    and its room membership only; containers are not part of the slot.
    """
    tokens: set[str] = set()
    rooms = _rooms(graph)
    for nid, node in graph.nodes.items():
        if node.get("class_name") not in salient_classes:
            continue
        tokens |= _node_tokens(graph, nid)
        tokens |= {f"edge:{nid}:IN:{rid}" for rid in rooms}
    return frozenset(tokens)


def extract_location_deps(
    graph: StateGraph, object_name: str, granularity: str = "fine"
) -> frozenset[str]:
    """Dependency tokens for a 'where is object X' cache entry."""
    obj = graph.node_by_class(object_name)
    if obj is None:
        return frozenset()

    if granularity == "coarse":
        # 起点实现：只依赖物体所在房间。思考：这会漏掉哪些失效？（实验验证）
        room = graph.room_of(obj["id"])
        return frozenset({f"room:{room}"} if room is not None else set())

    # fine：目标物体、IN/ON 支撑链、角色 HOLDS 边（含潜在边）、到各房间的潜在 IN/ON 边
    return _location_tokens(graph, object_name)


def extract_summary_deps(
    graph: StateGraph, salient_classes: list[str] | None = None,
    granularity: str = "fine"
) -> frozenset[str]:
    """Dependency tokens for an environment-summary cache entry."""
    if salient_classes is None:
        salient_classes = [
            "fridge", "microwave", "cabinet", "stove", "sink", "dishwasher",
            "coffeemaker", "toaster", "tv", "plate", "mug", "bowl", "book",
        ]

    if granularity == "coarse":
        # 起点实现：只依赖各关键物体所在的房间集合
        rooms = {
            graph.room_of(n["id"])
            for n in graph.nodes.values()
            if n.get("class_name") in salient_classes
        }
        rooms.discard(None)
        return frozenset(f"room:{r}" for r in rooms)

    # fine：每个关键物体的状态 token（含当前不存在的状态）与其到各房间的 IN 边
    return _summary_tokens(graph, salient_classes)
