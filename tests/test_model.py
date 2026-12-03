"""Local stdlib HTTP tests for cachelab.model.ModelClient."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
import socket
import threading
import time
import unittest

from cachelab.backend import invoke
from cachelab.model import ModelClient
from cachelab.replay import stream_strategy


def sample_graph() -> dict:
    return {
        "nodes": [
            {"id": 1, "class_name": "kitchen", "category": "Rooms", "states": []},
            {"id": 2, "class_name": "cabinet", "states": ["CLOSED"]},
            {"id": 3, "class_name": "plate", "states": ["CLEAN"]},
            {"id": 4, "class_name": "tv", "states": ["OFF"]},
        ],
        "edges": [
            {"from_id": 2, "relation_type": "IN", "to_id": 1},
            {"from_id": 3, "relation_type": "IN", "to_id": 2},
            {"from_id": 4, "relation_type": "IN", "to_id": 1},
        ],
    }


class _StubServer:
    """Ephemeral localhost HTTP server returning scripted responses."""

    def __init__(self, handler_fn):
        self.requests: list[dict] = []
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length).decode("utf-8")
                parsed_body = json.loads(raw_body) if raw_body else None
                server_ref.requests.append(
                    {
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "body": parsed_body,
                    }
                )
                status, payload = handler_fn(self.path, self.headers, parsed_body)
                if isinstance(payload, dict):
                    encoded = json.dumps(payload).encode("utf-8")
                    ctype = "application/json"
                else:
                    encoded = str(payload).encode("utf-8")
                    ctype = "text/plain"
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def log_message(self, format, *args):
                return

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


def _chat_ok(content: str, *, finish_reason: str = "stop", model: str = "qwen2.5-7b-test", fp: str = "fp-123"):
    return 200, {
        "model": model,
        "system_fingerprint": fp,
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
    }


class ModelClientTests(unittest.TestCase):
    def test_valid_location_and_summary_and_configuration_hides_secret(self):
        secret = "sk-super-secret-value-999"
        env_name = "VHCACHE_TEST_API_KEY"
        old = os.environ.get(env_name)
        os.environ[env_name] = secret
        try:
            def handler(path, headers, body):
                prompt = body["messages"][1]["content"]
                if "Target object class: plate" in prompt:
                    return _chat_ok('```json\n{"object": "plate", "container": "cabinet", "room": "kitchen"}\n```')
                return _chat_ok(
                    json.dumps(
                        {
                            "cabinet": "CLOSED in kitchen",
                            "plate": "CLEAN in kitchen",
                            "tv": "OFF in kitchen",
                        }
                    )
                )

            with _StubServer(handler) as srv:
                client = ModelClient(srv.base_url, "qwen2.5-7b", api_key_env=env_name, timeout=5)
                cfg = client.configuration()
                cfg_text = json.dumps(cfg)
                self.assertNotIn(secret, cfg_text)
                self.assertEqual(cfg["api_key_env"], env_name)
                self.assertIn("prompt_sha256", cfg)
                self.assertIn("location", cfg["prompts"])

                loc = invoke(client, "location", "plate", sample_graph())
                self.assertIsNone(loc["error"])
                self.assertEqual(loc["answer"], {"object": "plate", "container": "cabinet", "room": "kitchen"})
                self.assertEqual(loc["response_model"], "qwen2.5-7b-test")
                self.assertEqual(loc["system_fingerprint"], "fp-123")
                self.assertEqual(srv.requests[0]["auth"], f"Bearer {secret}")
                self.assertEqual(srv.requests[0]["path"], "/v1/chat/completions")

                summ = invoke(client, "summary", None, sample_graph())
                self.assertIsNone(summ["error"])
                self.assertEqual(summ["answer"]["plate"], "CLEAN in kitchen")
        finally:
            if old is None:
                os.environ.pop(env_name, None)
            else:
                os.environ[env_name] = old

    def test_rejects_credentials_in_url_and_missing_api_key_before_request(self):
        with self.assertRaises(ValueError):
            ModelClient("http://user:pass@127.0.0.1:8000/v1", "m")

        called = []

        def handler(path, headers, body):
            called.append(True)
            return _chat_ok("{}")

        env_name = "VHCACHE_DEFINITELY_UNSET_KEY"
        os.environ.pop(env_name, None)
        with _StubServer(handler) as srv:
            client = ModelClient(srv.base_url, "m", api_key_env=env_name, timeout=5)
            out = invoke(client, "location", "plate", sample_graph())
            self.assertEqual(out["error"], "missing_api_key_env")
            self.assertEqual(out["error_type"], "configuration")
            self.assertIsNone(out["answer"])
            self.assertEqual(called, [])

    def test_bad_json_missing_fields_and_truncation(self):
        cases = [
            ("bad_json", _chat_ok("not json at all"), "invalid_json"),
            ("missing_field", _chat_ok('{"object": "plate", "room": "kitchen"}'), "invalid_location_schema"),
            ("truncated", _chat_ok('{"object": "plate", "container":', finish_reason="length"), "truncated_output"),
            (
                "truncated_valid_json",
                _chat_ok('{"object": "plate", "container": "cabinet", "room": "kitchen"}', finish_reason="length"),
                "truncated_output",
            ),
        ]
        for label, response_pair, expected_error in cases:
            with self.subTest(label=label):
                with _StubServer(lambda p, h, b, rp=response_pair: rp) as srv:
                    client = ModelClient(srv.base_url, "m", timeout=5)
                    out = invoke(client, "location", "plate", sample_graph())
                    self.assertIsNone(out["answer"])
                    self.assertEqual(out["error"], expected_error)
                    self.assertEqual(out["error_type"], "output")

    def test_http_failure_does_not_leak_secret_body(self):
        secret = "sk-leaked-in-error-body"

        def handler(path, headers, body):
            return 500, f"internal error echoing {secret}"

        with _StubServer(handler) as srv:
            client = ModelClient(srv.base_url, "m", timeout=5)
            out = invoke(client, "location", "plate", sample_graph())
            self.assertIsNone(out["answer"])
            self.assertEqual(out["error"], "http_error:500")
            self.assertEqual(out["error_type"], "transport")
            self.assertNotIn(secret, json.dumps(out))

    def test_connection_failure_and_timeout(self):
        # Find an unused localhost port so connection is refused cleanly
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        unused_port = sock.getsockname()[1]
        sock.close()

        client = ModelClient(f"http://127.0.0.1:{unused_port}/v1", "m", timeout=5)
        out = invoke(client, "location", "plate", sample_graph())
        self.assertIsNone(out["answer"])
        self.assertEqual(out["error"], "connection_error")
        self.assertEqual(out["error_type"], "transport")

        def slow_handler(path, headers, body):
            time.sleep(0.4)
            return _chat_ok('{"object": "plate", "container": "cabinet", "room": "kitchen"}')

        with _StubServer(slow_handler) as srv:
            fast_client = ModelClient(srv.base_url, "m", timeout=0.05)
            timed = invoke(fast_client, "location", "plate", sample_graph())
            self.assertIsNone(timed["answer"])
            self.assertEqual(timed["error"], "request_timeout")
            self.assertEqual(timed["error_type"], "transport")

    def test_replay_integration_no_gold_fallback_and_identical_fine_coarse_prompt(self):
        graph = sample_graph()
        gold = {
            "location": {"plate": {"object": "plate", "container": "cabinet", "room": "kitchen"}},
            "summary_slots": {"cabinet": "CLOSED in kitchen", "plate": "CLEAN in kitchen", "tv": "OFF in kitchen"},
        }
        tasks = {"t1": {"target_objects": ["plate"], "steps": [{"graph": graph, "gold": gold}] * 2}}
        sessions = [{"session_id": "s1", "task_ids": ["t1"]}]

        # 1. Verify failure is never cached and never falls back to gold
        with _StubServer(lambda p, h, b: (502, "bad gateway")) as srv:
            client = ModelClient(srv.base_url, "m", timeout=5)
            buf = io.StringIO()
            stream_strategy(
                sessions,
                tasks,
                {"graph_discontinuities": []},
                ("dependency-fine", "dependency", 5, "fine"),
                client,
                "reset",
                buf,
            )
            events = [json.loads(line) for line in buf.getvalue().splitlines() if '"event_type": "request"' in line]
            self.assertEqual(len(events), 4)
            self.assertTrue(all(not e["reused"] for e in events))
            self.assertTrue(all(e["answer"] is None and e["error"] == "http_error:502" for e in events))

        # 2. Verify fine and coarse send identical prompt payloads
        captured_by_granularity = {}
        for gran in ("fine", "coarse"):
            def ok_handler(path, headers, body):
                if "Target object class: plate" in body["messages"][1]["content"]:
                    return _chat_ok('{"object": "plate", "container": "cabinet", "room": "kitchen"}')
                return _chat_ok(json.dumps(gold["summary_slots"]))

            with _StubServer(ok_handler) as srv:
                client = ModelClient(srv.base_url, "m", timeout=5)
                buf = io.StringIO()
                stream_strategy(
                    sessions,
                    tasks,
                    {"graph_discontinuities": []},
                    (f"dependency-{gran}", "dependency", 5, gran),
                    client,
                    "reset",
                    buf,
                )
                captured_by_granularity[gran] = [r["body"]["messages"] for r in srv.requests]

        self.assertEqual(captured_by_granularity["fine"], captured_by_granularity["coarse"])


if __name__ == "__main__":
    unittest.main()
