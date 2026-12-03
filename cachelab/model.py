"""OpenAI-compatible Chat Completions client implemented with the Python stdlib.

This adapter satisfies ``cachelab.backend.Backend``:
  - ``configuration()`` returns reproducible prompt/model settings without secrets.
  - ``generate(kind, target, graph)`` queries the model using only the full graph
    and query metadata (never ``gold``), validates the structured JSON response,
    and classifies failures without silent retries or gold fallback.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import socket
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener, urlopen

PROMPT_VERSION = "vh-cache-prompt-v2"

# Salient object classes used in the course dataset summary_slots.
SALIENT_CLASSES: tuple[str, ...] = (
    "fridge",
    "microwave",
    "cabinet",
    "stove",
    "sink",
    "tv",
    "plate",
    "mug",
    "book",
    "towel",
    "lamp",
)

SYSTEM_PROMPT = (
    "You are a precise VirtualHome household state analyst. "
    "Follow the exact JSON schema requested. Output only a single valid JSON object "
    "with no markdown commentary or extra keys."
)

LOCATION_PROMPT = """Task: Report the location of the target object from the VirtualHome state graph.

Target object class: {target}

Rules (strictly follow the Edges list; do NOT guess from common sense):
- If multiple nodes share the same class name, use the one with the smallest id.
- Only use IN and ON edges to determine container and room. Ignore CLOSE_TO and HOLDS edges.
- "object": the target object class name (string).
- "container": the immediate non-room object that the target is IN or ON (e.g. "cabinet", "table", "fridge"), or null if the target is directly IN a room or has no non-room IN/ON parent.
- "room": the room class name (node with category=Rooms) reached by following IN edges, or null if unknown.

State graph:
{graph_text}

Return ONLY a JSON object with exact keys "object", "container", "room".
Example: {{"object": "plate", "container": "cabinet", "room": "kitchen"}}"""

SUMMARY_PROMPT = """Task: Summarize the state and room of each requested salient object from the VirtualHome state graph.

Requested salient object classes:
{salient_list}

Rules (strictly follow the Nodes and Edges lists; do NOT guess from common sense):
- For each requested class, use the node with the smallest id.
- Value format: "<STATES> in <room>" (e.g. "CLOSED in kitchen", "OFF CLOSED in kitchen").
- If a node has empty states (states=[]), ALWAYS use "IDLE" as its state (e.g. "IDLE in livingroom"). Never write "NONE".
- Find <room> strictly by following IN edges to a node with category=Rooms (do NOT assume an object's typical room).
- If a requested object class is not present in the graph, use null.

State graph:
{graph_text}

Return ONLY a JSON object mapping each requested class name to its summary string or null.
Example: {{"fridge": "CLOSED in kitchen", "microwave": "OFF CLOSED in kitchen", "book": "IDLE in livingroom"}}"""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _validate_base_url(base_url: str) -> str:
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError("base_url must be a non-empty string")
    cleaned = base_url.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("base_url must be a valid http or https URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("base_url must not contain embedded credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("base_url must not contain query parameters or fragments")
    return cleaned.rstrip("/")


def format_graph(graph: dict[str, Any]) -> str:
    """Serialize the full VirtualHome state graph deterministically for the prompt.

    Preserves every node and edge in its original order so that model inputs are
    identical across all cache strategies and granularities.
    """
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    id_to_name = {
        node.get("id"): node.get("class_name", "unknown")
        for node in nodes
        if isinstance(node, dict)
    }

    node_lines: list[str] = []
    for node in nodes:
        nid = node.get("id")
        cname = node.get("class_name", "unknown")
        category = node.get("category")
        states = node.get("states") or []
        cat_part = f" category={category}" if category else ""
        states_part = ",".join(str(s) for s in states) if states else ""
        node_lines.append(f"- #{nid} {cname}{cat_part} states=[{states_part}]")

    edge_lines: list[str] = []
    for edge in edges:
        src = edge.get("from_id")
        rel = edge.get("relation_type", "UNKNOWN")
        dst = edge.get("to_id")
        src_name = id_to_name.get(src, "unknown")
        dst_name = id_to_name.get(dst, "unknown")
        edge_lines.append(f"- {src_name}(#{src}) --{rel}--> {dst_name}(#{dst})")

    nodes_block = "\n".join(node_lines) if node_lines else "(none)"
    edges_block = "\n".join(edge_lines) if edge_lines else "(none)"
    return f"Nodes:\n{nodes_block}\nEdges:\n{edges_block}"


def _extract_json_object(text: str) -> tuple[dict[str, Any] | None, str | None]:
    """Strictly parse a single JSON object, tolerating optional markdown fences."""
    if not isinstance(text, str) or not text.strip():
        return None, "empty_output"
    cleaned = text.strip()
    fence_match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        return None, "invalid_json"
    if not isinstance(parsed, dict):
        return None, "non_object_json"
    try:
        json.dumps(parsed, allow_nan=False)
    except ValueError:
        return None, "non_finite_json"
    return parsed, None


def _validate_location_answer(parsed: dict[str, Any]) -> str | None:
    expected_keys = {"object", "container", "room"}
    if set(parsed.keys()) != expected_keys:
        return "invalid_location_schema"
    if not isinstance(parsed["object"], str) or not parsed["object"].strip():
        return "invalid_location_object"
    if parsed["container"] is not None and not isinstance(parsed["container"], str):
        return "invalid_location_container"
    if parsed["room"] is not None and not isinstance(parsed["room"], str):
        return "invalid_location_room"
    return None


def _validate_summary_answer(parsed: dict[str, Any], expected_classes: list[str]) -> str | None:
    if not parsed:
        return "empty_summary_schema"
    for key, value in parsed.items():
        if not isinstance(key, str) or not key.strip():
            return "invalid_summary_key"
        if value is not None and not isinstance(value, str):
            return "invalid_summary_value"
    missing = [cls for cls in expected_classes if cls not in parsed]
    if missing:
        return "missing_summary_keys"
    return None


def _failure_outcome(
    latency: float,
    error: str,
    error_type: str,
    *,
    raw_output: str | None = None,
    usage: dict[str, Any] | None = None,
    finish_reason: str | None = None,
    response_model: str | None = None,
    system_fingerprint: str | None = None,
) -> dict[str, Any]:
    outcome: dict[str, Any] = {
        "answer": None,
        "raw_output": raw_output,
        "latency_seconds": max(0.0, float(latency)),
        "error": error,
        "error_type": error_type,
        "usage": usage if isinstance(usage, dict) else {},
        "finish_reason": finish_reason,
    }
    if response_model is not None:
        outcome["response_model"] = response_model
    if system_fingerprint is not None:
        outcome["system_fingerprint"] = system_fingerprint
    return outcome


class ModelClient:
    """OpenAI-compatible Chat Completions backend adhering to ``cachelab.backend.Backend``."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key_env: str | None = None,
        timeout: float = 60,
        temperature: float = 0,
        max_tokens: int = 256,
    ):
        self.base_url = _validate_base_url(base_url)
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model must be a non-empty string")
        self.model = model.strip()
        if api_key_env is not None:
            if not isinstance(api_key_env, str) or not api_key_env.strip():
                raise ValueError("api_key_env must be None or a non-empty env var name")
            self.api_key_env = api_key_env.strip()
        else:
            self.api_key_env = None
        if (
            not isinstance(timeout, (int, float))
            or isinstance(timeout, bool)
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a finite positive number")
        if (
            not isinstance(temperature, (int, float))
            or isinstance(temperature, bool)
            or not math.isfinite(temperature)
            or temperature < 0
        ):
            raise ValueError("temperature must be a finite non-negative number")
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer")
        self.timeout = float(timeout)
        self.temperature = float(temperature)
        self.max_tokens = max_tokens

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def configuration(self) -> dict[str, Any]:
        """Return reproducible settings and prompt templates without credentials."""
        prompts = {
            "system": SYSTEM_PROMPT,
            "location": LOCATION_PROMPT,
            "summary": SUMMARY_PROMPT,
        }
        return {
            "adapter": "openai-chat-completions-stdlib",
            "base_url": self.base_url,
            "endpoint": self.endpoint,
            "model": self.model,
            "api_key_env": self.api_key_env,
            "timeout": self.timeout,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "prompt_version": PROMPT_VERSION,
            "prompts": prompts,
            "prompt_sha256": hashlib.sha256(_canonical_json(prompts).encode("utf-8")).hexdigest(),
            "salient_classes": list(SALIENT_CLASSES),
            "version_evidence": "per_event_response_model_and_fingerprint_or_unknown",
        }

    def _salient_for_graph(self, graph: dict[str, Any]) -> list[str]:
        present = {
            node.get("class_name")
            for node in graph.get("nodes", [])
            if isinstance(node, dict)
        }
        selected = [cls for cls in SALIENT_CLASSES if cls in present]
        return selected if selected else list(SALIENT_CLASSES)

    def _build_messages(
        self, kind: str, target: str | None, graph: dict[str, Any]
    ) -> tuple[list[dict[str, str]], list[str]]:
        graph_text = format_graph(graph)
        if kind == "location":
            user_prompt = LOCATION_PROMPT.format(target=target, graph_text=graph_text)
            expected_salient: list[str] = []
        else:
            expected_salient = self._salient_for_graph(graph)
            salient_list = ", ".join(expected_salient)
            user_prompt = SUMMARY_PROMPT.format(
                salient_list=salient_list,
                graph_text=graph_text,
            )
        return (
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            expected_salient,
        )

    def generate(self, kind: str, target: str | None, graph: dict[str, Any]) -> dict[str, Any]:
        """Call the OpenAI-compatible Chat Completions endpoint once and validate output."""
        started = perf_counter()
        if kind not in {"location", "summary"}:
            return _failure_outcome(
                perf_counter() - started,
                "unknown_query_kind",
                "configuration",
            )
        if kind == "location" and (not isinstance(target, str) or not target.strip()):
            return _failure_outcome(
                perf_counter() - started,
                "missing_location_target",
                "configuration",
            )

        headers = {"Content-Type": "application/json"}
        if self.api_key_env is not None:
            api_key = os.environ.get(self.api_key_env)
            if not api_key:
                return _failure_outcome(
                    perf_counter() - started,
                    "missing_api_key_env",
                    "configuration",
                )
            headers["Authorization"] = f"Bearer {api_key}"

        messages, expected_salient = self._build_messages(kind, target, graph)
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(self.endpoint, data=body_bytes, headers=headers, method="POST")

        hostname = (urlsplit(self.base_url).hostname or "").lower()
        opener = build_opener(ProxyHandler({})) if hostname in {"127.0.0.1", "localhost", "::1"} else None

        try:
            response_ctx = (
                opener.open(request, timeout=self.timeout)
                if opener is not None
                else urlopen(request, timeout=self.timeout)
            )
            with response_ctx as response:
                raw_http_body = response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            # Never log response body or headers: they may echo secrets or internal details.
            return _failure_outcome(
                perf_counter() - started,
                f"http_error:{exc.code}",
                "transport",
            )
        except (TimeoutError, socket.timeout):
            return _failure_outcome(
                perf_counter() - started,
                "request_timeout",
                "transport",
            )
        except URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                return _failure_outcome(
                    perf_counter() - started,
                    "request_timeout",
                    "transport",
                )
            return _failure_outcome(
                perf_counter() - started,
                "connection_error",
                "transport",
            )

        latency = perf_counter() - started

        try:
            envelope = json.loads(raw_http_body)
        except json.JSONDecodeError:
            return _failure_outcome(
                latency,
                "invalid_http_json",
                "output",
                raw_output=raw_http_body,
            )

        if not isinstance(envelope, dict):
            return _failure_outcome(
                latency,
                "invalid_http_envelope",
                "output",
                raw_output=raw_http_body,
            )

        usage = envelope.get("usage") if isinstance(envelope.get("usage"), dict) else {}
        response_model = envelope.get("model") if isinstance(envelope.get("model"), str) else "unknown"
        system_fingerprint = (
            envelope.get("system_fingerprint")
            if isinstance(envelope.get("system_fingerprint"), str)
            else "unknown"
        )

        choices = envelope.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return _failure_outcome(
                latency,
                "missing_choices",
                "output",
                raw_output=raw_http_body,
                usage=usage,
                response_model=response_model,
                system_fingerprint=system_fingerprint,
            )

        choice = choices[0]
        finish_reason = choice.get("finish_reason") if isinstance(choice.get("finish_reason"), str) else None
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            return _failure_outcome(
                latency,
                "missing_message_content",
                "output",
                raw_output=raw_http_body,
                usage=usage,
                finish_reason=finish_reason,
                response_model=response_model,
                system_fingerprint=system_fingerprint,
            )

        parsed, parse_error = _extract_json_object(content)
        if parse_error is not None or parsed is None:
            error_code = "truncated_output" if finish_reason == "length" else (parse_error or "invalid_json")
            return _failure_outcome(
                latency,
                error_code,
                "output",
                raw_output=content,
                usage=usage,
                finish_reason=finish_reason,
                response_model=response_model,
                system_fingerprint=system_fingerprint,
            )

        if finish_reason == "length":
            return _failure_outcome(
                latency,
                "truncated_output",
                "output",
                raw_output=content,
                usage=usage,
                finish_reason=finish_reason,
                response_model=response_model,
                system_fingerprint=system_fingerprint,
            )

        schema_error = (
            _validate_location_answer(parsed)
            if kind == "location"
            else _validate_summary_answer(parsed, expected_salient)
        )
        if schema_error is not None:
            return _failure_outcome(
                latency,
                schema_error,
                "output",
                raw_output=content,
                usage=usage,
                finish_reason=finish_reason,
                response_model=response_model,
                system_fingerprint=system_fingerprint,
            )

        return {
            "answer": parsed,
            "raw_output": content,
            "latency_seconds": max(0.0, float(latency)),
            "error": None,
            "error_type": None,
            "usage": usage,
            "finish_reason": finish_reason,
            "response_model": response_model,
            "system_fingerprint": system_fingerprint,
        }
