"""Trajectory replay environment for VirtualHome cache-reuse experiments."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from state_graph import StateGraph


class TrajectoryEnv:
    """Replays a sequence of tasks with persistent state across a session.

    Within a session, the environment state (graph) persists across tasks.
    Each task provides a script of actions; the env replays one action per
    call to step() and returns the new graph.
    """

    def __init__(self, data_dir: str | Path = "data"):
        self.data_dir = Path(data_dir)
        self.sessions = json.loads((self.data_dir / "sessions.json").read_text())
        self._task_cache: dict[str, dict] = {}

        self.session_idx = -1
        self.task_idx = -1
        self.step_idx = -1
        self.global_step = 0

        self.current_session: dict | None = None
        self.current_task: dict | None = None
        self.current_graph: StateGraph | None = None
        self.prev_graph: StateGraph | None = None

    # ------------------------------------------------------------------
    # data loading
    # ------------------------------------------------------------------
    def load_task(self, task_id: str) -> dict:
        if task_id not in self._task_cache:
            path = self.data_dir / "tasks" / f"{task_id}.json"
            self._task_cache[task_id] = json.loads(path.read_text())
        return self._task_cache[task_id]

    # ------------------------------------------------------------------
    # session / task control
    # ------------------------------------------------------------------
    def start_session(self, session_idx: int) -> None:
        self.session_idx = session_idx
        self.task_idx = -1
        self.step_idx = -1
        self.current_session = self.sessions[session_idx]
        self.current_task = None
        self.current_graph = None
        self.prev_graph = None

    def next_task(self) -> dict | None:
        """Advance to the next task in the session. Returns task or None."""
        if self.current_session is None:
            raise RuntimeError("Call start_session first")
        self.task_idx += 1
        if self.task_idx >= len(self.current_session["task_ids"]):
            return None
        task_id = self.current_session["task_ids"][self.task_idx]
        self.current_task = self.load_task(task_id)
        self.step_idx = -1

        # initialize graph: first task uses initial_graph; later tasks
        # continue from previous task's final graph to model persistence
        if self.current_graph is None:
            self.current_graph = StateGraph.from_dict(
                self.current_task["initial_graph"])
        self.prev_graph = self.current_graph
        return self.current_task

    # ------------------------------------------------------------------
    # stepping
    # ------------------------------------------------------------------
    def step(self) -> tuple[str | None, StateGraph, StateGraph, bool, dict]:
        """Replay the next action.

        Returns (action, prev_graph, curr_graph, done, gold).
        done is True when the task script is exhausted.
        """
        if self.current_task is None:
            raise RuntimeError("Call next_task first")
        self.step_idx += 1
        steps = self.current_task["steps"]
        if self.step_idx >= len(steps):
            return None, self.prev_graph, self.current_graph, True, {}

        rec = steps[self.step_idx]
        self.prev_graph = self.current_graph
        self.current_graph = StateGraph.from_dict(rec["graph"])
        self.global_step += 1
        done = self.step_idx == len(steps) - 1
        return rec["action"], self.prev_graph, self.current_graph, done, rec.get("gold", {})

    # ------------------------------------------------------------------
    # convenience
    # ------------------------------------------------------------------
    def task_id(self) -> str:
        return self.current_task["task_id"] if self.current_task else ""

    def target_objects(self) -> list[str]:
        return self.current_task.get("target_objects", []) if self.current_task else []
