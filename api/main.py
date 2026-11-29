"""FastAPI application for VivaPrep AI — Glass-Box Multi-Agent Oral & Code-Defense Examiner.

Serves the static frontend from `web/` at `/` on port 8005 and exposes all REST, SSE,
Lecturer HITL, Blackboard Learn MCP bridge, telemetry, and automated eval endpoints.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import ipaddress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api import stt
from api.evals import run_eval_suite
from api.guardrails import LocalOriginMiddleware, redact_pii
from api.llm import CONFIGURABLE_PROVIDERS, get_engine_status, load_env_file, set_session_provider
from api.orchestrator import VivaOrchestrator
from api.store import VersionConflictError, VivaStore
from api.teaching import build_cohort_analytics

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = PROJECT_ROOT / "web"

load_env_file()
store = VivaStore()
orchestrator = VivaOrchestrator(store)

app = FastAPI(
    title="VivaPrep AI",
    description="Glass-Box Multi-Agent Oral & Code-Defense Viva Examiner with Blackboard Learn MCP",
    version="1.0.0",
)
app.add_middleware(LocalOriginMiddleware)


# ---------------------------------------------------------------------------
# Dynamic Blackboard MCP Loader (graceful degradation if mcp/ unavailable)
# ---------------------------------------------------------------------------

def _load_mcp_module():
    try:
        return importlib.import_module("mcp.blackboard_mcp")
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------
# Pydantic Request Schemas (accept clean canonical fields + friendly aliases)
# ---------------------------------------------------------------------------

class CreateVivaRequest(BaseModel):
    assignment_id: str = Field(..., min_length=1)
    student_name: str = Field(default="Student")
    submission_text: str | None = None
    submission: str | None = None
    code: str | None = None
    engine_preference: str = Field(default="auto")
    demo_mode: bool = False


class CreateTurnRequest(BaseModel):
    message: str | None = None
    student_message: str | None = None
    answer: str | None = None
    text: str | None = None
    engine_preference: str | None = None


class CompleteVivaRequest(BaseModel):
    lecturer_note: str = Field(default="")


class RedefendRequest(BaseModel):
    answer: str | None = None


class ResumeReviewRequest(BaseModel):
    guidance: str | None = None
    lecturer_guidance: str | None = None
    note: str | None = None
    mode_override: str | None = None
    mode: str | None = None
    action: str = Field(default="resume")
    version: int | None = None
    expected_version: int | None = None


class RubricCriterionIn(BaseModel):
    id: str = Field(default="R1")
    name: str
    weight: int = Field(default=25, ge=1, le=100)
    criteria: str


class CreateAssignmentRequest(BaseModel):
    id: str | None = None
    course_code: str = Field(..., min_length=2, max_length=24)
    course_title: str = Field(default="")
    title: str = Field(..., min_length=2)
    type: str = Field(default="code")
    language: str = Field(default="python")
    description: str = Field(default="")
    rubric: list[RubricCriterionIn] = Field(default_factory=list)
    lecture_notes: list[dict[str, Any]] = Field(default_factory=list)
    sample_submission: str = Field(default="")
    author_name: str = Field(default="Student")


class McpCoursesRequest(BaseModel):
    source: str = Field(default="sandbox")
    institution: str = Field(default="sheffield")
    base_url: str = Field(default="")
    bearer_token: str = Field(default="")


class McpExtractRequest(BaseModel):
    course_id: str = Field(default="")
    raw_content: str = Field(default="")
    filename: str = Field(default="")
    content_base64: str = Field(default="")
    source: str = Field(default="sandbox")
    institution: str = Field(default="sheffield")
    base_url: str = Field(default="")
    bearer_token: str = Field(default="")


# ---------------------------------------------------------------------------
# Core Health & Assignments
# ---------------------------------------------------------------------------

@app.get("/api/health")
def api_health() -> dict[str, Any]:
    eng = api_llm_status()
    mcp_mod = _load_mcp_module()
    return {
        "status": "ok",
        "app": "VivaPrep AI",
        "ai_engine": eng["ai_engine"],
        "active_provider": eng["active_provider"],
        "active_model": eng["active_model"],
        "tier": eng["tier"],
        "available_engines": eng["available_engines"],
        "selected_provider": eng.get("selected_provider"),
        "configured_provider": eng.get("configured_provider"),
        "mcp_ready": mcp_mod is not None,
    }


@app.get("/api/stt/status")
def api_stt_status() -> dict[str, Any]:
    return stt.status()


@app.post("/api/transcribe")
async def api_transcribe(request: Request) -> dict[str, Any]:
    if not stt.is_available():
        raise HTTPException(status_code=503, detail="Local on-device Whisper engine is not installed.")
    raw = await request.body()
    if not raw:
        return {"text": "", "offline": True, "engine": "faster-whisper"}
    try:
        return await asyncio.to_thread(stt.transcribe_bytes, raw)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Local transcription failed: {exc}")


class TestEngineRequest(BaseModel):
    sample_text: str = Field(
        default="Hi, I'm Alex Chen (u2104819, ac1alex@sheffield.ac.uk, 07700 900123) defending find_sku_index."
    )


@app.post("/api/llm/test")
def api_llm_test(payload: TestEngineRequest) -> dict[str, Any]:
    import time
    t0 = time.perf_counter()
    st = api_llm_status()
    redacted, removed = redact_pii(payload.sample_text)
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "ok": True,
        "provider": st.get("selected_provider") or st.get("active_provider"),
        "engine_label": st.get("ai_engine"),
        "latency_ms": latency_ms,
        "sample_input": payload.sample_text,
        "redacted_output": redacted,
        "pii_removed": removed,
        "stt_offline_ready": stt.is_available(),
    }


@app.get("/api/assignments")
def api_list_assignments() -> dict[str, Any]:
    return {"items": store.list_assignments()}


@app.get("/api/llm/status")
def api_llm_status() -> dict[str, Any]:
    # The active/configured engine is always the live selection (so the header updates immediately
    # on switch). The last persisted examiner response is reported separately under last_generation.
    status = get_engine_status()
    messages = [m for v in store.list_vivas() for m in v.get("messages", [])
                if m.get("role") == "examiner" and m.get("engine_used") in
                {"openai", "gemini", "anthropic", "cli", "smart_structural"}]
    if messages:
        last = max(messages, key=lambda m: m.get("created_at", ""))
        provider = last["engine_used"]
        status["last_generation"] = {
            "provider": provider,
            "created_at": last.get("created_at", ""),
            "label": ("Smart AST Structural Examiner" if provider == "smart_structural" else
                      "Local CLI Examiner" if provider == "cli" else
                      {"openai": "OpenAI", "gemini": "Gemini", "anthropic": "Anthropic"}[provider]),
        }
    return status


def _require_local_same_origin(request: Request, action: str) -> None:
    try:
        local = bool(request.client and ipaddress.ip_address(request.client.host).is_loopback)
    except ValueError:
        local = False
    if not local:
        raise HTTPException(status_code=403, detail=f"{action} is available only on loopback.")
    origin = request.headers.get("origin")
    if origin and (urlsplit(origin).scheme, urlsplit(origin).netloc) != (request.url.scheme, request.url.netloc):
        raise HTTPException(status_code=403, detail=f"{action} requires the same browser origin.")


@app.post("/api/demo/reset")
def api_demo_reset(request: Request) -> dict[str, Any]:
    """Clear explicitly marked booth sessions; never infer demo status from names."""
    _require_local_same_origin(request, "Demo reset")
    removed = store.reset_demo_sessions()
    return {"status": "ok", "removed_vivas": removed, "assignments": store.list_assignments()}


@app.post("/api/llm/configure")
async def api_llm_configure(request: Request) -> dict[str, Any]:
    """Select the examiner engine for this server session (memory only; BYOK key never persisted or echoed)."""
    _require_local_same_origin(request, "Engine configuration")
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 — deliberately generic; never echo the body
        raise HTTPException(status_code=400, detail="Request body must be a JSON object.") from None
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object.")
    provider = body.get("provider")
    if not isinstance(provider, str) or provider not in CONFIGURABLE_PROVIDERS:
        raise HTTPException(
            status_code=400,
            detail="provider must be one of: " + ", ".join(CONFIGURABLE_PROVIDERS) + ".",
        )
    raw_key = body.get("api_key")
    if raw_key is not None and not isinstance(raw_key, str):
        raise HTTPException(status_code=400, detail="api_key must be a string when provided.")
    api_key = (raw_key or "").strip() or None
    if api_key is not None and (not 8 <= len(api_key) <= 512 or any(ch.isspace() for ch in api_key)):
        # Generic message: the key value itself is never repeated in any error.
        raise HTTPException(status_code=400, detail="api_key is malformed: paste the key without spaces (8-512 characters).")
    try:
        key_source = set_session_provider(provider, api_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    eng = api_llm_status()
    return {
        "status": "ok",
        "selected_provider": provider,
        "key_source": key_source,
        "active_provider": eng["active_provider"],
        "active_model": eng["active_model"],
        "tier": eng["tier"],
        "selection_source": eng.get("selection_source"),
        "key_sources": eng.get("key_sources"),
        "status_basis": eng.get("status_basis"),
    }


# ---------------------------------------------------------------------------
# Live Viva Endpoints + SSE Event Stream
# ---------------------------------------------------------------------------

@app.post("/api/vivas", status_code=201)
def api_create_viva(req: CreateVivaRequest) -> dict[str, Any]:
    submission = req.submission_text or req.submission or req.code
    try:
        started = orchestrator.start_viva(
            assignment_id=req.assignment_id,
            student_name=req.student_name,
            submission_text=submission,
            engine_preference=req.engine_preference,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    viva = started["viva"]
    if req.demo_mode:
        store.mark_demo_session(viva["id"])
    return {
        **viva,
        "viva": viva,
        "assignment": started["assignment"],
        "opening_turn": started["opening_turn"],
        "turn_id": started["opening_turn"]["id"],
    }


@app.get("/api/vivas")
def api_list_vivas() -> dict[str, Any]:
    vivas = store.list_vivas()
    assignments_by_id = {a["id"]: a for a in store.list_assignments()}
    enriched = []
    for v in vivas:
        a = assignments_by_id.get(v["assignment_id"])
        enriched.append({
            **v,
            "course_code": a["course_code"] if a else "",
            "assignment_title": a["title"] if a else v["assignment_id"],
        })
    return {"items": enriched}


@app.get("/api/vivas/{viva_id}")
def api_get_viva(viva_id: str) -> dict[str, Any]:
    viva = store.get_viva(viva_id)
    if not viva:
        raise HTTPException(status_code=404, detail=f"Viva '{viva_id}' not found.")
    assignment = store.get_assignment(viva["assignment_id"])
    turns = store.list_turns(viva_id)
    return {
        **viva,
        "assignment": assignment,
        "turns": turns,
    }


@app.post("/api/vivas/{viva_id}/turns", status_code=202)
def api_create_turn(viva_id: str, req: CreateTurnRequest) -> dict[str, Any]:
    text = req.message or req.student_message or req.answer or req.text or ""
    try:
        result = orchestrator.run_student_turn(
            viva_id=viva_id,
            student_message=text,
            engine_preference=req.engine_preference,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    turn = result["turn"]
    viva = result["viva"]
    return {
        "turn_id": turn["id"],
        "viva_id": viva_id,
        "status": viva["status"],
        "mode": viva["mode"],
        "turn": turn,
        "viva": viva,
    }


@app.get("/api/vivas/{viva_id}/turns/{turn_id}/events")
async def api_turn_events(viva_id: str, turn_id: str, request: Request) -> StreamingResponse:
    turn = store.get_turn(turn_id)
    if not turn or turn["viva_id"] != viva_id:
        raise HTTPException(status_code=404, detail=f"Turn '{turn_id}' for viva '{viva_id}' not found.")

    last_id_raw = request.headers.get("last-event-id") or request.query_params.get("last_event_id") or "0"
    try:
        last_id = int(last_id_raw)
    except ValueError:
        last_id = 0

    events = turn.get("events") or []

    async def event_stream():
        for ev in events:
            ev_id = int(ev.get("id", 0))
            if ev_id <= last_id:
                continue
            ev_name = str(ev.get("event", "message"))
            payload = json.dumps(ev.get("data", {}), ensure_ascii=False)
            yield f"id: {ev_id}\nevent: {ev_name}\ndata: {payload}\n\n"
            # Subtle streaming cadence on tokens & agent steps for crisp live UX
            if ev_name == "token":
                await asyncio.sleep(0.015)
            elif ev_name == "agent_step":
                await asyncio.sleep(0.025)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/vivas/{viva_id}/redefend")
def api_redefend(viva_id: str, req: RedefendRequest | None = None) -> dict[str, Any]:
    """Targeted micro-study for the weakest criterion; with `answer`, one guarded focused re-defense turn."""
    try:
        return orchestrator.redefend(viva_id, answer=req.answer if req else None)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/vivas/{viva_id}/complete")
def api_complete_viva(viva_id: str, req: CompleteVivaRequest | None = None) -> dict[str, Any]:
    note = req.lecturer_note if req else ""
    try:
        viva = orchestrator.complete_viva(viva_id, lecturer_note=note)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        **viva,
        "viva": viva,
        "dossier": viva.get("dossier"),
    }


# ---------------------------------------------------------------------------
# Lecturer HITL Console & Assignment Authoring
# ---------------------------------------------------------------------------

def _enrich_review(review: dict[str, Any]) -> dict[str, Any]:
    viva = store.get_viva(review["viva_id"])
    assignment = store.get_assignment(viva["assignment_id"]) if viva else None
    return {
        **review,
        "student_name": viva["student_name"] if viva else "Student",
        "viva_status": viva["status"] if viva else "unknown",
        "mode": viva["mode"] if viva else "supportive_scaffold",
        "course_code": assignment["course_code"] if assignment else "",
        "assignment_title": assignment["title"] if assignment else "",
        "messages": viva["messages"] if viva else [],
        "rubric_scores": viva["rubric_scores"] if viva else {},
    }


@app.get("/api/lecturer/reviews")
def api_list_reviews(status: str | None = None) -> dict[str, Any]:
    reviews = store.list_reviews(status=status)
    return {"items": [_enrich_review(r) for r in reviews]}


@app.get("/api/lecturer/reviews/{review_id}")
def api_get_review(review_id: str) -> dict[str, Any]:
    review = store.get_review(review_id)
    if not review:
        raise HTTPException(status_code=404, detail=f"Review '{review_id}' not found.")
    enriched = _enrich_review(review)
    viva = store.get_viva(review["viva_id"])
    assignment = store.get_assignment(viva["assignment_id"]) if viva else None
    return {
        **enriched,
        "viva": viva,
        "assignment": assignment,
    }


@app.post("/api/lecturer/reviews/{review_id}/resume")
def api_resume_review(review_id: str, req: ResumeReviewRequest) -> dict[str, Any]:
    guidance = req.guidance if req.guidance is not None else (req.lecturer_guidance or req.note or "")
    mode_ov = req.mode_override or req.mode
    exp_ver = req.version if req.version is not None else req.expected_version
    try:
        res = orchestrator.resume_from_lecturer_review(
            review_id=review_id,
            lecturer_guidance=guidance,
            mode_override=mode_ov,
            action=req.action,
            expected_version=exp_ver,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VersionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    resumed_turn = res.get("resumed_turn")
    return {
        "review": _enrich_review(res["review"]),
        "viva": res["viva"],
        "resumed_turn": resumed_turn,
        "turn_id": resumed_turn["id"] if resumed_turn else None,
    }


@app.get("/api/lecturer/analytics")
def api_lecturer_analytics(synthetic: bool = False) -> dict[str, Any]:
    """Real cohort analytics; the synthetic baseline is returned separately and only when requested and <3 real vivas."""
    assignments = {a["id"]: a for a in store.list_assignments()}
    return build_cohort_analytics(store.list_vivas(), assignments, store.list_reviews(), synthetic=synthetic)


@app.post("/api/lecturer/assignments", status_code=201)
def api_create_assignment(req: CreateAssignmentRequest) -> dict[str, Any]:
    rubric = [r.model_dump() for r in req.rubric]
    if not rubric:
        rubric = [
            {"id": "R1", "name": "Conceptual Understanding", "weight": 40, "criteria": "Explains design decisions clearly in own words."},
            {"id": "R2", "name": "Edge-Case & Critical Defense", "weight": 35, "criteria": "Handles boundary conditions and counter-arguments accurately."},
            {"id": "R3", "name": "Authorship & Code/Text Trace", "weight": 25, "criteria": "Traces specific submission lines accurately."},
        ]
    saved = store.upsert_assignment({
        "id": req.id,
        "course_code": req.course_code.strip().upper(),
        "course_title": req.course_title.strip() or req.title.strip(),
        "title": req.title.strip(),
        "type": req.type,
        "language": req.language,
        "description": req.description,
        "rubric": rubric,
        "lecture_notes": req.lecture_notes,
        "sample_submission": req.sample_submission,
        "author_name": req.author_name,
        "source": "lecturer",
    })
    return {**saved, "assignment": saved}


# ---------------------------------------------------------------------------
# Blackboard Learn MCP Bridge Endpoints (JSON-RPC 2.0 in-process)
# ---------------------------------------------------------------------------

@app.get("/api/mcp/blackboard/status")
def api_mcp_status() -> dict[str, Any]:
    mcp_mod = _load_mcp_module()
    if not mcp_mod:
        return {
            "mcp_ready": False,
            "server": {"name": "vivaprep-blackboard-mcp", "version": "unavailable"},
            "protocol_version": "2024-11-05",
            "transport": "stdio + in-process JSON-RPC 2.0",
            "tools": [],
            "modes": ["sandbox", "upload", "live_rest"],
            "institutions": [],
            "synced_courses": store.list_synced_courses(),
            "mcp_config": {},
            "rpc_trace": [],
        }

    cfg_result, trace = mcp_mod.call_tool_with_trace("blackboard_export_mcp_config", {})
    tools = [
        {"name": t["name"], "description": t.get("description", "")}
        for t in getattr(mcp_mod, "TOOL_DEFINITIONS", [])
    ]
    return {
        "mcp_ready": True,
        "server": getattr(mcp_mod, "MCP_SERVER_INFO", {"name": "vivaprep-blackboard-mcp", "version": "1.0.0"}),
        "protocol_version": getattr(mcp_mod, "MCP_PROTOCOL_VERSION", "2024-11-05"),
        "transport": "stdio + in-process JSON-RPC 2.0",
        "tools": tools,
        "modes": ["sandbox", "upload", "live_rest"],
        "institutions": getattr(mcp_mod, "UK_INSTITUTIONS", []),
        "synced_courses": store.list_synced_courses(),
        "mcp_config": cfg_result.get("config", cfg_result),
        "rpc_trace": trace,
    }


@app.post("/api/mcp/blackboard/courses")
def api_mcp_courses(req: McpCoursesRequest) -> dict[str, Any]:
    mcp_mod = _load_mcp_module()
    if not mcp_mod:
        raise HTTPException(status_code=503, detail="Blackboard MCP server module is not installed.")
    try:
        result, trace = mcp_mod.call_tool_with_trace(
            "blackboard_list_courses",
            {
                "source": req.source,
                "institution": req.institution,
                "base_url": req.base_url,
                "bearer_token": req.bearer_token,
            },
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result.get("error"):
        raise HTTPException(status_code=400, detail=str(result["error"]))
    return {
        "courses": result.get("courses", []),
        "source": result.get("source", req.source),
        "institution": result.get("institution", req.institution),
        "institution_name": result.get("institution_name", ""),
        "vle_url": result.get("vle_url", req.base_url),
        "rpc_trace": trace,
    }


@app.post("/api/mcp/blackboard/extract")
def api_mcp_extract(req: McpExtractRequest) -> dict[str, Any]:
    mcp_mod = _load_mcp_module()
    if not mcp_mod:
        raise HTTPException(status_code=503, detail="Blackboard MCP server module is not installed.")
    try:
        result, trace = mcp_mod.call_tool_with_trace(
            "blackboard_extract_viva_pack",
            {
                "course_id": req.course_id,
                "raw_content": req.raw_content,
                "filename": req.filename,
                "content_base64": req.content_base64,
                "source": req.source,
                "institution": req.institution,
                "base_url": req.base_url,
                "bearer_token": req.bearer_token,
            },
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result.get("error"):
        raise HTTPException(status_code=400, detail=str(result["error"]))

    guardrails = result.get("guardrails") or {"checked": 0, "passed": 0, "blocked": 0, "details": []}
    if int(guardrails.get("blocked", 0)) > 0:
        store.record_telemetry(
            "mcp_injection_quarantined",
            0.0,
            payload={"course_id": req.course_id or req.filename, "blocked": guardrails["blocked"]},
        )
    assignment = result.get("assignment") or {}
    return {
        "assignment": assignment,
        "pack_preview": assignment,
        "guardrails": guardrails,
        "source": result.get("source", req.source),
        "institution": result.get("institution", assignment.get("institution", req.institution)),
        "institution_name": result.get("institution_name", assignment.get("institution_name", "")),
        "vle_url": result.get("vle_url", assignment.get("vle_url", req.base_url)),
        "course_id": result.get("course_id", req.course_id),
        "rpc_trace": trace,
    }


@app.post("/api/mcp/blackboard/sync", status_code=201)
def api_mcp_sync(req: McpExtractRequest) -> dict[str, Any]:
    extracted = api_mcp_extract(req)
    assignment_data = extracted["assignment"]
    if not assignment_data:
        raise HTTPException(status_code=400, detail="No assignment data extracted from Blackboard MCP.")

    saved = store.upsert_assignment(assignment_data)
    saved_enriched = {
        **saved,
        "institution": extracted.get("institution", req.institution),
        "institution_name": extracted.get("institution_name", ""),
        "vle_url": extracted.get("vle_url", ""),
    }
    store.record_synced_course(
        course_code=saved["course_code"],
        title=saved["title"],
        source=saved["source"],
        guardrails=extracted["guardrails"],
    )
    store.record_telemetry(
        "mcp_course_synced",
        0.0,
        payload={
            "course_code": saved["course_code"],
            "source": saved["source"],
            "institution": extracted.get("institution", req.institution),
        },
    )
    return {
        "synced": True,
        "assignment": saved_enriched,
        "course_code": saved["course_code"],
        "title": saved["title"],
        "institution": extracted.get("institution", req.institution),
        "institution_name": extracted.get("institution_name", ""),
        "vle_url": extracted.get("vle_url", ""),
        "guardrails": extracted["guardrails"],
        "rpc_trace": extracted["rpc_trace"],
    }


# ---------------------------------------------------------------------------
# Telemetry & Automated 8-Case Eval Suite
# ---------------------------------------------------------------------------

@app.get("/api/telemetry")
def api_telemetry() -> dict[str, Any]:
    summary = store.get_telemetry_summary()
    eng = get_engine_status()
    return {
        **summary,
        "ai_engine": eng["ai_engine"],
        "available_engines": eng["available_engines"],
    }


@app.post("/api/evals/run")
def api_run_evals() -> dict[str, Any]:
    result = run_eval_suite()
    store.record_telemetry(
        "eval_suite_run",
        result["total_latency_ms"],
        payload={"passed": result["passed"], "total": result["total"]},
    )
    return result


# ---------------------------------------------------------------------------
# Static Frontend Serving (`web/` mounted cleanly at `/`)
# ---------------------------------------------------------------------------

@app.get("/")
def serve_index():
    index_path = WEB_DIR / "index.html"
    if index_path.is_file():
        return FileResponse(str(index_path))
    return JSONResponse({"app": "VivaPrep AI", "status": "ok", "note": "web/index.html not yet built"})


if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
