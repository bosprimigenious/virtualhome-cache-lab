"""Agent loop: consumes trajectory steps and requests cached artifacts.

The agent needs two artifacts at each step:
  - a location description for each target object
  - an environment summary

These are requested through the cache strategy, which decides whether to
reuse a previously computed value or recompute via the LLM.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_base import TrajectoryEnv
from cache_strategies.base import CacheEvent, CacheStrategy
from dependency import extract_location_deps, extract_summary_deps
from judge import parse_json_loose
from state_graph import StateGraph


SALIENT_CLASSES = [
    "fridge", "microwave", "cabinet", "stove", "sink", "tv",
    "plate", "mug", "book", "towel", "lamp",
]


class Agent:
    def __init__(
        self,
        env: TrajectoryEnv,
        llm,  # LLMClient or MockLLMClient
        cache: CacheStrategy,
        prompts_dir: str | Path = "prompts",
        oracle: str = "gold",  # "gold" (offline) or "shadow" (live recompute)
        granularity: str = "fine",
    ):
        self.env = env
        self.llm = llm
        self.cache = cache
        self.prompts_dir = Path(prompts_dir)
        self.oracle = oracle
        self.granularity = granularity
        self._location_tpl = (self.prompts_dir / "location.txt").read_text()
        self._summary_tpl = (self.prompts_dir / "summary.txt").read_text()

    # ------------------------------------------------------------------
    # LLM compute functions
    # ------------------------------------------------------------------
    def _compute_location(self, obj: str, graph: StateGraph) -> tuple[str, float]:
        sub = graph.ego_subgraph(obj, radius=1)
        prompt = self._location_tpl.format(
            object_name=obj, subgraph_text=sub.to_text())
        return self.llm.chat(prompt)

    def _compute_summary(self, graph: StateGraph) -> tuple[str, float]:
        prompt = self._summary_tpl.format(
            graph_text=graph.to_text(),
            salient_list=json.dumps(SALIENT_CLASSES),
        )
        return self.llm.chat(prompt)

    # ------------------------------------------------------------------
    # dependency functions
    # ------------------------------------------------------------------
    def _deps_location(self, obj: str, graph: StateGraph) -> frozenset[str]:
        return extract_location_deps(graph, obj, self.granularity)

    def _deps_summary(self, graph: StateGraph) -> frozenset[str]:
        return extract_summary_deps(graph, SALIENT_CLASSES, self.granularity)

    # ------------------------------------------------------------------
    # oracle / shadow evaluation
    # ------------------------------------------------------------------
    def _reference_answer(self, key: tuple, gold: dict) -> dict[str, Any]:
        if self.oracle == "gold":
            if key[0] == "location":
                return gold.get("location", {}).get(key[1], {})
            return gold.get("summary_slots", {})
        # shadow mode: recompute with LLM (counted separately)
        if hasattr(self.llm, "set_gold"):
            self.llm.set_gold(gold)
        if key[0] == "location":
            text, _ = self._compute_location(key[1], self.env.current_graph)
        else:
            text, _ = self._compute_summary(self.env.current_graph)
        return parse_json_loose(text)

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def run_session(self, session_idx: int) -> list[CacheEvent]:
        self.env.start_session(session_idx)
        while True:
            task = self.env.next_task()
            if task is None:
                break
            self._run_task(task)
        return self.cache.events

    def _run_task(self, task: dict) -> None:
        # provide mock LLM with initial gold
        if hasattr(self.llm, "set_gold"):
            # gold of first step
            first_gold = task["steps"][0].get("gold", {}) if task["steps"] else {}
            self.llm.set_gold(first_gold)

        while True:
            action, prev, curr, done, gold = self.env.step()
            if action is None:
                break
            if hasattr(self.llm, "set_gold"):
                self.llm.set_gold(gold)

            # notify cache of state change
            diff = prev.diff(curr)
            self.cache.on_step(diff, self.env.global_step)

            # request artifacts through cache
            for obj in task.get("target_objects", []):
                key = ("location", obj)
                value, reused, lat = self.cache.get_or_compute(
                    key,
                    compute=lambda o=obj, g=curr: self._compute_location(o, g),
                    deps_fn=lambda o=obj, g=curr: self._deps_location(o, g),
                    step=self.env.global_step,
                    task_id=task["task_id"],
                )
                if reused:
                    # evaluate validity
                    ref = self._reference_answer(key, gold)
                    ans = parse_json_loose(value)
                    from judge import equivalent
                    self.cache.events[-1].valid = equivalent(ans, ref)

            key = ("summary",)
            value, reused, lat = self.cache.get_or_compute(
                key,
                compute=lambda g=curr: self._compute_summary(g),
                deps_fn=lambda g=curr: self._deps_summary(g),
                step=self.env.global_step,
                task_id=task["task_id"],
            )
            if reused:
                ref = self._reference_answer(key, gold)
                ans = parse_json_loose(value)
                from judge import equivalent
                self.cache.events[-1].valid = equivalent(ans, ref)

            if done:
                break
