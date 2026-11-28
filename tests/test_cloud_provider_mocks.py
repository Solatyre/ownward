"""In-process cloud provider mocks: proves the SELECTED provider is actually called on success.

No HTTP leaves the process: httpx.post is replaced by a fake that records the call and returns a
well-formed success payload for each provider, and socket connects are patched to fail loudly if
anything tries the network. A fake key is used; it must reach the provider's auth slot (header or
query param) and must never appear in the URL.

Run:  python -m unittest tests.test_cloud_provider_mocks -v
"""
from __future__ import annotations

import os
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api import llm  # noqa: E402

FAKE_KEY = "sk-test-MOCK-KEY-NEVER-REAL-0001"
MARKER = "MOCKED-CLOUD-QUESTION"
PROVIDER_KEYS = ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")

CONTEXT = {
    "mode": "warmup_ownership",
    "assignment": {
        "course_code": "COM1001",
        "title": "Binary Search & Inventory Lookup Lab",
        "rubric": [{"id": "R1", "name": "Loop Invariant & Termination", "weight": 30,
                    "criteria": "Explains loop termination."}],
        "lecture_notes": [{"id": "N1", "label": "Week 4 · Binary Search Invariants", "text": "Invariant."}],
    },
    "probe": {"line_start": 5, "line_end": 7, "snippet": "while low <= high:\n    mid = low + (high - low) // 2"},
    "student_answer": "",
    "turn_number": 0,
    "evaluation": {},
}

PAYLOADS = {
    "openai": {"choices": [{"message": {"content": f"{MARKER}: walk me through the loop invariant?"}}]},
    "gemini": {"candidates": [{"content": {"parts": [{"text": f"{MARKER}: walk me through the loop invariant?"}]}}]},
    "anthropic": {"content": [{"type": "text", "text": f"{MARKER}: walk me through the loop invariant?"}]},
}

EXPECTED = {
    "openai": ("api.openai.com", "/v1/chat/completions"),
    "gemini": ("generativelanguage.googleapis.com", "/v1beta/models/"),
    "anthropic": ("api.anthropic.com", "/v1/messages"),
}


def _ok_response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.raise_for_status.return_value = None
    resp.json.return_value = payload
    return resp


def _fake_post_ok(url, **kwargs):
    for provider, (host, path) in EXPECTED.items():
        if host in url and path in url:
            return _ok_response(PAYLOADS[provider])
    raise AssertionError(f"unexpected provider URL in mock: {url}")


def _no_network(*_args, **_kwargs):
    raise AssertionError("test attempted a real socket connect; cloud mocks must cover every call")


class CloudProviderMocks(unittest.TestCase):
    def setUp(self) -> None:
        env_patch = patch.dict(os.environ, {k: "" for k in PROVIDER_KEYS})
        env_patch.start()
        self.addCleanup(env_patch.stop)
        self.enter(patch.object(llm, "_ENV_LOADED", True))
        self.enter(patch.object(llm, "_SESSION_SELECTED", None))
        self.enter(patch.dict(llm._SESSION_KEYS, {}, clear=True))
        self.enter(patch("socket.socket.connect", side_effect=_no_network))
        self.enter(patch("socket.getaddrinfo", side_effect=_no_network))

    def enter(self, cm):
        mocked = cm.start()
        self.addCleanup(cm.stop)
        return mocked

    def _post_mock(self, side_effect=_fake_post_ok):
        return self.enter(patch("api.llm.httpx.post", side_effect=side_effect))

    def test_selected_openai_is_called_with_session_key_in_header(self):
        post = self._post_mock()
        llm.set_session_provider("openai", api_key=FAKE_KEY)
        result = llm.generate_examiner_turn(CONTEXT, engine_preference="auto")
        self.assertEqual(post.call_count, 1)
        url = post.call_args.args[0]
        self.assertIn("api.openai.com", url)
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], f"Bearer {FAKE_KEY}")
        self.assertEqual(result["engine_used"], "openai")
        self.assertEqual(result["model_used"], llm._PROVIDER_DEFAULT_MODELS["openai"])
        self.assertIn(MARKER, result["text"])

    def test_selected_gemini_is_called_with_session_key_in_query_param(self):
        post = self._post_mock()
        llm.set_session_provider("gemini", api_key=FAKE_KEY)
        result = llm.generate_examiner_turn(CONTEXT, engine_preference="auto")
        self.assertEqual(post.call_count, 1)
        url = post.call_args.args[0]
        self.assertIn("generativelanguage.googleapis.com", url)
        self.assertNotIn(FAKE_KEY, url, "API key must not be placed in the URL")
        self.assertEqual(post.call_args.kwargs["params"], {"key": FAKE_KEY})
        self.assertEqual(result["engine_used"], "gemini")
        self.assertIn(MARKER, result["text"])

    def test_selected_anthropic_is_called_with_session_key_in_header(self):
        post = self._post_mock()
        llm.set_session_provider("anthropic", api_key=FAKE_KEY)
        result = llm.generate_examiner_turn(CONTEXT, engine_preference="auto")
        self.assertEqual(post.call_count, 1)
        url = post.call_args.args[0]
        self.assertIn("api.anthropic.com", url)
        self.assertEqual(post.call_args.kwargs["headers"]["x-api-key"], FAKE_KEY)
        self.assertEqual(result["engine_used"], "anthropic")
        self.assertIn(MARKER, result["text"])

    def test_only_the_selected_provider_is_contacted_even_when_others_are_keyed(self):
        post = self._post_mock()
        llm.set_session_provider("gemini", api_key=FAKE_KEY)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-env-openai-unused", "ANTHROPIC_API_KEY": "sk-env-anth-unused"}):
            result = llm.generate_examiner_turn(CONTEXT, engine_preference="auto")
        self.assertEqual(post.call_count, 1)
        self.assertIn("generativelanguage.googleapis.com", post.call_args.args[0])
        self.assertEqual(result["engine_used"], "gemini")

    def test_failing_selected_provider_falls_back_to_local_with_reason(self):
        def boom(url, **kwargs):
            raise RuntimeError(f"simulated outage for {FAKE_KEY}")

        post = self._post_mock(side_effect=boom)
        llm.set_session_provider("openai", api_key=FAKE_KEY)
        result = llm.generate_examiner_turn(CONTEXT, engine_preference="auto")
        self.assertEqual(post.call_count, 1)
        self.assertEqual(result["engine_used"], "smart_structural")
        self.assertEqual(result["fallback_reason"], "openai_fallback:RuntimeError")
        self.assertNotIn(FAKE_KEY, str(result), "exception text / key must never leak into the result")


if __name__ == "__main__":
    unittest.main(verbosity=2)
