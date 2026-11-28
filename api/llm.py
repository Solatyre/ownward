"""Multi-Tier Live AI Engine for VivaPrep AI.

Tier 1 — Cloud API (httpx, 12s timeout, PII-redacted before egress):
  - OpenAI    (`OPENAI_API_KEY`, default `gpt-4o-mini` / `OPENAI_MODEL`)
  - Gemini    (`GEMINI_API_KEY`, default `gemini-2.5-flash` / `GEMINI_MODEL`)
  - Anthropic (`ANTHROPIC_API_KEY`, default `claude-haiku-4-5` / `ANTHROPIC_MODEL`)
Tier 2 — Connected Local CLI (explicit opt-in `engine_preference == "cli"`):
  - `claude -p --model haiku` with strict 15s timeout & automatic fallback to Tier 3.
Tier 3 — Smart Structural Viva Engine (ALWAYS works with 0 API keys & 0 latency hiccups):
  - Grounded directly in `api/analyzer.py` AST/essay probes, student's actual symbols,
    line numbers, rubric criteria, and active pedagogical mode.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

import httpx

from api.guardrails import redact_pii

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_LOADED = False

LOCAL_PROVIDER = "smart_structural"
CLOUD_PROVIDERS = ("openai", "gemini", "anthropic")
CONFIGURABLE_PROVIDERS = (LOCAL_PROVIDER, *CLOUD_PROVIDERS)
_PROVIDER_ENV_KEYS = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
_PROVIDER_MODEL_ENV = {"openai": "OPENAI_MODEL", "gemini": "GEMINI_MODEL", "anthropic": "ANTHROPIC_MODEL"}
_PROVIDER_DEFAULT_MODELS = {"openai": "gpt-4o-mini", "gemini": "gemini-2.5-flash", "anthropic": "claude-haiku-4-5"}
_PROVIDER_LABELS = {"openai": "OpenAI", "gemini": "Gemini", "anthropic": "Anthropic"}

# Session-only provider selection and bring-your-own keys. Memory only: never written to
# os.environ, .env, SQLite, logs or any response. Guarded by a lock for thread safety.
_SESSION_LOCK = threading.Lock()
_SESSION_SELECTED: str | None = None
_SESSION_KEYS: dict[str, str] = {}


def set_session_provider(provider: str, api_key: str | None = None) -> str | None:
    """Select the provider for this server session.

    Local selection forces the local engine even when .env keys exist. A cloud selection needs a
    key: the supplied session key, or the configured environment key. Returns the key source
    ("session" | "environment") for cloud providers, None for local. Raises ValueError without
    echoing any key material.
    """
    global _SESSION_SELECTED
    if provider not in CONFIGURABLE_PROVIDERS:
        raise ValueError("Unsupported provider.")
    if provider == LOCAL_PROVIDER:
        with _SESSION_LOCK:
            _SESSION_SELECTED = LOCAL_PROVIDER
        return None
    load_env_file()
    with _SESSION_LOCK:
        if api_key:
            _SESSION_KEYS[provider] = api_key
        has_session = bool(_SESSION_KEYS.get(provider))
        has_env = bool(os.environ.get(_PROVIDER_ENV_KEYS[provider], "").strip())
        if not has_session and not has_env:
            raise ValueError(
                f"No API key is available for {_PROVIDER_LABELS[provider]}. Supply one for this session "
                f"or set {_PROVIDER_ENV_KEYS[provider]} in the server environment."
            )
        _SESSION_SELECTED = provider
    return "session" if has_session else "environment"


def session_snapshot() -> dict[str, Any]:
    """Thread-safe copy of the session selection and keys (callers must never log or echo keys)."""
    with _SESSION_LOCK:
        return {"selected": _SESSION_SELECTED, "keys": dict(_SESSION_KEYS)}


def _key_for(provider: str, snap: dict[str, Any]) -> tuple[str, str]:
    """Return (key, source) with source 'session', 'environment' or '' when no key is usable."""
    session_key = snap["keys"].get(provider, "")
    if session_key:
        return session_key, "session"
    env_key = os.environ.get(_PROVIDER_ENV_KEYS[provider], "").strip()
    if env_key:
        return env_key, "environment"
    return "", ""


def _model_for(provider: str) -> str:
    return os.environ.get(_PROVIDER_MODEL_ENV[provider], "").strip() or _PROVIDER_DEFAULT_MODELS[provider]


def load_env_file() -> None:
    """Safely load .env into os.environ (without overwriting existing vars or leaking values)."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    env_path = PROJECT_ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val and not os.environ.get(key):
                os.environ[key] = val
    except OSError:
        pass


def get_engine_status() -> dict[str, Any]:
    """Return configured/selected AI engine metadata. Never includes API keys, only key sources."""
    load_env_file()
    snap = session_snapshot()
    selected = snap["selected"]
    key_sources = {p: (_key_for(p, snap)[1] or "missing") for p in CLOUD_PROVIDERS}

    available: list[str] = [p for p in CLOUD_PROVIDERS if key_sources[p] != "missing"]
    available.append(LOCAL_PROVIDER)
    if shutil.which("claude"):
        available.append("cli")

    if selected == LOCAL_PROVIDER:
        active_engine = LOCAL_PROVIDER
    elif selected in CLOUD_PROVIDERS and key_sources[selected] != "missing":
        active_engine = selected
    else:
        active_engine = next((p for p in CLOUD_PROVIDERS if key_sources[p] != "missing"), LOCAL_PROVIDER)

    if active_engine == LOCAL_PROVIDER:
        active_model = "ast-rubric-structural-v1"
        tier = 3
    else:
        active_model = _model_for(active_engine)
        tier = 1

    if active_engine == LOCAL_PROVIDER:
        label = ("Smart AST Structural Examiner (selected for this session)" if selected == LOCAL_PROVIDER
                 else "Smart AST Structural Examiner")
    else:
        label = f"{_PROVIDER_LABELS[active_engine]} configured — awaiting a live response"

    return {
        "ai_engine": f"{active_engine}:{active_model}",
        "active_provider": active_engine,
        "active_model": active_model,
        "tier": tier,
        "available_engines": available,
        "configured_provider": active_engine,
        "configured_model": active_model,
        "selected_provider": selected,
        "selection_source": "session" if selected else "default",
        "key_sources": key_sources,
        "last_generation": None,
        "status_basis": "configuration_only",
        "label": label,
    }


def clean_examiner_text(text: str) -> str:
    """Keep rubric IDs in structured citations, not in spoken student-facing prose."""
    text = re.sub(r"\[R\d+\s*:\s*([^\]]+)\]", r"\1", text)
    text = re.sub(r"\[R\d+\]", "", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _mode_instructions(mode: str) -> str:
    mapping = {
        "warmup_ownership": (
            "Mode: Ownership Warm-Up. Be warm, academic, and specific. Anchor on the highlighted lines "
            "and symbols in the student's submission and ask them to walk through their design decision "
            "in their own words."
        ),
        "socratic_deep_dive": (
            "Mode: Socratic Deep-Dive. Acknowledge what the student got right, then pinpoint the exact "
            "line, invariant, or claim they have not yet proved, asking one crisp Socratic follow-up."
        ),
        "devils_advocate": (
            "Mode: Devil's Advocate. Praise their clear ownership briefly, then challenge them with a "
            "concrete adversarial edge case, complexity stress-test, or strong counter-argument tied "
            "directly to their submission lines."
        ),
        "supportive_scaffold": (
            "Mode: Supportive Scaffold. Lower cognitive load and anxiety. Break the problem into one "
            "small, concrete micro-step on the highlighted line WITHOUT revealing the rubric key or "
            "writing the solution."
        ),
    }
    return mapping.get(mode, mapping["socratic_deep_dive"])


def _build_cloud_prompt(context: dict[str, Any]) -> tuple[str, str, int]:
    """Construct PII-redacted system & user prompts for Tier 1 / Tier 2 engines."""
    mode = context.get("mode", "warmup_ownership")
    assignment = context.get("assignment", {})
    probe = context.get("probe", {})
    evaluation = context.get("evaluation") or {}
    rubric = assignment.get("rubric", [])
    lecturer_guidance = context.get("lecturer_guidance") or ""

    rubric_lines = "\n".join(
        f"- [{r.get('id')}] {r.get('name')} ({r.get('weight', 25)}%): {r.get('criteria')}"
        for r in rubric
    )
    system_prompt = (
        "You are VivaPrep AI, a fair, rigorous UK university oral & code-defense viva examiner. "
        f"{_mode_instructions(mode)}\n"
        "STRICT RULES:\n"
        "1. Reference exact line numbers and real identifiers/claims from the student's submission.\n"
        "2. NEVER leak any rubric answer key, model solution, or multi-line replacement code.\n"
        "3. Ask ONE focused, answerable oral viva question in 3-5 crisp sentences.\n"
        "4. Speak like a warm, sharp UK university lecturer: natural British English, no hype or formulaic praise.\n"
        "5. Never print internal rubric tags such as [R2: ...], mode labels, or agent instructions. "
        "Rubric and line references are displayed separately as citation chips. "
        "Use inline backticks for identifiers and occasional bold emphasis only; no headings or code fences. "
        "Do not claim authorship is proven by a good answer."
    )

    raw_user = (
        f"Course: {assignment.get('course_code')} — {assignment.get('title')}\n"
        f"Rubric Criteria:\n{rubric_lines}\n\n"
        f"Focus Lines L{probe.get('line_start', 1)}-L{probe.get('line_end', 1)}:\n"
        f"{probe.get('snippet', '')}\n\n"
        f"Student's Latest Defense:\n{context.get('student_answer') or '(Opening viva question)'}\n\n"
        f"Structural Verification Summary: {evaluation.get('quality', 'opening')}; "
        f"Grounded symbols: {', '.join(evaluation.get('grounded_symbols', [])) or 'none yet'}; "
        f"Gaps: {'; '.join(evaluation.get('unverified_gaps', [])) or 'none'}.\n"
    )
    focus = context.get("focus_criterion")
    if focus:
        raw_user += (
            f"\nTarget criterion for THIS question: [{focus.get('id')}] {focus.get('name')} — {focus.get('criteria')}\n"
            "Ask exactly one question that tests this target criterion on the focus lines. "
            "Do not switch to other criteria.\n"
        )
    if lecturer_guidance:
        raw_user += f"\nLecturer HITL Guidance to incorporate directly: {lecturer_guidance}\n"

    redacted_user, findings = redact_pii(raw_user)
    redacted_count = sum(item["count"] for item in findings)
    return system_prompt, redacted_user, redacted_count


def _call_openai(system_prompt: str, user_prompt: str, api_key: str) -> tuple[str, str]:
    model = _model_for("openai")
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0.4,
            "max_tokens": 260,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=12.0,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["choices"][0]["message"]["content"].strip()
    return text, model


def _call_gemini(system_prompt: str, user_prompt: str, api_key: str) -> tuple[str, str]:
    model = _model_for("gemini")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    resp = httpx.post(
        url,
        params={"key": api_key},
        headers={"Content-Type": "application/json"},
        json={
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 280},
        },
        timeout=12.0,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    return text, model


def _call_anthropic(system_prompt: str, user_prompt: str, api_key: str) -> tuple[str, str]:
    model = _model_for("anthropic")
    resp = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": 260,
            "temperature": 0.4,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        },
        timeout=12.0,
    )
    resp.raise_for_status()
    data = resp.json()
    text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text").strip()
    return text, model


def _call_local_cli(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    cli = shutil.which("claude")
    if not cli:
        raise RuntimeError("Local claude CLI not installed")
    combined = f"{system_prompt}\n\n---\n{user_prompt}"
    proc = subprocess.run(
        [cli, "-p", "--model", "haiku", combined],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    text = proc.stdout.strip()
    if not text:
        raise RuntimeError("Empty output from claude CLI")
    return text, "claude-cli-haiku"


def _ask_clause(text: Any) -> str:
    """Make a probe focus phrase read naturally after 'please' / 'could you' / 'can you'.

    Drops trailing sentence punctuation (the caller adds its own), and lower-cases a leading
    capital unless the first two letters are both capitals (acronyms such as 'API' stay intact).
    """
    phrase = str(text or "").strip().rstrip(".?!;:").strip()
    if not phrase:
        return "walk me through your reasoning"
    if len(phrase) > 1 and phrase[0].isupper() and phrase[1].islower():
        return phrase[0].lower() + phrase[1:]
    if len(phrase) == 1 and phrase.isupper():
        return phrase.lower()
    return phrase


def _generate_smart_structural(context: dict[str, Any]) -> str:
    """Tier 3: Rich, submission-grounded oral viva response engine (0 keys, 0 latency hiccups)."""
    mode = context.get("mode", "warmup_ownership")
    assignment = context.get("assignment", {})
    analysis = context.get("analysis", {})
    probe = context.get("probe") or {}
    evaluation = context.get("evaluation") or {}
    rubric = assignment.get("rubric", [])
    notes = assignment.get("lecture_notes", [])
    student_name = (context.get("student_name") or "there").split()[0]
    lecturer_guidance = (context.get("lecturer_guidance") or "").strip()
    is_opening = bool(context.get("is_opening"))

    course_code = assignment.get("course_code", "LAB")
    title = assignment.get("title", "this submission")
    line_start = probe.get("line_start", 1)
    line_end = probe.get("line_end", line_start)
    line_ref = f"line {line_start}" if line_start == line_end else f"lines {line_start}-{line_end}"
    symbol = probe.get("symbol") or "your main logic"
    focus_prompt = _ask_clause(probe.get("question_focus") or f"walk through `{symbol}` at {line_ref}")
    challenge = str(probe.get("edge_case_challenge") or (
        f"Suppose an adversarial boundary input hits `{symbol}` at {line_ref} — how does your logic hold up?"
    )).strip()

    focus_criterion = context.get("focus_criterion")
    if focus_criterion:
        crit = focus_criterion
    else:
        crit = rubric[min(context.get("turn_number", 0), max(0, len(rubric) - 1))] if rubric else {
            "id": "R1", "name": "Conceptual Mastery", "criteria": "Explain design choices accurately."
        }
    crit_label = str(crit.get('name', 'the assessment criteria')).lower()
    note_hint = f" (see course note `{notes[0].get('label')}`)" if notes else ""

    if lecturer_guidance:
        return (
            f"Welcome back, {student_name} — your lecturer has reviewed our checkpoint and asked us to "
            f"return to `{symbol}` at {line_ref}. "
            f"Here's their suggestion: {lecturer_guidance} "
            "Take your time; talk me through your reasoning."
        )

    if is_opening:
        kind = analysis.get("kind", "code")
        if kind == "essay":
            cit_list = analysis.get("citations") or []
            cit_str = f", including your reference to {', '.join(cit_list[:2])}" if cit_list else ""
            return (
                f"Welcome to your {course_code} oral viva, {student_name}. I have reviewed your brief for "
                f"{title}{cit_str}. "
                f"Let's begin with {line_ref}: "
                f"could you {focus_prompt}?"
            )
        return (
            f"Welcome, {student_name}. Let's talk through your {course_code} submission together. "
            f"We'll start with `{symbol}` at {line_ref}: "
            f"please {focus_prompt}."
        )

    follow_up = _follow_up(mode, evaluation, probe, symbol, line_ref, focus_prompt, challenge,
                           note_hint, student_name, crit_label)
    if focus_criterion:
        # Focused re-defense: name the target criterion explicitly before asking about it.
        return f"Let's focus on the {crit_label} criterion. {follow_up}"
    return follow_up


def _follow_up(
    mode: str, evaluation: dict[str, Any], probe: dict[str, Any], symbol: str, line_ref: str,
    focus_prompt: str, challenge: str, note_hint: str, student_name: str, crit_label: str,
) -> str:
    grounded = evaluation.get("grounded_symbols") or []
    reasoning = evaluation.get("reasoning_hits") or []
    grounded_str = ", ".join(f"`{s}`" for s in grounded[:3])

    if mode == "devils_advocate":
        ack = (
            f"Thank you — you've linked your explanation to {grounded_str}"
            if grounded_str
            else "Thank you — that gives us a clear explanation to examine"
        )
        if reasoning:
            ack += f" and connected it to `{reasoning[0]}`"
        return (
            f"{ack}. Let's test that reasoning at {line_ref}. "
            f"{challenge}"
        )

    if mode == "socratic_deep_dive":
        ack = (
            f"You're on the right track referencing {grounded_str}, "
            if grounded_str
            else "You've captured the high-level intuition, "
        )
        return (
            f"{ack}and I'd like to understand the mechanism at {line_ref} a little more precisely. "
            f"Look closely at `{symbol}` ({line_ref}){note_hint}: can you {focus_prompt}?"
        )

    if mode == "supportive_scaffold":
        snippet_first = (probe.get("snippet") or "").splitlines()
        line_preview = snippet_first[0] if snippet_first else f"{line_ref} (`{symbol}`)"
        return (
            f"No problem at all, {student_name} — let's slow down and break this into one small step "
            f"together. Look at `{line_preview}`: "
            f"in plain English, what single job does `{symbol}` perform before moving to the next line, "
            f"and what simple test input could we trace through it together?"
        )

    return (
        f"Let's examine `{symbol}` at {line_ref} under {crit_label}: "
        f"could you {focus_prompt}?"
    )


def generate_examiner_turn(context: dict[str, Any], engine_preference: str = "auto") -> dict[str, Any]:
    """Generate an examiner turn across Tier 1 (Cloud), Tier 2 (Local CLI), or Tier 3 (Smart Structural)."""
    load_env_file()
    snap = session_snapshot()
    pref = (engine_preference or "auto").strip().lower()
    # Session selection: local forces the local engine (even with .env keys); a cloud selection
    # is the default for "auto". An explicit request preference otherwise wins.
    if snap["selected"] == LOCAL_PROVIDER and pref in ("auto", "", *CLOUD_PROVIDERS):
        pref = LOCAL_PROVIDER
    elif snap["selected"] in CLOUD_PROVIDERS and pref in ("auto", ""):
        pref = snap["selected"]
    probe = context.get("probe") or {}
    assignment = context.get("assignment") or {}
    rubric = assignment.get("rubric") or []
    notes = assignment.get("lecture_notes") or []

    focus_lines = [int(probe.get("line_start", 1)), int(probe.get("line_end", probe.get("line_start", 1)))]
    turn_idx = int(context.get("turn_number", 0))
    focus_criterion = context.get("focus_criterion")
    if focus_criterion:
        cited_rubric_ids = [str(focus_criterion.get("id"))]
    else:
        cited_rubric_ids = [rubric[min(turn_idx, len(rubric) - 1)]["id"]] if rubric else []
    cited_notes = [notes[0]["label"]] if notes else []

    engine_used = "smart_structural"
    model_used = "ast-rubric-structural-v1"
    pii_redacted_count = 0
    fallback_reason = ""
    text = ""

    # Determine attempt order
    cloud_order: list[str] = []
    if pref in CLOUD_PROVIDERS:
        cloud_order = [pref]
    elif pref == "auto":
        cloud_order = list(CLOUD_PROVIDERS)
    # Only providers with a usable key (session or environment) may be contacted.
    keyed_order = [p for p in cloud_order if _key_for(p, snap)[0]]
    if pref in CLOUD_PROVIDERS and not keyed_order:
        fallback_reason = f"{pref}_no_key"

    if keyed_order:
        sys_p, usr_p, pii_redacted_count = _build_cloud_prompt(context)
        for provider in keyed_order:
            api_key, _source = _key_for(provider, snap)
            try:
                if provider == "openai":
                    text, model_used = _call_openai(sys_p, usr_p, api_key)
                elif provider == "gemini":
                    text, model_used = _call_gemini(sys_p, usr_p, api_key)
                else:
                    text, model_used = _call_anthropic(sys_p, usr_p, api_key)
                engine_used = provider
                break
            except Exception as exc:  # noqa: BLE001 — safe fallback; exception text may contain URLs/keys, so only the type is kept
                fallback_reason = f"{provider}_fallback:{type(exc).__name__}"

    if not text and pref == "cli":
        sys_p, usr_p, pii_redacted_count = _build_cloud_prompt(context)
        try:
            text, model_used = _call_local_cli(sys_p, usr_p)
            engine_used = "cli"
        except Exception as exc:  # noqa: BLE001
            fallback_reason = f"cli_fallback:{type(exc).__name__}"

    if not text:
        text = _generate_smart_structural(context)
        engine_used = "smart_structural"
        model_used = "ast-rubric-structural-v1"

    return {
        "text": clean_examiner_text(text),
        "mode": context.get("mode", "warmup_ownership"),
        "focus_lines": focus_lines,
        "cited_rubric_ids": cited_rubric_ids,
        "cited_notes": cited_notes,
        "engine_used": engine_used,
        "model_used": model_used,
        "pii_redacted_count": pii_redacted_count,
        "fallback_reason": fallback_reason,
    }
