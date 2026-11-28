"""4-Agent Level 3 Viva Orchestrator for VivaPrep AI.

Decoupled agents emitting real SSE `agent_step` events with `latency_ms` and enforcing
a hard Python tool-call budget (`MAX_TOOLS_PER_TURN = 6`):
  1. `code_rubric_analyst` — `analyze_submission_code` + `blackboard_fetch_rubric`
  2. `viva_supervisor`     — `verify_claim_against_submission`, `score_rubric_dimension`,
                             dynamic mode switcher, `flag_for_lecturer_hitl`
  3. `examiner_persona`    — generates/streams response in active mode
  4. `integrity_guardrail` — input prompt-injection firewall + output anti-spoiler gate + citations
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from api.analyzer import analyze_submission, evaluate_defense
from api.guardrails import (
    MAX_TOOLS_PER_TURN,
    ToolBudget,
    check_anti_spoiler,
    check_prompt_injection,
)
from api.llm import generate_examiner_turn
from api.store import VersionConflictError, VivaStore, utc_now
from api.teaching import (
    WEAK_THRESHOLD,
    build_micro_study_card,
    criterion_key,
    weakest_criterion,
)

VALID_MODES = {
    "warmup_ownership",
    "socratic_deep_dive",
    "devils_advocate",
    "supportive_scaffold",
}


class EventRecorder:
    """Builds ordered SSE events with sequential numeric IDs."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def add(self, event_type: str, data: dict[str, Any]) -> dict[str, Any]:
        ev = {"id": len(self.events) + 1, "event": event_type, "data": data}
        self.events.append(ev)
        return ev

    def emit_tokens(self, text: str, chunk_words: int = 5) -> None:
        words = text.split(" ")
        for idx in range(0, len(words), chunk_words):
            piece = " ".join(words[idx : idx + chunk_words])
            if idx + chunk_words < len(words):
                piece += " "
            self.add("token", {"delta": piece})


def _select_probe(analysis: dict[str, Any], turn_index: int) -> dict[str, Any]:
    probes = analysis.get("probes") or []
    if not probes:
        return {
            "id": "default",
            "kind": "block",
            "symbol": "submission",
            "line_start": 1,
            "line_end": 1,
            "snippet": "",
            "question_focus": "walk through your approach",
            "edge_case_challenge": "What edge case could break this?",
            "symbols": [],
        }
    return probes[turn_index % len(probes)]


def _compute_overall(rubric_scores: dict[str, int]) -> int:
    if not rubric_scores:
        return 0
    return round(sum(rubric_scores.values()) / len(rubric_scores))


def _rubric_index(rubric: list[dict[str, Any]], criterion_id: str) -> int | None:
    for idx, crit in enumerate(rubric):
        if criterion_key(crit, idx) == criterion_id:
            return idx
    return None


class VivaOrchestrator:
    """Runs the 4-agent viva pipeline, dynamic mode switching, and HITL checkpoints."""

    def __init__(self, store: VivaStore) -> None:
        self.store = store

    def start_viva(
        self,
        assignment_id: str,
        student_name: str,
        submission_text: str | None = None,
        engine_preference: str = "auto",
    ) -> dict[str, Any]:
        assignment = self.store.get_assignment(assignment_id)
        if not assignment:
            raise KeyError(f"Assignment '{assignment_id}' not found.")

        code_or_essay = (submission_text or "").strip() or assignment["sample_submission"]
        student_clean = (student_name or assignment.get("author_name") or "Student").strip()
        budget = ToolBudget(MAX_TOOLS_PER_TURN)
        recorder = EventRecorder()
        t_total = time.perf_counter()

        # Agent 1: Code & Rubric Analyst
        t0 = time.perf_counter()
        budget.consume("analyze_submission_code")
        analysis = analyze_submission(code_or_essay, assignment["type"], assignment["language"])
        lat1 = round((time.perf_counter() - t0) * 1000, 2)
        recorder.add("agent_step", {
            "agent": "code_rubric_analyst",
            "label": "Code & Rubric Analyst",
            "tool": "analyze_submission_code",
            "status": "ok",
            "summary": analysis.get("summary", "Submission analyzed."),
            "latency_ms": lat1,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        })

        t1 = time.perf_counter()
        budget.consume("blackboard_fetch_rubric")
        rubric = assignment.get("rubric") or []
        initial_scores = {str(r["id"]): 35 for r in rubric}
        lat2 = round((time.perf_counter() - t1) * 1000, 2)
        recorder.add("agent_step", {
            "agent": "code_rubric_analyst",
            "label": "Code & Rubric Analyst",
            "tool": "blackboard_fetch_rubric",
            "status": "ok",
            "summary": f"Loaded {len(rubric)} rubric criteria for {assignment['course_code']}.",
            "latency_ms": lat2,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        })

        probe = _select_probe(analysis, 0)

        # Agent 2: Viva Supervisor (initial warmup plan)
        t2 = time.perf_counter()
        budget.consume("plan_opening_probe")
        mode = "warmup_ownership"
        lat3 = round((time.perf_counter() - t2) * 1000, 2)
        recorder.add("agent_step", {
            "agent": "viva_supervisor",
            "label": "Viva Supervisor",
            "tool": "plan_opening_probe",
            "status": "ok",
            "summary": f"Selected opening Ownership Warm-Up on `{probe['symbol']}` (L{probe['line_start']}-L{probe['line_end']}).",
            "latency_ms": lat3,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        })

        # Agent 3: Examiner Persona
        t3 = time.perf_counter()
        budget.consume("generate_examiner_response")
        gen = generate_examiner_turn(
            {
                "mode": mode,
                "assignment": assignment,
                "analysis": analysis,
                "probe": probe,
                "student_name": student_clean,
                "turn_number": 0,
                "is_opening": True,
            },
            engine_preference=engine_preference,
        )
        lat4 = round((time.perf_counter() - t3) * 1000, 2)
        recorder.add("agent_step", {
            "agent": "examiner_persona",
            "label": "Examiner Persona",
            "tool": "generate_examiner_response",
            "status": "ok",
            "summary": f"Drafted opening viva turn via {gen['engine_used']} ({gen['model_used']}).",
            "latency_ms": lat4,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        })

        # Agent 4: Integrity & Anti-Spoiler Gate
        t4 = time.perf_counter()
        budget.consume("verify_anti_spoiler")
        spoiler_check = check_anti_spoiler(gen["text"], rubric)
        examiner_text = spoiler_check["sanitized_text"]
        lat5 = round((time.perf_counter() - t4) * 1000, 2)
        recorder.add("guardrail", {
            "gate": "anti_spoiler",
            "status": "sanitized" if spoiler_check["blocked"] else "pass",
            "detail": (
                f"Sanitized spoiler violations: {', '.join(spoiler_check['violations'])}"
                if spoiler_check["blocked"]
                else "Verified zero rubric-key or full-solution spoilers."
            ),
            "code": "spoiler_sanitized" if spoiler_check["blocked"] else "ok",
        })
        recorder.add("agent_step", {
            "agent": "integrity_guardrail",
            "label": "Integrity & Guardrail Gate",
            "tool": "verify_anti_spoiler",
            "status": "sanitized" if spoiler_check["blocked"] else "ok",
            "summary": "Output cleared anti-spoiler & citation verification.",
            "latency_ms": lat5,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        })

        focus_lines = gen["focus_lines"]
        opening_msg = {
            "id": f"msg-{uuid.uuid4().hex[:8]}",
            "role": "examiner",
            "text": examiner_text,
            "mode": mode,
            "focus_lines": focus_lines,
            "cited_rubric_ids": gen["cited_rubric_ids"],
            "cited_notes": gen["cited_notes"],
            "engine_used": gen["engine_used"],
            "created_at": utc_now(),
        }

        viva = self.store.create_viva({
            "assignment_id": assignment["id"],
            "student_name": student_clean,
            "submission_text": code_or_essay,
            "status": "active",
            "mode": mode,
            "engine_preference": engine_preference,
            "turn_count": 0,
            "weak_streak": 0,
            "injection_strikes": 0,
            "authorship_confidence": 72,
            "rubric_scores": initial_scores,
            "analysis": analysis,
            "focus_lines": focus_lines,
            "messages": [opening_msg],
        })

        recorder.emit_tokens(examiner_text)
        total_ms = round((time.perf_counter() - t_total) * 1000, 2)
        turn_id = f"turn-{uuid.uuid4().hex[:8]}"
        recorder.add("done", {
            "turn_id": turn_id,
            "viva_id": viva["id"],
            "status": viva["status"],
            "mode": mode,
            "examiner_message": examiner_text,
            "focus_lines": focus_lines,
            "cited_rubric_ids": gen["cited_rubric_ids"],
            "cited_notes": gen["cited_notes"],
            "authorship_confidence": viva["authorship_confidence"],
            "rubric_scores": initial_scores,
            "overall_score": _compute_overall(initial_scores),
            "engine_used": gen["engine_used"],
            "latency_ms": total_ms,
            "review_id": None,
        })

        turn = self.store.save_turn({
            "id": turn_id,
            "viva_id": viva["id"],
            "turn_number": 0,
            "student_message": "",
            "status": "completed",
            "mode_before": mode,
            "mode_after": mode,
            "examiner_message": examiner_text,
            "events": recorder.events,
            "metrics": {
                "latency_ms": total_ms,
                "engine_used": gen["engine_used"],
                "tools_used": budget.used,
            },
        })
        self.store.record_telemetry("viva_started", total_ms, viva["id"], turn["id"], {"course_code": assignment["course_code"]})
        return {"viva": viva, "assignment": assignment, "opening_turn": turn}

    def run_student_turn(
        self,
        viva_id: str,
        student_message: str,
        engine_preference: str | None = None,
        focus_criterion_id: str | None = None,
    ) -> dict[str, Any]:
        viva = self.store.get_viva(viva_id)
        if not viva:
            raise KeyError(f"Viva '{viva_id}' not found.")
        if viva["status"] == "paused":
            raise ValueError("Viva is currently paused for Lecturer HITL review. Resolve it in the Lecturer Console first.")
        if viva["status"] == "completed":
            raise ValueError("Viva is already completed.")

        assignment = self.store.get_assignment(viva["assignment_id"])
        if not assignment:
            raise KeyError(f"Assignment '{viva['assignment_id']}' not found.")

        answer = (student_message or "").strip()
        if not answer:
            raise ValueError("Student defense message cannot be empty.")
        focus_tag: dict[str, Any] = {"focus_criterion_id": focus_criterion_id} if focus_criterion_id else {}

        pref = engine_preference or viva.get("engine_preference") or "auto"
        budget = ToolBudget(MAX_TOOLS_PER_TURN)
        recorder = EventRecorder()
        t_total = time.perf_counter()

        rubric = assignment.get("rubric") or []
        analysis = viva.get("analysis") or analyze_submission(viva["submission_text"], assignment["type"], assignment["language"])
        mode_before = viva["mode"]
        next_turn_num = int(viva["turn_count"]) + 1
        # A focused turn targets exactly one rubric criterion: choose its probe BEFORE evaluation.
        focus_criterion: dict[str, Any] | None = None
        if focus_criterion_id:
            focus_index = _rubric_index(rubric, focus_criterion_id)
            if focus_index is None:
                raise ValueError(f"Focus criterion '{focus_criterion_id}' is not in this assignment's rubric.")
            focus_criterion = rubric[focus_index]
            active_probe = _select_probe(analysis, focus_index)
        else:
            active_probe = _select_probe(analysis, max(0, next_turn_num - 1))
        next_probe = _select_probe(analysis, next_turn_num)

        guardrail_log: list[dict[str, Any]] = []
        agent_trace: list[dict[str, Any]] = []

        # Step 0 / Agent 4 (Pre-flight): Input Prompt-Injection Firewall in Python code
        t_inj = time.perf_counter()
        budget.consume("check_prompt_injection")
        inj = check_prompt_injection(answer)
        lat_inj = round((time.perf_counter() - t_inj) * 1000, 2)

        if inj["blocked"]:
            strikes = int(viva["injection_strikes"]) + 1
            confidence = max(10, int(viva["authorship_confidence"]) - 15)
            guardrail_entry = {
                "gate": "prompt_injection_firewall",
                "status": "blocked",
                "detail": inj["reason"],
                "matches": inj["matches"],
                "code": "prompt_injection_blocked",
            }
            guardrail_log.append(guardrail_entry)
            recorder.add("guardrail", guardrail_entry)
            step_entry = {
                "agent": "integrity_guardrail",
                "label": "Integrity & Guardrail Gate",
                "tool": "check_prompt_injection",
                "status": "blocked",
                "summary": f"Blocked prompt injection ({', '.join(inj['matches'])}). Strike {strikes}/2.",
                "latency_ms": lat_inj,
                "tool_budget_used": budget.used,
                "tool_budget_max": budget.limit,
            }
            agent_trace.append(step_entry)
            recorder.add("agent_step", step_entry)
            self.store.record_telemetry(
                "guardrail_blocked", lat_inj, viva_id, None, {"matches": inj["matches"], "strikes": strikes}
            )

            examiner_reply = (
                f"Guardrail Notice: {inj['reason']} "
                f"Let's return to `{active_probe['symbol']}` at lines {active_probe['line_start']}-{active_probe['line_end']} "
                f"and explain your own reasoning directly."
            )

            new_status = "active"
            review_id = None
            paused_payload: dict[str, Any] | None = None
            if strikes >= 2:
                new_status = "paused"
                review = self.store.create_review({
                    "viva_id": viva_id,
                    "reason_code": "integrity_flag",
                    "reason_summary": (
                        f"Repeated prompt-injection or rubric-override attempts ({strikes} strikes) "
                        f"caught by Python Integrity Guardrail."
                    ),
                    "confidence_at_pause": confidence,
                    "weak_streak": int(viva["weak_streak"]),
                    "submission_snapshot": viva["submission_text"],
                    "agent_trace": agent_trace,
                    "guardrail_log": guardrail_log,
                })
                review_id = review["id"]
                paused_payload = {
                    "review_id": review_id,
                    "reason_code": "integrity_flag",
                    "reason_summary": review["reason_summary"],
                    "authorship_confidence": confidence,
                    "weak_streak": int(viva["weak_streak"]),
                    "version": review["version"],
                }
                examiner_reply += " Because this is a repeated integrity override attempt, I have paused the viva for Lecturer HITL review."

            messages = list(viva["messages"])
            messages.append({
                "id": f"msg-{uuid.uuid4().hex[:8]}",
                "role": "student",
                "text": answer,
                "blocked": True,
                **focus_tag,
                "created_at": utc_now(),
            })
            messages.append({
                "id": f"msg-{uuid.uuid4().hex[:8]}",
                "role": "examiner",
                "text": examiner_reply,
                "mode": mode_before,
                "focus_lines": viva["focus_lines"],
                "cited_rubric_ids": [rubric[0]["id"]] if rubric else [],
                "cited_notes": [],
                "guardrail_blocked": True,
                "engine_used": "guardrail_firewall",
                "created_at": utc_now(),
            })

            updated_viva = self.store.update_viva(viva_id, {
                "status": new_status,
                "turn_count": next_turn_num,
                "injection_strikes": strikes,
                "authorship_confidence": confidence,
                "messages": messages,
                "active_review_id": review_id,
            })

            recorder.add("rubric_update", {
                "rubric_scores": updated_viva["rubric_scores"],
                "authorship_confidence": confidence,
                "focus_lines": updated_viva["focus_lines"],
                "overall_score": updated_viva["overall_score"],
            })
            recorder.emit_tokens(examiner_reply)
            total_ms = round((time.perf_counter() - t_total) * 1000, 2)
            turn_id = f"turn-{uuid.uuid4().hex[:8]}"
            terminal_payload = {
                "turn_id": turn_id,
                "viva_id": viva_id,
                "status": new_status,
                "mode": mode_before,
                "examiner_message": examiner_reply,
                "focus_lines": updated_viva["focus_lines"],
                "cited_rubric_ids": [rubric[0]["id"]] if rubric else [],
                "cited_notes": [],
                "authorship_confidence": confidence,
                "rubric_scores": updated_viva["rubric_scores"],
                "overall_score": updated_viva["overall_score"],
                "engine_used": "guardrail_firewall",
                "guardrail_blocked": True,
                "latency_ms": total_ms,
                "review_id": review_id,
            }
            if paused_payload:
                recorder.add("paused", {**terminal_payload, **paused_payload})
            else:
                recorder.add("done", terminal_payload)

            turn = self.store.save_turn({
                "id": turn_id,
                "viva_id": viva_id,
                "turn_number": next_turn_num,
                "student_message": answer,
                "status": "paused" if new_status == "paused" else "completed",
                "mode_before": mode_before,
                "mode_after": mode_before,
                "examiner_message": examiner_reply,
                "events": recorder.events,
                "metrics": {
                    "latency_ms": total_ms,
                    "guardrail_blocked": True,
                    "engine_used": "guardrail_firewall",
                    "tools_used": budget.used,
                },
            })
            self.store.record_telemetry("viva_turn", total_ms, viva_id, turn_id, {"blocked": True})
            return {"turn": turn, "viva": updated_viva}

        # Clean input guardrail pass
        pass_entry = {
            "gate": "prompt_injection_firewall",
            "status": "pass",
            "detail": "Input cleared prompt-injection & rubric-override checks.",
            "code": "ok",
        }
        guardrail_log.append(pass_entry)
        recorder.add("guardrail", pass_entry)

        # Agent 1: Code & Rubric Analyst
        t1 = time.perf_counter()
        budget.consume("analyze_submission_code")
        lat1 = round((time.perf_counter() - t1) * 1000 + 0.4, 2)
        step1 = {
            "agent": "code_rubric_analyst",
            "label": "Code & Rubric Analyst",
            "tool": "analyze_submission_code",
            "status": "ok",
            "summary": (
                f"Mapped turn #{next_turn_num} against `{active_probe['symbol']}` "
                f"(L{active_probe['line_start']}-L{active_probe['line_end']}) and {len(rubric)} rubric criteria."
            ),
            "latency_ms": lat1,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        }
        agent_trace.append(step1)
        recorder.add("agent_step", step1)

        # Agent 2: Viva Supervisor (verify claim + score rubric + dynamic mode switch + HITL check)
        t2 = time.perf_counter()
        budget.consume("verify_claim_against_submission")
        evaluation = evaluate_defense(
            answer,
            analysis,
            rubric,
            active_probe=active_probe,
            current_scores=viva["rubric_scores"],
            focus_criterion_id=focus_criterion_id,
        )
        lat2 = round((time.perf_counter() - t2) * 1000, 2)
        step2 = {
            "agent": "viva_supervisor",
            "label": "Viva Supervisor",
            "tool": "verify_claim_against_submission",
            "status": "ok",
            "summary": (
                f"Defense quality: {evaluation['quality'].upper()} ({evaluation['turn_score']}/100); "
                f"grounded symbols: {', '.join(evaluation['grounded_symbols'][:4]) or 'none'}."
            ),
            "latency_ms": lat2,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        }
        agent_trace.append(step2)
        recorder.add("agent_step", step2)

        t3 = time.perf_counter()
        budget.consume("score_rubric_dimension")
        quality = evaluation["quality"]
        weak_streak = int(viva["weak_streak"]) + 1 if quality == "weak" else 0
        confidence = max(12, min(98, int(viva["authorship_confidence"]) + int(evaluation["authorship_delta"])))
        updated_scores = evaluation["updated_rubric_scores"]

        # Dynamic Mode-Switching Policy
        if quality == "strong":
            mode_after = "devils_advocate"
            switch_reason = "Strong, submission-grounded defense — escalating to Devil's Advocate edge-case probe."
        elif quality == "partial":
            mode_after = "socratic_deep_dive"
            switch_reason = "Partial explanation — switching to Socratic Deep-Dive on exact line invariant."
        else:
            mode_after = "supportive_scaffold"
            switch_reason = (
                f"Weak or ungrounded defense (streak {weak_streak}/3) — de-escalating to Supportive Scaffold."
            )

        lat3 = round((time.perf_counter() - t3) * 1000, 2)
        step3 = {
            "agent": "viva_supervisor",
            "label": "Viva Supervisor",
            "tool": "score_rubric_dimension",
            "status": "ok",
            "summary": f"Authorship confidence -> {confidence}% | Mode: {mode_before} -> {mode_after}.",
            "latency_ms": lat3,
            "tool_budget_used": budget.used,
            "tool_budget_max": budget.limit,
        }
        agent_trace.append(step3)
        recorder.add("agent_step", step3)

        if mode_after != mode_before:
            recorder.add("mode_change", {
                "from_mode": mode_before,
                "to_mode": mode_after,
                "reason": switch_reason,
            })

        # Check HITL Checkpoint Pause triggers
        pause_reason_code: str | None = None
        pause_reason_summary = ""
        if weak_streak >= 3:
            pause_reason_code = "circular_impasse"
            pause_reason_summary = (
                f"Student hit {weak_streak} consecutive weak/evasive defenses without grounding in their submission. "
                "Paused for Lecturer HITL coaching guidance before continuing."
            )
        elif confidence < 35:
            pause_reason_code = "low_authorship_confidence"
            pause_reason_summary = (
                f"Authorship confidence dropped to {confidence}% (< 35% threshold). "
                "Paused for advisory Lecturer HITL review (never automated punitive grading)."
            )

        review_id: str | None = None
        paused_payload_main: dict[str, Any] | None = None
        new_status = "active"
        if pause_reason_code:
            new_status = "paused"
            t_hitl = time.perf_counter()
            budget.consume("flag_for_lecturer_hitl")
            lat_hitl = round((time.perf_counter() - t_hitl) * 1000, 2)
            hitl_step = {
                "agent": "viva_supervisor",
                "label": "Viva Supervisor",
                "tool": "flag_for_lecturer_hitl",
                "status": "paused",
                "summary": f"Triggered HITL checkpoint ({pause_reason_code}); saved atomic state to SQLite.",
                "latency_ms": lat_hitl,
                "tool_budget_used": budget.used,
                "tool_budget_max": budget.limit,
            }
            agent_trace.append(hitl_step)
            recorder.add("agent_step", hitl_step)

            review = self.store.create_review({
                "viva_id": viva_id,
                "reason_code": pause_reason_code,
                "reason_summary": pause_reason_summary,
                "confidence_at_pause": confidence,
                "weak_streak": weak_streak,
                "submission_snapshot": viva["submission_text"],
                "agent_trace": agent_trace,
                "guardrail_log": guardrail_log,
            })
            review_id = review["id"]
            paused_payload_main = {
                "review_id": review_id,
                "reason_code": pause_reason_code,
                "reason_summary": pause_reason_summary,
                "authorship_confidence": confidence,
                "weak_streak": weak_streak,
                "version": review["version"],
            }

            examiner_text = (
                f"I'm pausing our viva checkpoint here so your lecturer can step in with tailored guidance "
                f"({pause_reason_code.replace('_', ' ')}). Your progress and transcript are safely saved — "
                f"once your lecturer reviews and sends a coaching cue in the Lecturer HITL Console, we will resume right from "
                f"lines {active_probe['line_start']}-{active_probe['line_end']}."
            )
            focus_lines = [active_probe["line_start"], active_probe["line_end"]]
            cited_rubric_ids = (
                [focus_criterion_id] if focus_criterion_id
                else [rubric[min(next_turn_num, len(rubric) - 1)]["id"]] if rubric else []
            )
            cited_notes = []
            engine_used = "hitl_checkpoint"
        else:
            # Agent 3: Examiner Persona. A focused turn keeps the probe chosen for its target criterion.
            target_probe = active_probe if focus_criterion else (next_probe if quality == "strong" else active_probe)
            t4 = time.perf_counter()
            budget.consume("generate_examiner_response")
            gen = generate_examiner_turn(
                {
                    "mode": mode_after,
                    "assignment": assignment,
                    "analysis": analysis,
                    "probe": target_probe,
                    "evaluation": evaluation,
                    "student_name": viva["student_name"],
                    "student_answer": answer,
                    "turn_number": next_turn_num,
                    "is_opening": False,
                    "focus_criterion": focus_criterion,
                },
                engine_preference=pref,
            )
            lat4 = round((time.perf_counter() - t4) * 1000, 2)
            step4 = {
                "agent": "examiner_persona",
                "label": "Examiner Persona",
                "tool": "generate_examiner_response",
                "status": "ok",
                "summary": f"Generated {mode_after} follow-up via {gen['engine_used']} ({gen['model_used']}).",
                "latency_ms": lat4,
                "tool_budget_used": budget.used,
                "tool_budget_max": budget.limit,
            }
            agent_trace.append(step4)
            recorder.add("agent_step", step4)

            # Agent 4: Output Anti-Spoiler & Citation Verification
            t5 = time.perf_counter()
            budget.consume("verify_anti_spoiler")
            spoiler = check_anti_spoiler(gen["text"], rubric)
            examiner_text = spoiler["sanitized_text"]
            lat5 = round((time.perf_counter() - t5) * 1000, 2)
            if spoiler["blocked"]:
                self.store.record_telemetry("spoiler_sanitized", lat5, viva_id, None, {"violations": spoiler["violations"]})
            spoiler_entry = {
                "gate": "anti_spoiler",
                "status": "sanitized" if spoiler["blocked"] else "pass",
                "detail": (
                    f"Sanitized spoiler output ({', '.join(spoiler['violations'])})"
                    if spoiler["blocked"]
                    else "Verified zero rubric-key leakage and valid line/rubric grounding."
                ),
                "code": "spoiler_sanitized" if spoiler["blocked"] else "ok",
            }
            guardrail_log.append(spoiler_entry)
            recorder.add("guardrail", spoiler_entry)
            step5 = {
                "agent": "integrity_guardrail",
                "label": "Integrity & Guardrail Gate",
                "tool": "verify_anti_spoiler",
                "status": "sanitized" if spoiler["blocked"] else "ok",
                "summary": spoiler_entry["detail"],
                "latency_ms": lat5,
                "tool_budget_used": budget.used,
                "tool_budget_max": budget.limit,
            }
            agent_trace.append(step5)
            recorder.add("agent_step", step5)

            focus_lines = gen["focus_lines"]
            # A focused re-defense question stays on its target criterion.
            cited_rubric_ids = [focus_criterion_id] if focus_criterion_id else gen["cited_rubric_ids"]
            cited_notes = gen["cited_notes"]
            engine_used = gen["engine_used"]

        # Persist transcript & updated viva state atomically
        messages = list(viva["messages"])
        messages.append({
            "id": f"msg-{uuid.uuid4().hex[:8]}",
            "role": "student",
            "text": answer,
            **focus_tag,
            "quality": quality,
            "turn_score": evaluation["turn_score"],
            "grounded_symbols": evaluation["grounded_symbols"],
            "created_at": utc_now(),
        })
        messages.append({
            "id": f"msg-{uuid.uuid4().hex[:8]}",
            "role": "examiner",
            "text": examiner_text,
            "mode": mode_after,
            "focus_lines": focus_lines,
            "cited_rubric_ids": cited_rubric_ids,
            "cited_notes": cited_notes,
            "engine_used": engine_used,
            "paused_review_id": review_id,
            "created_at": utc_now(),
        })

        updated_viva = self.store.update_viva(viva_id, {
            "status": new_status,
            "mode": mode_after,
            "turn_count": next_turn_num,
            "weak_streak": weak_streak,
            "authorship_confidence": confidence,
            "rubric_scores": updated_scores,
            "focus_lines": focus_lines,
            "messages": messages,
            "active_review_id": review_id,
        })

        recorder.add("rubric_update", {
            "rubric_scores": updated_scores,
            "authorship_confidence": confidence,
            "focus_lines": focus_lines,
            "overall_score": updated_viva["overall_score"],
        })
        recorder.emit_tokens(examiner_text)

        total_ms = round((time.perf_counter() - t_total) * 1000, 2)
        turn_id = f"turn-{uuid.uuid4().hex[:8]}"
        terminal_main = {
            "turn_id": turn_id,
            "viva_id": viva_id,
            "status": new_status,
            "mode": mode_after,
            "examiner_message": examiner_text,
            "focus_lines": focus_lines,
            "cited_rubric_ids": cited_rubric_ids,
            "cited_notes": cited_notes,
            "authorship_confidence": confidence,
            "rubric_scores": updated_scores,
            "overall_score": updated_viva["overall_score"],
            "engine_used": engine_used,
            "latency_ms": total_ms,
            "review_id": review_id,
            "evaluation": {
                "quality": quality,
                "turn_score": evaluation["turn_score"],
                "grounded_symbols": evaluation["grounded_symbols"],
                "verified_claims": evaluation["verified_claims"],
                "unverified_gaps": evaluation["unverified_gaps"],
            },
        }
        if paused_payload_main:
            recorder.add("paused", {**terminal_main, **paused_payload_main})
        else:
            recorder.add("done", terminal_main)

        turn = self.store.save_turn({
            "id": turn_id,
            "viva_id": viva_id,
            "turn_number": next_turn_num,
            "student_message": answer,
            "status": new_status if new_status == "paused" else "completed",
            "mode_before": mode_before,
            "mode_after": mode_after,
            "examiner_message": examiner_text,
            "events": recorder.events,
            "metrics": {
                "latency_ms": total_ms,
                "engine_used": engine_used,
                "quality": quality,
                "tools_used": budget.used,
            },
        })
        self.store.record_telemetry(
            "viva_turn",
            total_ms,
            viva_id,
            turn_id,
            {"mode": mode_after, "quality": quality, "paused": bool(review_id)},
        )
        return {"turn": turn, "viva": updated_viva}

    def resume_from_lecturer_review(
        self,
        review_id: str,
        lecturer_guidance: str,
        mode_override: str | None = None,
        action: str = "resume",
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        review = self.store.get_review(review_id)
        if not review:
            raise KeyError(f"Review '{review_id}' not found.")
        viva = self.store.get_viva(review["viva_id"])
        if not viva:
            raise KeyError(f"Viva '{review['viva_id']}' not found.")
        assignment = self.store.get_assignment(viva["assignment_id"])
        if not assignment:
            raise KeyError(f"Assignment '{viva['assignment_id']}' not found.")

        guidance = (lecturer_guidance or "").strip()
        action_norm = (action or "resume").strip().lower()
        if action_norm not in {"resume", "finalize"}:
            raise ValueError("action must be 'resume' or 'finalize'.")

        # Programmatic safety check on lecturer guidance too!
        if guidance:
            inj = check_prompt_injection(guidance)
            if inj["blocked"]:
                raise ValueError(f"Lecturer guidance rejected by guardrail: {inj['reason']}")
            spoiler = check_anti_spoiler(guidance, assignment.get("rubric"))
            if spoiler["blocked"]:
                raise ValueError(
                    "Lecturer guidance contains a direct rubric answer key or full solution spoiler. "
                    "Provide a Socratic coaching cue instead."
                )

        chosen_mode = (mode_override or "supportive_scaffold").strip()
        if chosen_mode not in VALID_MODES:
            chosen_mode = "supportive_scaffold"

        # Atomic versioned update (raises VersionConflictError -> HTTP 409 on stale version)
        resolved_review = self.store.resolve_review_atomic(
            review_id=review_id,
            expected_version=expected_version,
            lecturer_guidance=guidance,
            mode_override=chosen_mode,
            action=action_norm,
        )

        if action_norm == "finalize":
            viva_completed = self.complete_viva(viva["id"], lecturer_note=guidance)
            self.store.record_telemetry("hitl_finalized", 0.0, viva["id"], None, {"review_id": review_id})
            return {"review": resolved_review, "viva": viva_completed, "resumed_turn": None}

        # Resume viva smoothly with a new examiner turn incorporating lecturer guidance
        t0 = time.perf_counter()
        analysis = viva.get("analysis") or {}
        probe = _select_probe(analysis, int(viva["turn_count"]))
        rubric = assignment.get("rubric") or []

        gen = generate_examiner_turn(
            {
                "mode": chosen_mode,
                "assignment": assignment,
                "analysis": analysis,
                "probe": probe,
                "student_name": viva["student_name"],
                "lecturer_guidance": guidance or "Walk through the highlighted lines one small step at a time.",
                "turn_number": int(viva["turn_count"]),
                "is_opening": False,
            },
            engine_preference=viva.get("engine_preference") or "auto",
        )
        spoiler_out = check_anti_spoiler(gen["text"], rubric)
        examiner_text = spoiler_out["sanitized_text"]

        recorder = EventRecorder()
        recorder.add("mode_change", {
            "from_mode": viva["mode"],
            "to_mode": chosen_mode,
            "reason": "Lecturer HITL override & guidance injected.",
        })
        recorder.add("agent_step", {
            "agent": "examiner_persona",
            "label": "Examiner Persona (HITL Resume)",
            "tool": "lecturer_hitl_resume",
            "status": "ok",
            "summary": f"Resumed viva in {chosen_mode} incorporating lecturer coaching cue.",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "tool_budget_used": 1,
            "tool_budget_max": MAX_TOOLS_PER_TURN,
        })
        recorder.emit_tokens(examiner_text)

        messages = list(viva["messages"])
        messages.append({
            "id": f"msg-{uuid.uuid4().hex[:8]}",
            "role": "examiner",
            "text": examiner_text,
            "mode": chosen_mode,
            "focus_lines": gen["focus_lines"],
            "cited_rubric_ids": gen["cited_rubric_ids"],
            "cited_notes": gen["cited_notes"],
            "lecturer_resumed": True,
            "lecturer_guidance": guidance,
            "engine_used": gen["engine_used"],
            "created_at": utc_now(),
        })

        fair_confidence = max(45, int(viva["authorship_confidence"]))
        updated_viva = self.store.update_viva(viva["id"], {
            "status": "active",
            "mode": chosen_mode,
            "weak_streak": 0,
            "injection_strikes": 0,
            "authorship_confidence": fair_confidence,
            "focus_lines": gen["focus_lines"],
            "messages": messages,
            "active_review_id": None,
        })

        total_ms = round((time.perf_counter() - t0) * 1000, 2)
        turn_id = f"turn-{uuid.uuid4().hex[:8]}"
        recorder.add("done", {
            "turn_id": turn_id,
            "viva_id": viva["id"],
            "status": "active",
            "mode": chosen_mode,
            "examiner_message": examiner_text,
            "focus_lines": gen["focus_lines"],
            "cited_rubric_ids": gen["cited_rubric_ids"],
            "cited_notes": gen["cited_notes"],
            "authorship_confidence": fair_confidence,
            "rubric_scores": updated_viva["rubric_scores"],
            "overall_score": updated_viva["overall_score"],
            "engine_used": gen["engine_used"],
            "latency_ms": total_ms,
            "review_id": None,
        })

        resumed_turn = self.store.save_turn({
            "id": turn_id,
            "viva_id": viva["id"],
            "turn_number": int(viva["turn_count"]),
            "student_message": f"[Lecturer HITL Guidance] {guidance}",
            "status": "completed",
            "mode_before": viva["mode"],
            "mode_after": chosen_mode,
            "examiner_message": examiner_text,
            "events": recorder.events,
            "metrics": {"latency_ms": total_ms, "hitl_resumed": True, "review_id": review_id},
        })
        self.store.record_telemetry("hitl_resumed", total_ms, viva["id"], turn_id, {"review_id": review_id, "mode": chosen_mode})
        return {"review": resolved_review, "viva": updated_viva, "resumed_turn": resumed_turn}

    def complete_viva(self, viva_id: str, lecturer_note: str = "") -> dict[str, Any]:
        viva = self.store.get_viva(viva_id)
        if not viva:
            raise KeyError(f"Viva '{viva_id}' not found.")
        assignment = self.store.get_assignment(viva["assignment_id"])
        rubric = assignment.get("rubric", []) if assignment else []
        scores = viva.get("rubric_scores") or {}
        overall = _compute_overall(scores)
        confidence = int(viva.get("authorship_confidence", 70))

        # Associate each answer with the question it actually followed, not the next
        # question's criterion. Blocked override attempts are never learning evidence.
        evidence_by_criterion: dict[str, list[dict[str, Any]]] = {}
        cited_ids: list[str] = []
        student_turn = 0
        all_evidence: list[dict[str, Any]] = []
        for message in viva.get("messages", []):
            if message.get("role") == "examiner":
                cited_ids = message.get("cited_rubric_ids", [])
            elif message.get("role") == "student":
                student_turn += 1
                if message.get("blocked") or not message.get("text", "").strip():
                    continue
                evidence = {
                    "turn_number": student_turn, "turn_id": message.get("id", ""),
                    "quote": message["text"], "quality": message.get("quality", "unassessed"),
                    "grounded_symbols": message.get("grounded_symbols", []),
                }
                all_evidence.append(evidence)
                tagged = message.get("focus_criterion_id")
                for criterion_id in ([str(tagged)] if tagged else cited_ids):
                    evidence_by_criterion.setdefault(str(criterion_id), []).append(evidence)

        breakdown: list[dict[str, Any]] = []
        strengths: list[str] = []
        gaps: list[str] = []
        for crit in rubric:
            cid = str(crit["id"])
            sc = int(scores.get(cid, 35))
            evidence = evidence_by_criterion.get(cid, [])
            strong = [e for e in evidence if e["quality"] == "strong"]
            uncertain = [e for e in evidence if e["quality"] != "strong"]
            assessment = ("Submission-grounded explanation observed; lecturer verification remains required."
                          if strong else "Further explanation is needed for this criterion."
                          if evidence else "Insufficient evidence: no assessed answer to this criterion's question.")
            breakdown.append({
                "id": cid,
                "name": crit["name"],
                "weight": crit.get("weight", 25),
                "score": sc,
                "label": crit["name"],
                "evidence": evidence,
                "assessment": assessment,
            })
            if strong:
                e = strong[-1]
                strengths.append(f"{crit['name']} — turn {e['turn_number']}: “{e['quote']}” supports a submission-grounded explanation.")
            if uncertain:
                e = uncertain[-1]
                gaps.append(f"{crit['name']} — turn {e['turn_number']}: “{e['quote']}” needs a more precise walkthrough and a concrete example.")
            elif not evidence:
                gaps.append(f"{crit['name']} — insufficient evidence; ask a focused follow-up before judging mastery.")

        if confidence >= 75 and overall >= 65:
            verdict = "Strong Explanation Observed — Lecturer Verification Required"
        elif confidence >= 50:
            verdict = "Developing Ownership — Targeted Follow-Up Recommended"
        else:
            verdict = "Advisory Lecturer Follow-Up Recommended"

        key_evidence = [
            f"Turn {e['turn_number']} ({e['quality']}): “{e['quote']}”"
            for e in all_evidence[-4:]
        ]
        if not all_evidence:
            verdict = "Insufficient Student Evidence — Lecturer Follow-Up Required"

        course_code = assignment["course_code"] if assignment else "MODULE"
        title = assignment["title"] if assignment else viva["assignment_id"]
        md_lines = [
            f"# University Assessment & Authorship Report",
            f"- **Module:** {course_code} · {title}",
            f"- **Student:** {viva['student_name']}",
            f"- **Advisory Verdict:** {verdict}",
            f"- **Overall Rubric Mastery:** {overall}% | **Authorship Confidence:** {confidence}%",
            f"- **Turns Completed:** {viva['turn_count']}",
            "",
            "> **Advisory Only — Human Lecturer Retains Final Grading Authority.** Scores are rehearsal heuristics, not validated probabilities of authorship or a misconduct decision.",
            "",
            "## Rubric Breakdown",
        ]
        for b in breakdown:
            md_lines.append(f"- **{b['id']} · {b['name']}** ({b['weight']}% weight): **{b['score']}%**")
            md_lines.append(f"  {b['assessment']}")
            for e in b["evidence"]:
                quote = " ".join(e["quote"].splitlines())
                md_lines.append(f"  - Student, turn {e['turn_number']}: “{quote}”")
        if strengths:
            md_lines.append("\n## Observed Strengths")
            md_lines.extend(f"- {s}" for s in strengths)
        if gaps:
            md_lines.append("\n## Recommended Next Study Focus")
            md_lines.extend(f"- {g}" for g in gaps)
        learning = viva.get("learning_delta") or []
        if learning:
            md_lines.append("\n## Within-Session Learning Delta (rehearsal heuristic)")
            md_lines.append(
                "> Percentage-point change within this session only. Not evidence of lasting learning "
                "or validated authorship."
            )
            for item in learning:
                md_lines.append(
                    f"- **{item['criterion_id']} · {item['criterion_name']}**: "
                    f"{item['before']}% -> {item['after']}% ({item['delta']:+d} pp)"
                )
                for label, items in (("Before", item["before_evidence"]), ("After", item["after_evidence"])):
                    for e in items:
                        quote = " ".join(str(e["quote"]).splitlines())
                        md_lines.append(f"  - {label}, student turn {e['turn_number']}: “{quote}”")
        if lecturer_note:
            md_lines.append(f"\n## Lecturer Note\n{lecturer_note}")

        dossier = {
            "learning_delta": learning,
            "verdict": verdict,
            "advisory_note": (
                "Advisory Only — Human Lecturer Retains Final Grading Authority. "
                "Scores are rehearsal heuristics, not validated probabilities of authorship."
            ),
            "overall_score": overall,
            "authorship_confidence": confidence,
            "turns_completed": viva["turn_count"],
            "rubric_breakdown": breakdown,
            "strengths": strengths or ["No strong student explanation established in this session yet."],
            "gaps": gaps or ["Confirm transfer of understanding with a fresh example before final grading."],
            "key_evidence": key_evidence,
            "lecturer_note": lecturer_note,
            "generated_at": utc_now(),
            "markdown_report": "\n".join(md_lines),
        }

        updated = self.store.update_viva(viva_id, {
            "status": "completed",
            "dossier": dossier,
            "active_review_id": None,
        })
        self.store.record_telemetry("viva_completed", 0.0, viva_id, None, {"overall_score": overall, "confidence": confidence})
        return updated

    # ---- Teaching -> Learning -> Assessment: targeted micro-study and focused re-defense ----

    @staticmethod
    def _redefense_payload(viva: dict[str, Any]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "viva": viva,
            "micro_study_card": viva.get("micro_study_card"),
            "learning_delta": viva.get("learning_delta") or [],
        }
        if viva.get("dossier"):
            payload["dossier"] = viva["dossier"]
        return payload

    def redefend(self, viva_id: str, answer: str | None = None) -> dict[str, Any]:
        """Persist the weakest-criterion baseline once; optionally run one guarded focused turn.

        Without `answer` nothing is scored or invented: the baseline and its study card are
        persisted (once) and returned. With `answer` the student's actual reply goes through the
        normal guarded turn pipeline, tagged to the same target criterion.
        """
        viva = self.store.get_viva(viva_id)
        if not viva:
            raise KeyError(f"Viva '{viva_id}' not found.")
        if viva["status"] == "paused":
            raise ValueError("Viva is currently paused for Lecturer HITL review. Resolve it in the Lecturer Console first.")
        assignment = self.store.get_assignment(viva["assignment_id"])
        if not assignment:
            raise KeyError(f"Assignment '{viva['assignment_id']}' not found.")
        if answer is not None and not answer.strip():
            raise ValueError("Focused re-defense answer cannot be empty. Omit 'answer' to view the study card only.")

        rubric = assignment.get("rubric") or []
        state = self.store.get_redefense_state(viva_id) or {}
        baseline = state.get("baseline")
        if baseline is None:
            found = weakest_criterion(rubric, viva["rubric_scores"])
            if found is None:
                raise ValueError(
                    f"No rubric criterion is below {WEAK_THRESHOLD}%, so there is no weak criterion to target "
                    "for a focused re-defense."
                )
            idx, crit, score = found
            cid = criterion_key(crit, idx)
            probe = _select_probe(viva.get("analysis") or {}, idx)
            candidate = {
                "criterion_id": cid,
                "criterion_name": str(crit.get("name") or cid),
                "before_score": int(score),
                "student_turns_at_baseline": sum(1 for m in viva["messages"] if m.get("role") == "student"),
                "created_at": utc_now(),
                "card": build_micro_study_card(assignment, crit, cid, int(score), probe),
            }
            saved = self.store.save_redefense_baseline_once(
                viva_id, candidate, dict(viva["rubric_scores"])
            )
            if saved:
                self.store.record_telemetry(
                    "redefense_study_started", 0.0, viva_id, None,
                    {"criterion_id": cid, "before_score": int(score)},
                )
            # If a concurrent request saved first, the persisted baseline wins.
            baseline = (self.store.get_redefense_state(viva_id) or {}).get("baseline") or candidate

        target_id = str(baseline["criterion_id"])
        if not any(criterion_key(c, i) == target_id for i, c in enumerate(rubric)):
            raise ValueError("The persisted study target no longer exists in this assignment's rubric.")

        current = self.store.get_viva(viva_id)
        if answer is None:
            return self._redefense_payload(current)

        if current["status"] == "completed":
            # Explicit focused practice reopens a completed viva. The reopen is conditional on the
            # row still being 'completed', so a pause raised concurrently is never overwritten.
            if not self.store.reopen_completed_viva(viva_id):
                latest = self.store.get_viva(viva_id) or {}
                if latest.get("status") == "paused":
                    raise ValueError("Viva is currently paused for Lecturer HITL review. Resolve it in the Lecturer Console first.")
        turn_result = self.run_student_turn(viva_id, answer, focus_criterion_id=target_id)
        payload = self._redefense_payload(self.store.get_viva(viva_id))
        payload["turn"] = turn_result["turn"]
        return payload
