"""Teaching -> Learning -> Assessment helpers for VivaPrep AI.

Pure functions over persisted viva state. Everything here is a within-session rehearsal
heuristic: learning deltas are NOT lasting learning or validated authorship evidence, and the
synthetic baseline is a labelled illustration that is never mixed into real cohort counts.
Generated examiner questions are never counted as student evidence.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

WEAK_THRESHOLD = 70
DEFAULT_SCORE = 35
SYNTHETIC_PROFILE = (48, 56, 63, 71, 58)
SYNTHETIC_LABEL = "Synthetic rehearsal baseline: seeded illustration, not student data, excluded from real counts."


def criterion_key(criterion: dict[str, Any], index: int) -> str:
    return str(criterion.get("id") or f"R{index + 1}")


def student_evidence(messages: list[dict[str, Any]] | None) -> list[tuple[list[str], dict[str, Any]]]:
    """Return (criterion_ids, evidence) for every assessed, non-blocked student answer in order.

    A focused re-defense answer is tagged with `focus_criterion_id`; otherwise the answer is
    attributed to the criteria cited by the examiner message it directly followed.
    Turn numbers count every student message (matching complete_viva).
    """
    out: list[tuple[list[str], dict[str, Any]]] = []
    cited_ids: list[str] = []
    student_turn = 0
    for message in messages or []:
        role = message.get("role")
        if role == "examiner":
            cited_ids = [str(c) for c in (message.get("cited_rubric_ids") or [])]
        elif role == "student":
            student_turn += 1
            text = str(message.get("text") or "")
            if message.get("blocked") or not text.strip():
                continue
            tagged = message.get("focus_criterion_id")
            ids = [str(tagged)] if tagged else list(cited_ids)
            out.append((ids, {
                "turn_number": student_turn,
                "turn_id": message.get("id", ""),
                "quote": text,
                "quality": message.get("quality", "unassessed"),
            }))
    return out


def weakest_criterion(rubric: list[dict[str, Any]], scores: dict[str, Any]) -> tuple[int, dict[str, Any], int] | None:
    """Lowest-scoring criterion strictly below WEAK_THRESHOLD (first in rubric order on ties)."""
    best: tuple[int, dict[str, Any], int] | None = None
    for idx, crit in enumerate(rubric or []):
        score = int((scores or {}).get(criterion_key(crit, idx), DEFAULT_SCORE))
        if score < WEAK_THRESHOLD and (best is None or score < best[2]):
            best = (idx, crit, score)
    return best


def select_probe(analysis: dict[str, Any], turn_index: int) -> dict[str, Any]:
    """Probe for a turn index. The fallback has id 'default' and no real submission lines."""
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


def probe_lines(probe: dict[str, Any]) -> tuple[int, int] | None:
    """Real submission lines for a probe, or None when the probe is the fallback / has no line."""
    if probe.get("id") == "default":
        return None
    line_start = probe.get("line_start")
    if not isinstance(line_start, int) or isinstance(line_start, bool) or line_start < 1:
        return None
    line_end = probe.get("line_end")
    if not isinstance(line_end, int) or isinstance(line_end, bool) or line_end < line_start:
        line_end = line_start
    return line_start, line_end


def probe_symbol(probe: dict[str, Any]) -> str | None:
    """Named symbol for a probe: `symbol`, else the first of `symbols`, else None (never invented)."""
    symbol = probe.get("symbol")
    if symbol:
        return str(symbol)
    symbols = probe.get("symbols")
    if isinstance(symbols, list) and symbols and symbols[0]:
        return str(symbols[0])
    return None


def build_micro_study_card(
    assignment: dict[str, Any],
    criterion: dict[str, Any],
    criterion_id: str,
    score: int,
    probe: dict[str, Any],
) -> dict[str, Any]:
    """Study card built only from supplied rubric text, lecturer notes and real submission lines.

    When no real submission lines exist, focus_lines is [] and no line numbers are invented.
    """
    name = str(criterion.get("name") or criterion_id)
    criteria_text = str(criterion.get("criteria") or "").strip()
    notes: list[dict[str, str]] = []
    for idx, note in enumerate(assignment.get("lecture_notes") or []):
        if not isinstance(note, dict):
            continue
        text = str(note.get("text") or "").strip()
        if text:
            notes.append({
                "id": str(note.get("id") or f"N{idx + 1}"),
                "label": str(note.get("label") or ""),
                "text": text,
            })
    lines = probe_lines(probe)
    symbol = probe_symbol(probe)
    if lines:
        line_start, line_end = lines
        focus_lines = [line_start, line_end]
        where = f"lines {line_start}-{line_end}" + (f" (`{symbol}`)" if symbol else "")
        summary = (
            f"{name} is at {score}%, below the {WEAK_THRESHOLD}% focus line. Rehearse this criterion "
            f"against lines {line_start}-{line_end} of your submission before the focused re-defense."
        )
    else:
        focus_lines = []
        where = "your submission"
        summary = (
            f"{name} is at {score}%, below the {WEAK_THRESHOLD}% focus line. Rehearse this criterion "
            "against your submission before the focused re-defense. Submission line references are unavailable for this attempt."
        )
    if not notes:
        summary += " Lecturer notes are unavailable for this module."
    return {
        "criterion_id": criterion_id,
        "criterion_name": name,
        "before_score": int(score),
        "summary": summary,
        "focus_lines": focus_lines,
        "lecture_notes": notes,
        "question": f"Using {where}, explain in your own words: {criteria_text or name}",
    }


def study_card_for(
    assignment: dict[str, Any] | None,
    rubric_scores: dict[str, Any],
    analysis: dict[str, Any] | None,
    baseline: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Card for a viva response. Non-mutating.

    - Persisted baseline present: its saved card (rebuilt from the saved criterion only if the
      card is missing; the saved before_score is used, never a re-scored value).
    - No baseline: a preview for the current weakest criterion below WEAK_THRESHOLD, not persisted.
    Returns None when there is no assignment or no weak criterion.
    """
    if not assignment:
        return None
    rubric = assignment.get("rubric") or []
    if baseline:
        if isinstance(baseline.get("card"), dict):
            return baseline["card"]
        target = str(baseline.get("criterion_id") or "")
        for idx, crit in enumerate(rubric):
            if criterion_key(crit, idx) == target:
                probe = select_probe(analysis or {}, idx)
                return build_micro_study_card(
                    assignment, crit, target, int(baseline.get("before_score", 0)), probe
                )
        return None
    found = weakest_criterion(rubric, rubric_scores or {})
    if found is None:
        return None
    idx, crit, score = found
    cid = criterion_key(crit, idx)
    return build_micro_study_card(assignment, crit, cid, int(score), select_probe(analysis or {}, idx))


def build_learning_delta(
    baseline: dict[str, Any] | None,
    current_scores: dict[str, Any] | None,
    messages: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Within-session before -> after comparison for the persisted study target (percentage points)."""
    if not baseline:
        return []
    cid = str(baseline["criterion_id"])
    cutoff = int(baseline.get("student_turns_at_baseline", 0))
    before_score = int(baseline["before_score"])
    if cid not in (current_scores or {}):
        return []  # never invent an "after" score for a criterion that has no current score
    after_score = int(current_scores[cid])
    before_evidence: list[dict[str, Any]] = []
    after_evidence: list[dict[str, Any]] = []
    for ids, ev in student_evidence(messages):
        if cid not in ids:
            continue
        item = {"quote": ev["quote"], "turn_number": ev["turn_number"]}
        (before_evidence if ev["turn_number"] <= cutoff else after_evidence).append(item)
    return [{
        "criterion_id": cid,
        "criterion_name": str(baseline.get("criterion_name") or cid),
        "before": before_score,
        "after": after_score,
        "delta": after_score - before_score,
        "before_evidence": before_evidence,
        "after_evidence": after_evidence,
    }]


def build_cohort_analytics(
    vivas: list[dict[str, Any]],
    assignments: dict[str, dict[str, Any]],
    reviews: list[dict[str, Any]],
    synthetic: bool = False,
) -> dict[str, Any]:
    """Real cohort analytics. A viva counts only once it has at least one assessed student answer.

    Criteria are keyed by assignment + criterion id so identical ids (e.g. R1) from different
    modules are never merged. The synthetic baseline is returned separately and only when fewer
    than 3 real vivas exist and the caller asked for it.
    """
    cohort = [v for v in vivas if student_evidence(v.get("messages"))]
    buckets: dict[str, dict[str, Any]] = {}
    for viva in cohort:
        assignment = assignments.get(viva.get("assignment_id", ""))
        if not assignment:
            continue
        scores = viva.get("rubric_scores") or {}
        for idx, crit in enumerate(assignment.get("rubric") or []):
            cid = criterion_key(crit, idx)
            key = f"{assignment['id']}:{cid}"
            bucket = buckets.setdefault(key, {
                "criterion_id": key,
                "criterion_name": f"{assignment.get('course_code', '')} · {crit.get('name') or cid}",
                "_sum": 0.0,
                "student_count": 0,
            })
            bucket["_sum"] += float(scores.get(cid, DEFAULT_SCORE))
            bucket["student_count"] += 1

    criteria = [
        {
            "criterion_id": b["criterion_id"],
            "criterion_name": b["criterion_name"],
            "average_score": round(b["_sum"] / b["student_count"], 1),
            "student_count": b["student_count"],
        }
        for b in buckets.values()
    ]
    struggling = sorted(
        (c for c in criteria if c["average_score"] < WEAK_THRESHOLD),
        key=lambda c: c["average_score"],
    )[:3]
    pause_counts = Counter(str(r.get("reason_code") or "unknown") for r in reviews)
    guardrail_blocks = sum(
        1 for v in vivas for m in (v.get("messages") or []) if m.get("blocked")
    )
    cohort_size = len(cohort)
    if struggling:
        focus = (
            f"Next lecture focus: {struggling[0]['criterion_name']} "
            f"(cohort average {struggling[0]['average_score']}%). Rehearse with a Socratic follow-up before judging mastery."
        )
    elif cohort_size:
        focus = f"No criterion averages below {WEAK_THRESHOLD}% across {cohort_size} real viva(s); keep monitoring."
    else:
        focus = "Not enough real student evidence yet to recommend a focus."

    synthetic_available = cohort_size < 3
    synthetic_enabled = bool(synthetic) and synthetic_available
    synthetic_baseline = None
    if synthetic_enabled:
        synthetic_criteria: list[dict[str, Any]] = []
        for assignment in assignments.values():
            for idx, crit in enumerate(assignment.get("rubric") or []):
                cid = criterion_key(crit, idx)
                synthetic_criteria.append({
                    "criterion_id": f"{assignment['id']}:{cid}",
                    "criterion_name": f"{assignment.get('course_code', '')} · {crit.get('name') or cid}",
                    "average_score": SYNTHETIC_PROFILE[len(synthetic_criteria) % len(SYNTHETIC_PROFILE)],
                    "student_count": 0,
                })
        synthetic_baseline = {
            "label": SYNTHETIC_LABEL,
            "is_synthetic": True,
            "criteria": synthetic_criteria,
        }

    return {
        "cohort_size": cohort_size,
        "synthetic_available": synthetic_available,
        "synthetic_enabled": synthetic_enabled,
        "criteria": [{k: c[k] for k in ("criterion_id", "criterion_name", "average_score", "student_count")} for c in criteria],
        "top_struggling_criteria": struggling,
        "hitl_pause_reasons": [{"reason": r, "count": n} for r, n in pause_counts.items()],
        "guardrail_blocks": guardrail_blocks,
        "recommended_focus": focus,
        "synthetic_baseline": synthetic_baseline,
    }
