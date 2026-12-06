"""Procedural generator for VirtualHome-style trajectory data.

Generates ~60 tasks across a fixed apartment layout. Each task JSON contains
the initial graph, the action script, per-step graphs, and gold annotations
for location/summary queries.

Run:
    python data/gen_trajectories.py --out data/tasks --seed 42
"""
from __future__ import annotations

import argparse
import copy
import json
import random
from pathlib import Path

# ----------------------------------------------------------------------
# Apartment layout
# ----------------------------------------------------------------------
ROOMS = ["kitchen", "livingroom", "bedroom", "bathroom"]

OBJECTS = {
    "kitchen": [
        ("fridge", ["CLOSED"], ["CAN_OPEN"]),
        ("microwave", ["OFF", "CLOSED"], ["CAN_OPEN", "HAS_SWITCH"]),
        ("cabinet", ["CLOSED"], ["CAN_OPEN"]),
        ("cabinet", ["CLOSED"], ["CAN_OPEN"]),
        ("stove", ["OFF"], ["HAS_SWITCH"]),
        ("sink", ["OFF"], ["HAS_SWITCH"]),
        ("countertop", [], ["SURFACE"]),
        ("plate", ["CLEAN"], ["GRABBABLE"]),
        ("plate", ["CLEAN"], ["GRABBABLE"]),
        ("mug", ["CLEAN"], ["GRABBABLE"]),
        ("bowl", ["CLEAN"], ["GRABBABLE"]),
        ("knife", ["CLEAN"], ["GRABBABLE"]),
        ("apple", [], ["GRABBABLE", "EATABLE"]),
        ("bread", [], ["GRABBABLE", "EATABLE"]),
    ],
    "livingroom": [
        ("sofa", [], ["SURFACE"]),
        ("coffeetable", [], ["SURFACE"]),
        ("tv", ["OFF"], ["HAS_SWITCH"]),
        ("bookshelf", [], ["SURFACE"]),
        ("book", [], ["GRABBABLE"]),
        ("book", [], ["GRABBABLE"]),
        ("remote", [], ["GRABBABLE"]),
    ],
    "bedroom": [
        ("bed", [], ["SURFACE"]),
        ("nightstand", [], ["SURFACE"]),
        ("lamp", ["OFF"], ["HAS_SWITCH"]),
        ("pillow", [], ["GRABBABLE"]),
        ("phone", [], ["GRABBABLE"]),
    ],
    "bathroom": [
        ("toilet", [], []),
        ("sink", ["OFF"], ["HAS_SWITCH"]),
        ("shower", ["OFF"], ["HAS_SWITCH"]),
        ("towel", [], ["GRABBABLE"]),
        ("soap", [], ["GRABBABLE"]),
    ],
}

# ----------------------------------------------------------------------
# Graph helpers
# ----------------------------------------------------------------------
_next_id = 1


def _id() -> int:
    global _next_id
    v = _next_id
    _next_id += 1
    return v


class GraphBuilder:
    def __init__(self):
        self.nodes: list[dict] = []
        self.edges: list[tuple[int, str, int]] = []
        self.char_id: int | None = None

    def add_room(self, name: str) -> int:
        nid = _id()
        self.nodes.append({
            "id": nid, "class_name": name, "states": [],
            "properties": [], "category": "Rooms",
        })
        return nid

    def add_object(self, class_name: str, states: list[str],
                   properties: list[str], room_id: int,
                   container_id: int | None = None) -> int:
        nid = _id()
        self.nodes.append({
            "id": nid, "class_name": class_name, "states": states,
            "properties": properties, "category": "Objects",
        })
        if container_id is not None:
            self.edges.append((nid, "IN", container_id))
        else:
            self.edges.append((nid, "IN", room_id))
        return nid

    def add_character(self, room_id: int) -> int:
        nid = _id()
        self.nodes.append({
            "id": nid, "class_name": "character", "states": [],
            "properties": [], "category": "Character",
        })
        self.edges.append((nid, "IN", room_id))
        self.char_id = nid
        return nid

    def snapshot(self) -> dict:
        return {
            "nodes": copy.deepcopy(self.nodes),
            "edges": [
                {"from_id": f, "relation_type": r, "to_id": t}
                for f, r, t in self.edges
            ],
        }

    # ------------------------------------------------------------------
    # mutations
    # ------------------------------------------------------------------
    def find(self, class_name: str, room: str | None = None) -> dict | None:
        room_id = self._room_id(room) if room else None
        for n in self.nodes:
            if n["class_name"] == class_name:
                if room_id is None:
                    return n
                # check IN relation
                for f, r, t in self.edges:
                    if f == n["id"] and r == "IN" and t == room_id:
                        return n
        return None

    def _room_id(self, name: str) -> int | None:
        for n in self.nodes:
            if n.get("category") == "Rooms" and n["class_name"] == name:
                return n["id"]
        return None

    def room_of(self, node_id: int) -> int | None:
        """Walk up IN edges until reaching a room node."""
        visited = set()
        stack = [node_id]
        rooms = {n["id"] for n in self.nodes if n.get("category") == "Rooms"}
        while stack:
            cur = stack.pop()
            if cur in rooms:
                return cur
            if cur in visited:
                continue
            visited.add(cur)
            for f, r, t in self.edges:
                if r == "IN":
                    if f == cur and t not in visited:
                        stack.append(t)
                    if t == cur and f not in visited:
                        stack.append(f)
        return None

    def set_state(self, node_id: int, state: str, on: bool = True):
        for n in self.nodes:
            if n["id"] == node_id:
                states = n.setdefault("states", [])
                if on and state not in states:
                    states.append(state)
                elif not on and state in states:
                    states.remove(state)
                return

    def move_object(self, node_id: int, new_container_id: int | None,
                    new_room_id: int | None = None, relation: str = "IN"):
        # remove old location edges
        self.edges = [
            e for e in self.edges
            if not (e[0] == node_id and e[1] in ("IN", "ON"))
        ]
        if new_container_id is not None:
            self.edges.append((node_id, relation, new_container_id))
        if new_room_id is not None:
            self.edges.append((node_id, "IN", new_room_id))

    def grab(self, node_id: int):
        assert self.char_id is not None
        # keep the object's room edge so it stays "in" the current room
        # while being held (VirtualHome semantics: held object remains in room)
        self.edges = [e for e in self.edges if not (e[0] == node_id and e[1] == "ON")]
        self.edges.append((self.char_id, "HOLDS_RH", node_id))

    def release(self, node_id: int, container_id: int | None = None,
                room_id: int | None = None, relation: str = "IN"):
        assert self.char_id is not None
        self.edges = [e for e in self.edges if not (e[0] == self.char_id and e[1] == "HOLDS_RH" and e[2] == node_id)]
        # remove old location edges
        self.edges = [e for e in self.edges if not (e[0] == node_id and e[1] in ("IN", "ON"))]
        if container_id is not None:
            self.edges.append((node_id, relation, container_id))
            # also link to the container's room so room_of() works
            container_room = self.room_of(container_id)
            if container_room is not None:
                self.edges.append((node_id, "IN", container_room))
        if room_id is not None:
            self.edges.append((node_id, "IN", room_id))


# ----------------------------------------------------------------------
# Task generators
# ----------------------------------------------------------------------

def _pick_and_place(g: GraphBuilder, rng: random.Random) -> dict:
    obj_cls, target_room = rng.choice([
        ("plate", "kitchen"), ("mug", "kitchen"), ("book", "livingroom"),
        ("towel", "bathroom"), ("pillow", "bedroom"),
    ])
    container = rng.choice(["cabinet", "countertop", "coffeetable", "nightstand"])
    src_room = rng.choice(ROOMS)
    obj = g.find(obj_cls)
    if obj is None:
        return {}
    # ensure object starts somewhere
    tgt_room_id = g._room_id(target_room)
    src_room_id = g._room_id(src_room)
    g.move_object(obj["id"], None, src_room_id)
    instruction = f"Put the {obj_cls} on the {container} in the {target_room}"
    script = [
        f"[Walk] <{src_room}>",
        f"[Grab] <{obj_cls}>",
        f"[Walk] <{target_room}>",
        f"[PutBack] <{obj_cls}> <{container}>",
    ]
    return {
        "instruction": instruction,
        "target_objects": [obj_cls],
        "script": script,
    }


def _open_close(g: GraphBuilder, rng: random.Random) -> dict:
    obj = rng.choice(["fridge", "microwave", "cabinet"])
    instruction = f"Open the {obj}"
    script = [f"[Walk] <kitchen>", f"[Open] <{obj}>"]
    return {
        "instruction": instruction,
        "target_objects": [obj],
        "script": script,
    }


def _switch_on(g: GraphBuilder, rng: random.Random) -> dict:
    obj, room = rng.choice([("tv", "livingroom"), ("lamp", "bedroom"), ("microwave", "kitchen")])
    instruction = f"Turn on the {obj}"
    script = [f"[Walk] <{room}>", f"[SwitchOn] <{obj}>"]
    return {
        "instruction": instruction,
        "target_objects": [obj],
        "script": script,
    }


def _clean_and_place(g: GraphBuilder, rng: random.Random) -> dict:
    obj = rng.choice(["plate", "mug", "bowl"])
    instruction = f"Clean the {obj} and put it in the cabinet"
    script = [
        f"[Walk] <kitchen>",
        f"[Grab] <{obj}>",
        f"[Walk] <kitchen>",
        f"[PutBack] <{obj}> <sink>",
        f"[SwitchOn] <sink>",
        f"[SwitchOff] <sink>",
        f"[Grab] <{obj}>",
        f"[PutBack] <{obj}> <cabinet>",
    ]
    return {
        "instruction": instruction,
        "target_objects": [obj],
        "script": script,
    }


TASK_GENERATORS = [_pick_and_place, _open_close, _switch_on, _clean_and_place]


# ----------------------------------------------------------------------
# Action interpreter (produces per-step graphs)
# ----------------------------------------------------------------------

def apply_action(g: GraphBuilder, action: str) -> None:
    parts = action.replace("[", "").replace("]", "").split()
    verb = parts[0]
    args = [a.strip("<>") for a in parts[1:]]

    if verb == "Walk":
        room = args[0]
        room_id = g._room_id(room)
        if room_id is not None and g.char_id is not None:
            g.move_object(g.char_id, None, room_id)
    elif verb == "Grab":
        obj = g.find(args[0])
        if obj is not None:
            g.grab(obj["id"])
    elif verb == "PutBack":
        obj = g.find(args[0])
        container = g.find(args[1]) if len(args) > 1 else None
        if obj is not None:
            if container is not None:
                g.release(obj["id"], container_id=container["id"], relation="ON")
            else:
                # put in current room
                char_room = g.room_of(g.char_id) if g.char_id else None
                g.release(obj["id"], room_id=char_room)
    elif verb == "Open":
        obj = g.find(args[0])
        if obj is not None:
            g.set_state(obj["id"], "OPEN", True)
            g.set_state(obj["id"], "CLOSED", False)
    elif verb == "Close":
        obj = g.find(args[0])
        if obj is not None:
            g.set_state(obj["id"], "CLOSED", True)
            g.set_state(obj["id"], "OPEN", False)
    elif verb == "SwitchOn":
        obj = g.find(args[0])
        if obj is not None:
            g.set_state(obj["id"], "ON", True)
            g.set_state(obj["id"], "OFF", False)
    elif verb == "SwitchOff":
        obj = g.find(args[0])
        if obj is not None:
            g.set_state(obj["id"], "OFF", True)
            g.set_state(obj["id"], "ON", False)


# ----------------------------------------------------------------------
# Gold annotation computation
# ----------------------------------------------------------------------

def compute_gold(g: GraphBuilder, target_objects: list[str]) -> dict:
    node_map = {n["id"]: n for n in g.nodes}

    def room_name(rid: int | None) -> str | None:
        return node_map[rid]["class_name"] if rid is not None and rid in node_map else None

    location = {}
    for obj_cls in target_objects:
        obj = g.find(obj_cls)
        if obj is None:
            continue
        room = g.room_of(obj["id"])
        container = None
        for f, r, t in g.edges:
            if f == obj["id"] and r in ("IN", "ON"):
                tgt = node_map.get(t)
                if tgt and tgt.get("category") != "Rooms":
                    container = tgt["class_name"]
        location[obj_cls] = {
            "object": obj_cls,
            "container": container,
            "room": room_name(room),
        }

    salient = ["fridge", "microwave", "cabinet", "stove", "sink", "tv",
               "plate", "mug", "book", "towel", "lamp"]
    summary_slots = {}
    for cls in salient:
        obj = g.find(cls)
        if obj is None:
            summary_slots[cls] = None
            continue
        room = g.room_of(obj["id"])
        states = " ".join(obj.get("states", [])) or "IDLE"
        summary_slots[cls] = f"{states} in {room_name(room) or 'unknown'}"

    return {"location": location, "summary_slots": summary_slots}


# ----------------------------------------------------------------------
# Main generation loop
# ----------------------------------------------------------------------

def build_apartment() -> GraphBuilder:
    g = GraphBuilder()
    room_ids = {r: g.add_room(r) for r in ROOMS}
    for room, objs in OBJECTS.items():
        rid = room_ids[room]
        for cls, states, props in objs:
            g.add_object(cls, states, props, rid)
    g.add_character(room_ids["kitchen"])
    return g


def generate_tasks(n_tasks: int, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    tasks = []
    # One shared apartment per session; tasks mutate it persistently.
    shared_g = build_apartment()
    for i in range(n_tasks):
        gen = TASK_GENERATORS[i % len(TASK_GENERATORS)]
        spec = gen(shared_g, rng)
        if not spec:
            continue

        steps = []
        current = shared_g.snapshot()
        gold = compute_gold(shared_g, spec["target_objects"])
        steps.append({
            "action": None,
            "graph": current,
            "gold": gold,
        })
        for action in spec["script"]:
            apply_action(shared_g, action)
            current = shared_g.snapshot()
            gold = compute_gold(shared_g, spec["target_objects"])
            steps.append({
                "action": action,
                "graph": current,
                "gold": gold,
            })

        tasks.append({
            "task_id": f"task_{i:04d}",
            "instruction": spec["instruction"],
            "target_objects": spec["target_objects"],
            "initial_graph": steps[0]["graph"],
            "steps": steps[1:],  # skip duplicate initial
        })
    return tasks


def generate_sessions(tasks: list[dict], n_sessions: int = 5,
                      tasks_per_session: int = 8) -> list[dict]:
    sessions = []
    for s in range(n_sessions):
        chunk = tasks[s * tasks_per_session:(s + 1) * tasks_per_session]
        if not chunk:
            break
        sessions.append({
            "session_id": f"session_{s:02d}",
            "task_ids": [t["task_id"] for t in chunk],
        })
    return sessions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("data/tasks"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-tasks", type=int, default=60)
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    tasks = generate_tasks(args.n_tasks, args.seed)
    for t in tasks:
        path = args.out / f"{t['task_id']}.json"
        path.write_text(json.dumps(t, ensure_ascii=False, indent=2))

    sessions = generate_sessions(tasks)
    (args.out.parent / "sessions.json").write_text(
        json.dumps(sessions, ensure_ascii=False, indent=2))
    print(f"Generated {len(tasks)} tasks and {len(sessions)} sessions to {args.out}")


if __name__ == "__main__":
    main()
