"""API contract tests: one shape test + one error-case test per endpoint, plus teaching-contract checks.

Every test is self-contained: it creates its own vivas and never relies on alphabetical order or on
state left by another test. Runs against an isolated server (own SQLite under tests/artifacts,
.env not loaded, provider keys stripped, outbound network blocked by the launcher).

Run:  python -m unittest tests.test_api_contracts -v
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from harness import IsolatedServer  # noqa: E402

SERVER: IsolatedServer | None = None
SECRET = "sk-test-SECRET-DO-NOT-ECHO-123456"
SECRET_LIST = "sk-test-LIST-SECRET-98765432"
SECRET_SPACED = "sk-bad key SPACED-SECRET-1234"

SUBMISSION = (
    "def average(values):\n"
    "    total = 0\n"
    "    for v in values:\n"
    "        total += v\n"
    "    return total / len(values)\n"
)
WEAK_SUBMISSION = "def average(values):\n    return 0\n"
STRONG = ("The loop accumulates a running total in a variable, then divides the total by len(values) "
          "to return the arithmetic mean; an empty list would raise ZeroDivisionError.")
ANSWER = "The loop accumulates a running total, then divides by the number of values to get the mean."
WEAK = "I am not sure, maybe it adds numbers somehow."
WEAK_THRESHOLD = 70


def setUpModule() -> None:
    global SERVER
    SERVER = IsolatedServer("api-contracts").start()


def tearDownModule() -> None:
    if SERVER:
        SERVER.stop()
        leaks = SERVER.leaked_paths(SECRET) + SERVER.leaked_paths(SECRET_LIST) + SERVER.leaked_paths(SECRET_SPACED)
        if leaks:
            raise AssertionError(f"API key material written to disk/logs: {leaks}")


def _server() -> IsolatedServer:
    assert SERVER is not None, "server not started"
    return SERVER


def _req(method: str, path: str, body=None, headers=None, timeout: float = 60.0):
    return _server().request(method, path, body=body, headers=headers, timeout=timeout)


def _same_origin() -> dict[str, str]:
    return {"Origin": _server().base}


def _assignment_id() -> str:
    status, body = _req("GET", "/api/assignments")
    assert status == 200 and body.get("items"), "seeded assignments are required"
    return body["items"][0]["id"]


def _create_viva(submission: str = SUBMISSION, demo: bool = False) -> dict:
    status, body = _req("POST", "/api/vivas", {
        "assignment_id": _assignment_id(), "student_name": "Contract Tester",
        "submission_text": submission, "engine_preference": "smart_structural", "demo_mode": demo,
    })
    assert status == 201, (status, body)
    return body


def _get_viva(viva_id: str) -> dict:
    status, body = _req("GET", f"/api/vivas/{viva_id}")
    assert status == 200, (status, body)
    return body


def _send_turn(viva_id: str, message: str) -> tuple[dict, str]:
    """POST a turn, then block on its SSE stream until the server closes it (no sleeps)."""
    status, body = _req("POST", f"/api/vivas/{viva_id}/turns", {"message": message})
    assert status == 202, (status, body)
    s, ctype, text = _server().raw("GET", f"/api/vivas/{viva_id}/turns/{body['turn_id']}/events", timeout=180)
    assert s == 200 and "text/event-stream" in ctype, (s, ctype)
    return body, text


def _complete(viva_id: str) -> dict:
    status, body = _req("POST", f"/api/vivas/{viva_id}/complete", {"lecturer_note": ""})
    assert status == 200, (status, body)
    return body


def _weakest_fixture() -> str:
    """Create a weak-submission viva and assert it really has a criterion below the threshold."""
    viva = _create_viva(WEAK_SUBMISSION)["viva"]
    scores = viva["initial_rubric_scores"]
    assert any(int(v) < WEAK_THRESHOLD for v in scores.values()), (
        "fixture precondition failed: weak submission produced no criterion below 70", scores)
    return viva["id"]


def _student_texts(viva: dict) -> list[str]:
    return [m.get("text", "") for m in viva.get("messages", [])
            if m.get("role") == "student" and not m.get("blocked")]


class HealthAndStatus(unittest.TestCase):
    def test_health_shape(self):
        status, body = _req("GET", "/api/health")
        self.assertEqual(status, 200)
        for key in ("status", "app", "ai_engine", "active_provider", "tier", "available_engines", "mcp_ready"):
            self.assertIn(key, body)
        self.assertEqual(body["status"], "ok")

    def test_health_error_unknown_route_is_404(self):
        status, _ = _req("GET", "/api/does-not-exist")
        self.assertEqual(status, 404)

    def test_llm_status_shape_and_no_key_echo(self):
        status, body = _req("GET", "/api/llm/status")
        self.assertEqual(status, 200)
        self.assertIn("ai_engine", body)
        self.assertIn("available_engines", body)
        self.assertNotIn("api_key", str(body).lower())

    def test_llm_status_error_no_cloud_provider_without_keys(self):
        # Launcher strips provider keys; with none configured the status must not claim a cloud provider.
        status, body = _req("GET", "/api/llm/status")
        self.assertEqual(status, 200)
        self.assertNotIn(body.get("active_provider"), ("openai", "gemini", "anthropic"))


class AssignmentsAndDemo(unittest.TestCase):
    def test_assignments_shape(self):
        status, body = _req("GET", "/api/assignments")
        self.assertEqual(status, 200)
        self.assertIsInstance(body["items"], list)
        self.assertTrue(body["items"])
        self.assertIn("id", body["items"][0])
        self.assertIn("rubric", body["items"][0])

    def test_assignments_error_wrong_method(self):
        status, _ = _req("DELETE", "/api/assignments")
        self.assertIn(status, (404, 405))

    def test_demo_reset_shape(self):
        status, body = _req("POST", "/api/demo/reset")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertIn("removed_vivas", body)
        self.assertIn("assignments", body)

    def test_demo_reset_error_cross_origin_forbidden(self):
        status, body = _req("POST", "/api/demo/reset", headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertIn("detail", body)

    def test_demo_reset_preserves_real_non_demo_viva(self):
        real = _create_viva(demo=False)["viva"]["id"]
        status, _ = _req("POST", "/api/demo/reset")
        self.assertEqual(status, 200)
        _, listing = _req("GET", "/api/vivas")
        self.assertIn(real, [v["id"] for v in listing["items"]], "reset removed a real (non-demo) viva")


class VivaLifecycle(unittest.TestCase):
    def test_create_viva_shape(self):
        body = _create_viva()
        for key in ("id", "assignment", "opening_turn", "turn_id", "viva"):
            self.assertIn(key, body)
        self.assertEqual(body["assignment"]["id"], _assignment_id())
        self.assertIn("initial_rubric_scores", body["viva"])  # teaching contract, additive
        self.assertIn("micro_study_card", body["viva"])
        self.assertIn("learning_delta", body["viva"])

    def test_create_viva_error_unknown_assignment(self):
        status, body = _req("POST", "/api/vivas", {"assignment_id": "no-such-assignment",
                                                   "submission_text": SUBMISSION})
        self.assertIn(status, (400, 404))
        self.assertIn("detail", body)

    def test_list_vivas_shape(self):
        vid = _create_viva()["viva"]["id"]
        status, body = _req("GET", "/api/vivas")
        self.assertEqual(status, 200)
        self.assertIsInstance(body["items"], list)
        self.assertIn(vid, [v["id"] for v in body["items"]])

    def test_get_viva_shape(self):
        vid = _create_viva()["viva"]["id"]
        status, body = _req("GET", f"/api/vivas/{vid}")
        self.assertEqual(status, 200)
        self.assertIn("turns", body)
        self.assertIn("assignment", body)
        self.assertIn("rubric_scores", body)

    def test_get_viva_error_not_found(self):
        status, body = _req("GET", "/api/vivas/no-such-viva")
        self.assertEqual(status, 404)
        self.assertIn("detail", body)

    def test_create_turn_shape(self):
        vid = _create_viva()["viva"]["id"]
        status, body = _req("POST", f"/api/vivas/{vid}/turns", {"message": ANSWER})
        self.assertEqual(status, 202)
        for key in ("turn_id", "viva_id", "status", "mode", "turn", "viva"):
            self.assertIn(key, body)
        self.assertEqual(body["viva_id"], vid)

    def test_create_turn_error_unknown_viva(self):
        status, body = _req("POST", "/api/vivas/no-such-viva/turns", {"message": "hello"})
        self.assertEqual(status, 404)
        self.assertIn("detail", body)

    def test_turn_events_sse_shape(self):
        vid = _create_viva()["viva"]["id"]
        _, text = _send_turn(vid, ANSWER)
        self.assertIn("event: ", text)
        self.assertIn("data: ", text)

    def test_turn_events_error_wrong_viva(self):
        vid = _create_viva()["viva"]["id"]
        turn, _ = _send_turn(vid, ANSWER)
        status, _, _ = _server().raw("GET", f"/api/vivas/other-viva/turns/{turn['turn_id']}/events")
        self.assertEqual(status, 404)

    def test_complete_viva_shape_includes_dossier(self):
        vid = _create_viva()["viva"]["id"]
        body = _complete(vid)
        self.assertIn("dossier", body)
        self.assertIn("learning_delta", body["viva"])

    def test_complete_viva_error_not_found(self):
        status, body = _req("POST", "/api/vivas/no-such-viva/complete", {"lecturer_note": ""})
        self.assertEqual(status, 404)
        self.assertIn("detail", body)


class LecturerConsole(unittest.TestCase):
    def test_reviews_shape(self):
        status, body = _req("GET", "/api/lecturer/reviews")
        self.assertEqual(status, 200)
        self.assertIsInstance(body["items"], list)

    def test_review_detail_error_not_found(self):
        status, body = _req("GET", "/api/lecturer/reviews/no-such-review")
        self.assertEqual(status, 404)
        self.assertIn("detail", body)

    def test_resume_review_error_not_found(self):
        status, body = _req("POST", "/api/lecturer/reviews/no-such-review/resume", {"guidance": "ok"})
        self.assertEqual(status, 404)
        self.assertIn("detail", body)

    def test_create_assignment_shape(self):
        status, body = _req("POST", "/api/lecturer/assignments", {
            "course_code": "CS-TEST", "course_title": "Contract", "title": "Contract Assignment",
            "type": "code", "language": "python", "description": "d",
            "rubric": [{"id": "R1", "name": "Correctness", "weight": 50, "criteria": "Correct loop"}],
            "lecture_notes": [{"id": "N1", "label": "Loops", "text": "A loop accumulates values."}],
            "sample_submission": "", "author_name": "Contract",
        })
        self.assertEqual(status, 201)
        self.assertIn("id", body)
        self.assertIn("rubric", body)

    def test_create_assignment_error_validation(self):
        status, body = _req("POST", "/api/lecturer/assignments", {"course_code": "X", "title": ""})
        self.assertEqual(status, 422)
        self.assertIn("detail", body)

    def test_analytics_shape_real_only(self):
        status, body = _req("GET", "/api/lecturer/analytics?synthetic=false")
        self.assertEqual(status, 200)
        for key in ("cohort_size", "synthetic_available", "synthetic_enabled", "criteria",
                    "top_struggling_criteria", "hitl_pause_reasons", "guardrail_blocks", "recommended_focus"):
            self.assertIn(key, body)
        self.assertFalse(body["synthetic_enabled"])
        for c in body["criteria"]:
            for key in ("criterion_id", "criterion_name", "average_score", "student_count"):
                self.assertIn(key, c)

    def test_analytics_error_synthetic_not_mixed_into_real_counts(self):
        _, real = _req("GET", "/api/lecturer/analytics?synthetic=false")
        status, body = _req("GET", "/api/lecturer/analytics?synthetic=true")
        self.assertEqual(status, 200)
        self.assertEqual(body.get("cohort_size"), real.get("cohort_size"))


class BlackboardMcpBridge(unittest.TestCase):
    def test_status_shape(self):
        status, body = _req("GET", "/api/mcp/blackboard/status")
        self.assertEqual(status, 200)
        self.assertIsInstance(body, dict)

    def test_courses_shape(self):
        status, body = _req("POST", "/api/mcp/blackboard/courses", {"source": "sandbox", "institution": "sheffield"})
        self.assertEqual(status, 200)
        self.assertIsInstance(body, dict)

    def test_courses_error_unknown_institution(self):
        status, body = _req("POST", "/api/mcp/blackboard/courses", {"source": "sandbox", "institution": "nowhere-uni"})
        self.assertIn(status, (200, 400, 422))
        if status == 200:
            self.assertNotIn("bearer", str(body).lower())

    def test_extract_shape(self):
        status, body = _req("POST", "/api/mcp/blackboard/extract", {
            "raw_content": "<html><body><h1>Lab</h1><p>Notes</p></body></html>", "filename": "lab.html",
            "source": "sandbox", "institution": "sheffield"})
        self.assertIn(status, (200, 201))
        self.assertIsInstance(body, dict)

    def test_extract_error_unsupported_extension(self):
        status, body = _req("POST", "/api/mcp/blackboard/extract", {
            "raw_content": "x", "filename": "evil.exe", "source": "sandbox", "institution": "sheffield"})
        self.assertIn(status, (400, 415, 422))

    def test_sync_shape(self):
        status, body = _req("POST", "/api/mcp/blackboard/sync", {"source": "sandbox", "institution": "sheffield"})
        self.assertIn(status, (200, 201))
        self.assertIsInstance(body, dict)

    def test_sync_error_bad_payload(self):
        status, _ = _req("POST", "/api/mcp/blackboard/sync", {"source": 12345})
        self.assertIn(status, (400, 422))


class TelemetryAndEvals(unittest.TestCase):
    def test_telemetry_shape(self):
        status, body = _req("GET", "/api/telemetry")
        self.assertEqual(status, 200)
        self.assertIsInstance(body, dict)

    def test_telemetry_error_wrong_method(self):
        status, _ = _req("POST", "/api/telemetry", {})
        self.assertIn(status, (404, 405))

    def test_evals_run_8_of_8(self):
        status, body = _req("POST", "/api/evals/run", timeout=180)
        self.assertEqual(status, 200)
        self.assertEqual(body.get("total"), 8, body)
        self.assertEqual(body.get("passed"), 8, body)
        cases = body.get("cases") or body.get("results") or []
        self.assertEqual(len(cases), 8, "eval response must list the 8 cases (key 'cases' or 'results')")

    def test_evals_error_wrong_method(self):
        status, _ = _req("GET", "/api/evals/run")
        self.assertIn(status, (404, 405))


class TeachingRedefendAndLlmConfig(unittest.TestCase):
    """TEACHING_SPEC contract: redefend, learning_delta, llm/configure. Known-weak fixtures must return 200."""

    def test_redefend_without_answer_persists_baseline_and_returns_card(self):
        vid = _complete(_weakest_fixture())["viva"]["id"]
        before = _get_viva(vid)
        status, body = _req("POST", f"/api/vivas/{vid}/redefend", {})
        self.assertEqual(status, 200, body)
        for key in ("viva", "micro_study_card", "learning_delta"):
            self.assertIn(key, body)
        card = body["micro_study_card"]
        self.assertIsNotNone(card, "weak fixture must produce a study card")
        for key in ("criterion_id", "criterion_name", "before_score", "summary",
                    "focus_lines", "lecture_notes", "question"):
            self.assertIn(key, card)
        self.assertNotIn("answer_key", str(card).lower())
        # No answer => nothing scored: rubric scores unchanged and every delta row is zero.
        after = _get_viva(vid)
        self.assertEqual(after["rubric_scores"], before["rubric_scores"])
        for row in body["learning_delta"]:
            self.assertEqual(row["after"], row["before"])
            self.assertEqual(row["delta"], 0)
        # Baseline persisted once: repeat visit returns identical snapshot and card.
        _, again = _req("POST", f"/api/vivas/{vid}/redefend", {})
        self.assertEqual(again["viva"]["initial_rubric_scores"], body["viva"]["initial_rubric_scores"])
        self.assertEqual(again["micro_study_card"], card)

    def test_redefend_error_unknown_viva(self):
        status, body = _req("POST", "/api/vivas/no-such-viva/redefend", {})
        self.assertEqual(status, 404)
        self.assertIn("detail", body)

    def test_redefend_with_answer_returns_turn_and_delta_arithmetic(self):
        vid = _complete(_weakest_fixture())["viva"]["id"]
        before_answer = _get_viva(vid)
        status, body = _req("POST", f"/api/vivas/{vid}/redefend", {"answer": STRONG})
        self.assertEqual(status, 200, body)
        for key in ("viva", "micro_study_card", "learning_delta", "turn"):
            self.assertIn(key, body)
        self.assertTrue(body["learning_delta"], "a scored focused answer must produce a learning_delta row")
        after = _get_viva(vid)
        target_ids = set()
        for row in body["learning_delta"]:
            for key in ("criterion_id", "criterion_name", "before", "after", "delta",
                        "before_evidence", "after_evidence"):
                self.assertIn(key, row)
            target_ids.add(row["criterion_id"])
            # Numeric delta is percentage POINTS: exact arithmetic, baseline preserved, after = actual score.
            self.assertEqual(row["delta"], row["after"] - row["before"])
            self.assertEqual(row["before"], before_answer["initial_rubric_scores"][row["criterion_id"]])
            self.assertEqual(row["after"], after["rubric_scores"][row["criterion_id"]])
            student_texts = _student_texts(after)
            for ev in row["before_evidence"] + row["after_evidence"]:
                self.assertTrue(any(ev["quote"] in t for t in student_texts),
                                f"evidence quote is not an exact student message: {ev['quote']!r}")
                self.assertIsInstance(ev["turn_number"], int)
        # Targeted-only: scores of criteria other than the redefended target do not change.
        for cid, score in before_answer["rubric_scores"].items():
            if cid not in target_ids:
                self.assertEqual(after["rubric_scores"][cid], score, f"non-target criterion {cid} changed")

    def test_redefend_error_empty_answer_not_scored(self):
        vid = _complete(_weakest_fixture())["viva"]["id"]
        before = _get_viva(vid)
        status, body = _req("POST", f"/api/vivas/{vid}/redefend", {"answer": "   "})
        self.assertEqual(status, 400, body)
        self.assertIn("detail", body)
        self.assertEqual(_get_viva(vid)["rubric_scores"], before["rubric_scores"])

    def test_redefend_error_paused_hitl_is_rejected(self):
        vid = _create_viva(WEAK_SUBMISSION)["viva"]["id"]
        for _ in range(3):
            _send_turn(vid, WEAK)
        self.assertEqual(_get_viva(vid)["status"], "paused", "three weak answers must pause for HITL")
        status, body = _req("POST", f"/api/vivas/{vid}/redefend", {"answer": STRONG})
        self.assertEqual(status, 400, body)
        self.assertIn("paused", body.get("detail", "").lower())

    def test_redefend_error_no_weak_criterion_is_explicit(self):
        # Decide the expectation from the fixture's own scores, then assert the exact outcome for that branch.
        viva = _create_viva(SUBMISSION, demo=False)["viva"]
        vid = viva["id"]
        has_weak = any(int(v) < WEAK_THRESHOLD for v in viva["initial_rubric_scores"].values())
        _complete(vid)
        status, body = _req("POST", f"/api/vivas/{vid}/redefend", {})
        if has_weak:
            self.assertEqual(status, 200, body)
        else:
            self.assertEqual(status, 400, body)
            self.assertIn("detail", body)
            self.assertNotIn("micro_study_card", body)

    def test_llm_configure_smart_structural_shape(self):
        status, body = _req("POST", "/api/llm/configure", {"provider": "smart_structural"}, headers=_same_origin())
        self.assertEqual(status, 200, body)
        self.assertIn("active_provider", body)
        self.assertEqual(body["selected_provider"], "smart_structural")

    def test_llm_configure_cloud_key_never_echoed_and_fails_offline(self):
        status, body = _req("POST", "/api/llm/configure", {"provider": "openai", "api_key": SECRET},
                            headers=_same_origin())
        self.assertIn(status, (200, 400, 422, 502, 503))
        self.assertNotIn(SECRET, str(body))
        _, health = _req("GET", "/api/health")
        _, llm = _req("GET", "/api/llm/status")
        self.assertNotIn(SECRET, str(health))
        self.assertNotIn(SECRET, str(llm))
        # Reset the session selection so later tests stay local.
        _req("POST", "/api/llm/configure", {"provider": "smart_structural"}, headers=_same_origin())

    def test_llm_configure_error_invalid_types_not_reflected(self):
        status, body = _req("POST", "/api/llm/configure", {"provider": "openai", "api_key": [SECRET_LIST]},
                            headers=_same_origin())
        self.assertEqual(status, 400)
        self.assertIn("detail", body)
        self.assertNotIn(SECRET_LIST, str(body))

    def test_llm_configure_error_malformed_key_not_reflected(self):
        status, body = _req("POST", "/api/llm/configure", {"provider": "openai", "api_key": SECRET_SPACED},
                            headers=_same_origin())
        self.assertEqual(status, 400)
        self.assertNotIn("SPACED-SECRET", str(body))

    def test_llm_configure_error_unknown_provider(self):
        status, body = _req("POST", "/api/llm/configure", {"provider": "nope"}, headers=_same_origin())
        self.assertEqual(status, 400)
        self.assertIn("detail", body)

    def test_llm_configure_error_cross_origin_forbidden(self):
        status, body = _req("POST", "/api/llm/configure", {"provider": "smart_structural"},
                            headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertIn("detail", body)

    def test_llm_configure_reflected_in_health_and_status(self):
        _req("POST", "/api/llm/configure", {"provider": "smart_structural"}, headers=_same_origin())
        _, health = _req("GET", "/api/health")
        _, status = _req("GET", "/api/llm/status")
        self.assertEqual(health.get("active_provider"), "smart_structural")
        self.assertIn("selected_provider", status)


class StaticIndex(unittest.TestCase):
    def test_root_serves_html_without_external_requests(self):
        status, ctype, text = _server().raw("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        external = re.findall(r'(?:src|href)\s*=\s*["\'](https?:|//)', text, flags=re.IGNORECASE)
        self.assertEqual(external, [], "index.html must not reference external hosts")

    def test_root_error_unknown_static_asset(self):
        status, _, _ = _server().raw("GET", "/web/does-not-exist.js")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
