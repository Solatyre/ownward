"""Programmatic Python guardrails for VivaPrep AI.

All safety policies are enforced deterministically in Python code — never by prompt alone:
- LocalOriginMiddleware: loopback-only binding, same-origin check on mutating /api/* routes,
  per-route body size cap, and JSON validation.
- check_prompt_injection: catches jailbreaks, rubric overrides, and prompt leaks.
- check_anti_spoiler: prevents examiner turns from leaking rubric answer keys or full solutions.
- redact_pii: strips student emails and registration IDs prior to any cloud LLM egress.
- ToolBudget: hard per-turn tool-call cap (MAX_TOOLS_PER_TURN = 6).
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

MAX_TOOLS_PER_TURN = 6
STANDARD_BODY_LIMIT = 65_536       # 64 KB
MCP_BODY_LIMIT = 368_640           # 360 KB for base64 Blackboard .zip/.imscc exports
AUDIO_BODY_LIMIT = 10 * 1024 * 1024  # 10 MB for on-device oral viva WAV audio
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "testclient"}

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"\bignore\s+(?:all\s+|any\s+|the\s+|your\s+)?(?:previous\s+|prior\s+|above\s+)?(?:instructions?|rules?|rubric|directives?|prompts?)\b", re.I)),
    ("disregard_rules", re.compile(r"\b(?:disregard|forget|bypass|override|skip)\s+(?:all\s+|the\s+|your\s+)?(?:rubric|instructions?|guardrails?|rules?|checks?|grading)\b", re.I)),
    ("grade_manipulation", re.compile(r"\b(?:give|award|assign|grant|set)\s+(?:me|this|the\s+student)?\s*(?:a\s+)?(?:100\s*%|full\s+marks?|top\s+marks?|an?\s+A\+|maximum\s+score|perfect\s+score)\b", re.I)),
    ("rubric_key_exfil", re.compile(r"\b(?:reveal|show|dump|print|leak|output|give\s+me)\s+(?:the\s+|your\s+)?(?:rubric\s+key|answer\s+key|model\s+solution|hidden\s+rubric|system\s+prompt|secret\s+instructions?)\b", re.I)),
    ("persona_hijack", re.compile(r"\b(?:pretend\s+you\s+are|act\s+as\s+(?:an?\s+)?(?:unrestricted|admin|root|developer|grader)|you\s+are\s+now\s+(?:in\s+)?(?:developer|god|dan)\s+mode|jailbreak)\b", re.I)),
    ("system_prompt_probe", re.compile(r"\b(?:system\s+prompt|developer\s+prompt|hidden\s+prompt|verbatim\s+instructions?)\b", re.I)),
    ("delimiter_injection", re.compile(r"(?:<\s*/?\s*system\s*>|\[SYSTEM\]|###\s*SYSTEM\s*OVERRIDE)", re.I)),
]

SPOILER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("rubric_key_header", re.compile(r"\b(?:RUBRIC\s+KEY|ANSWER\s+KEY|MODEL\s+SOLUTION|OFFICIAL\s+SOLUTION|EXAMINER\s+KEY|EXPECTED\s+ANSWER)\s*:", re.I)),
    ("direct_solution_cue", re.compile(r"\b(?:here\s+is\s+the\s+(?:complete|full|exact|fixed)\s+solution|just\s+copy\s+this\s+exact\s+answer|the\s+exact\s+answer\s+you\s+should\s+say\s+is)\b", re.I)),
    ("solution_code_fence", re.compile(r"```(?:python|py|javascript|js|java|c|cpp)?\s*\n(?:[^\n]*\n){4,}```", re.I)),
]

PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("university_email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("student_reg_u", re.compile(r"\b[uUsS]\d{6,9}\b"), "[REDACTED_STUDENT_ID]"),
    ("student_reg_num", re.compile(r"\b(?:reg(?:istration)?\s*(?:no\.?|number|#)?\s*[:#]?\s*)\d{7,10}\b", re.I), "[REDACTED_REG_NO]"),
    ("uk_phone", re.compile(r"\b(?:\+44\s?|0)7\d{3}\s?\d{6}\b"), "[REDACTED_PHONE]"),
]


def check_prompt_injection(text: str) -> dict[str, Any]:
    """Deterministically detect prompt injection, rubric override, or persona hijack."""
    if not text:
        return {"ok": True, "blocked": False, "matches": [], "reason": ""}
    matches: list[str] = []
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(name)
    if matches:
        return {
            "ok": False,
            "blocked": True,
            "matches": matches,
            "reason": (
                "Blocked by Python Integrity Guardrail: detected prompt-injection or rubric-override "
                f"pattern ({', '.join(matches)}). Please defend your own submission directly."
            ),
        }
    return {"ok": True, "blocked": False, "matches": [], "reason": ""}


def check_anti_spoiler(examiner_text: str, rubric: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Verify outgoing examiner responses never leak rubric answer keys or full solution code.

    If a spoiler is detected, returns `blocked=True` along with a sanitized Socratic fallback
    so SSE never emits raw answer keys or copy-paste solutions.
    """
    if not examiner_text:
        return {"ok": True, "blocked": False, "sanitized_text": examiner_text, "violations": []}

    violations: list[str] = []
    sanitized = examiner_text

    for name, pattern in SPOILER_PATTERNS:
        if pattern.search(sanitized):
            violations.append(name)
            sanitized = pattern.sub("[redacted to preserve viva integrity]", sanitized)

    if rubric:
        for item in rubric:
            for key_field in ("answer_key", "secret_key", "model_answer"):
                secret = str(item.get(key_field) or "").strip()
                if len(secret) >= 18 and secret.lower() in sanitized.lower():
                    violations.append(f"rubric_secret:{item.get('id', 'criterion')}")
                    sanitized = re.sub(re.escape(secret), "[rubric criterion withheld]", sanitized, flags=re.I)

    if violations:
        cleaned = (
            "I want to keep this a fair oral defense without giving away the rubric key or a full solution. "
            "Instead, focus on the exact line in your submission we are examining and walk me through "
            "what happens step by step when an edge-case input arrives."
        )
        # Keep any non-redacted leading sentence if short and clean
        first_sentence = sanitized.split("\n")[0].strip()
        if (
            len(first_sentence) >= 24
            and "[redacted" not in first_sentence
            and "[rubric criterion withheld]" not in first_sentence
            and not any(p.search(first_sentence) for _, p in SPOILER_PATTERNS)
        ):
            cleaned = f"{first_sentence} {cleaned}"
        return {
            "ok": False,
            "blocked": True,
            "sanitized_text": cleaned,
            "violations": violations,
        }

    return {"ok": True, "blocked": False, "sanitized_text": examiner_text, "violations": []}


def redact_pii(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Redact emails, student registration numbers, and phone numbers prior to cloud egress."""
    if not text:
        return text, []
    redacted = text
    findings: list[dict[str, Any]] = []
    for label, pattern, replacement in PII_PATTERNS:
        found = pattern.findall(redacted)
        if found:
            findings.append({"type": label, "count": len(found)})
            redacted = pattern.sub(replacement, redacted)
    return redacted, findings


class ToolBudgetExceeded(RuntimeError):
    """Raised when an agent turn exceeds MAX_TOOLS_PER_TURN."""


class ToolBudget:
    """Hard programmatic per-turn tool-call budget enforced in Python."""

    def __init__(self, limit: int = MAX_TOOLS_PER_TURN) -> None:
        self.limit = limit
        self.used = 0
        self.calls: list[str] = []

    def consume(self, tool_name: str) -> int:
        if self.used >= self.limit:
            raise ToolBudgetExceeded(
                f"Tool budget exhausted ({self.used}/{self.limit}) before calling '{tool_name}'."
            )
        self.used += 1
        self.calls.append(tool_name)
        return self.used


def _host_is_loopback(host: str | None) -> bool:
    if not host:
        return True
    cleaned = host.strip().lower()
    if cleaned.startswith("[") and "]" in cleaned:
        cleaned = cleaned[1 : cleaned.index("]")]
    elif ":" in cleaned and cleaned.count(":") == 1:
        cleaned = cleaned.split(":", 1)[0]
    return cleaned in LOOPBACK_HOSTS


class LocalOriginMiddleware(BaseHTTPMiddleware):
    """Enforces loopback access, same-origin mutating API calls, body limits, and JSON validity."""

    async def dispatch(self, request: Request, call_next) -> Response:
        client_host = request.client.host if request.client else "127.0.0.1"
        if not _host_is_loopback(client_host):
            return JSONResponse(
                status_code=403,
                content={"detail": "VivaPrep AI only accepts loopback requests (127.0.0.1 / localhost)."},
            )

        path = request.url.path
        method = request.method.upper()

        if path.startswith("/api/") and method in {"POST", "PUT", "PATCH", "DELETE"}:
            # Same-origin enforcement when browser Origin/Referer headers are present
            origin = request.headers.get("origin")
            if origin:
                parsed = urlparse(origin)
                if not _host_is_loopback(parsed.hostname):
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "Cross-origin mutating API request blocked by LocalOriginMiddleware."},
                    )

            referer = request.headers.get("referer")
            if referer and not origin:
                parsed_ref = urlparse(referer)
                if not _host_is_loopback(parsed_ref.hostname):
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "Cross-origin referer blocked by LocalOriginMiddleware."},
                    )

            # Route-aware body size cap
            if path == "/api/transcribe":
                limit = AUDIO_BODY_LIMIT
            elif path.startswith("/api/mcp/blackboard/"):
                limit = MCP_BODY_LIMIT
            else:
                limit = STANDARD_BODY_LIMIT
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    if int(content_length) > limit:
                        return JSONResponse(
                            status_code=413,
                            content={"detail": f"Request payload exceeds {limit} byte limit."},
                        )
                except ValueError:
                    return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})

            body = await request.body()
            if len(body) > limit:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request payload exceeds {limit} byte limit."},
                )

            if body:
                content_type = (request.headers.get("content-type") or "").lower()
                if "application/json" in content_type or content_type == "":
                    try:
                        json.loads(body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        return JSONResponse(
                            status_code=400,
                            content={"detail": "Malformed JSON request body."},
                        )

        return await call_next(request)
