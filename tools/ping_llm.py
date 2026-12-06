#!/usr/bin/env python3
"""One real call through the package's LLMClient to check endpoint, model name and latency.

    python tools/ping_llm.py --base-url http://HOST:PORT/v1 --model Qwen2.5-7B-Instruct [--api-key KEY]
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_base import TrajectoryEnv  # noqa: E402
from judge import parse_json_loose  # noqa: E402
from llm.client import LLMClient  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--base-url", required=True)
p.add_argument("--model", default="Qwen2.5-7B-Instruct")
p.add_argument("--api-key", default=os.environ.get("QWEN_API_KEY", "EMPTY"), help="default: $QWEN_API_KEY")
a = p.parse_args()

client = LLMClient(base_url=a.base_url, api_key=a.api_key, model=a.model)
try:
    print("models served:", [m.id for m in client.client.models.list().data])
except Exception as e:  # noqa: BLE001
    print("models.list failed (some servers do not offer it):", e)
env = TrajectoryEnv(ROOT / "data60")
env.start_session(0)
task = env.next_task()
_, _, graph, _, gold = env.step()
obj = task["target_objects"][0]
prompt = (ROOT / "prompts" / "location.txt").read_text().format(
    object_name=obj, subgraph_text=graph.ego_subgraph(obj, radius=1).to_text())
text, latency = client.chat(prompt)
print(f"latency {latency:.2f}s, temperature {client.temperature}, max_tokens {client.max_tokens}")
print("reply:", text)
print("parsed:", parse_json_loose(text), "| gold:", json.dumps(gold["location"][obj]))
