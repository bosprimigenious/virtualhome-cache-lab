#!/usr/bin/env python3
"""run_experiment.py plus a raw-reply log; nothing else changes.

    python tools/logged_run.py --log run/llm_log.jsonl [--extra-body JSON] -- <run_experiment.py args>

LLMClient.chat is wrapped so that each successful call also appends
{"n", "prompt_sha256", "cache_type", "object", "reply", "latency"} to the log.
Call counting, latency accounting, retries and decoding parameters are the
package's own (temperature=0, max_tokens=256).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import llm.client  # noqa: E402

argv = sys.argv[1:]
log_path = Path(argv[argv.index("--log") + 1])
extra_body = json.loads(argv[argv.index("--extra-body") + 1]) if "--extra-body" in argv else None
run_args = argv[argv.index("--") + 1:]

_original_chat = llm.client.LLMClient.chat
_counter = {"n": 0}


def logged_chat(self, prompt: str, system: str | None = None):
    if extra_body and not getattr(self, "_extra_body_set", False):
        # provider switch only (e.g. {"enable_thinking": false} for Qwen3 on
        # DashScope); decoding stays temperature=0, max_tokens=256
        create = self.client.chat.completions.create
        self.client.chat.completions.create = lambda **kw: create(extra_body=extra_body, **kw)
        self._extra_body_set = True
    text, latency = _original_chat(self, prompt, system)
    _counter["n"] += 1
    cache_type = re.search(r"CACHE_TYPE:\s*(\w+)", prompt)
    obj = re.search(r"OBJECT:\s*(\w+)", prompt)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "n": _counter["n"],
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "cache_type": cache_type.group(1) if cache_type else None,
            "object": obj.group(1) if obj else None,
            "reply": text,
            "latency": latency,
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "extra_body": extra_body,
        }, ensure_ascii=False) + "\n")
    return text, latency


llm.client.LLMClient.chat = logged_chat

import run_experiment  # noqa: E402

sys.argv = ["run_experiment.py"] + run_args
run_experiment.main()
