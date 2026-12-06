"""Dependency-set extraction for cache entries.

【学生任务】本文件是本实验的核心留白。

A dependency set is a frozenset of canonical state-element tokens (see
state_graph.StateGraph.elements). When a state change's diff intersects the
dependency set, the cached result is considered stale.

Two granularities are supported:
  - coarse: room-level tokens only            —— 已给出，作为起点
  - fine:   ego-subgraph around the target    —— TODO: 由你设计实现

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

    # ------------------------------------------------------------------
    # TODO（学生实现）：fine 粒度的位置依赖集合
    #
    # 提示：
    #   - graph.ego_subgraph(object_name, radius=1) 可拿到目标物体的邻域子图，
    #     sub.elements() 给出该子图的全部规范化 token（见 state_graph.py）
    #   - 至少应包含：目标物体自身的节点 token、它与其他物体的 IN/ON 边
    #   - 思考：其他无关物体的边应不应该包含？角色（character）的抓取关系呢？
    #   - 你的实现将通过 tests/test_dependency.py 中的验收测试
    # ------------------------------------------------------------------
    raise NotImplementedError(
        "TODO: 实现 fine 粒度的位置依赖集合提取（见本文件的 docstring）")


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

    # ------------------------------------------------------------------
    # TODO（学生实现）：fine 粒度的摘要依赖集合
    #
    # 提示：对每个 salient 类别的物体，它的哪些 token 与"环境摘要"的正确性
    # 相关？物体的状态（OPEN/CLOSED、ON/OFF、CLEAN/DIRTY）要考虑吗？
    # ------------------------------------------------------------------
    raise NotImplementedError(
        "TODO: 实现 fine 粒度的摘要依赖集合提取（见本文件的 docstring）")
