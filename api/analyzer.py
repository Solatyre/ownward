"""Real Python AST + JS/Essay structural analyzer and defense evaluator for VivaPrep AI.

Inspects the student's actual submitted code or essay to extract concrete functions, loops,
conditionals, line ranges, edge-case hazards, and essay claims — then evaluates each student
defense turn against those real submission symbols and rubric criteria.
"""

from __future__ import annotations

import ast
import re
from typing import Any

REASONING_KEYWORDS = {
    "because", "therefore", "since", "so that", "prevents", "guarantees", "ensures",
    "invariant", "complexity", "log", "o(log", "o(n", "o(v", "o((v", "linear", "logarithmic",
    "boundary", "edge case", "empty", "single", "duplicate", "sorted", "unsorted",
    "terminate", "termination", "infinite", "overflow", "underflow", "off-by-one",
    "halves", "midpoint", "priority", "heap", "heapq", "dijkstra", "visited", "stale",
    "negative", "weight", "graph", "queue", "bitmask", "shift", "bitwise", "atomic",
    "interrupt", "race", "mask", "register", "pin", "volatile", "flag", "debounce",
    "statute", "statutory", "article", "section", "gdpr", "eu ai act", "qaa",
    "proportionate", "transparency", "due process", "counter-argument", "however",
    "trade-off", "tradeoff", "audit", "human oversight", "appeal", "bias", "equity",
}

EVASIVE_PATTERNS = [
    re.compile(r"\b(?:i\s+don'?t\s+know|not\s+sure|no\s+idea|dunno|pass|skip)\b", re.I),
    re.compile(r"\b(?:it\s+just\s+works|looks?\s+(?:fine|good|right)|standard\s+code|normal\s+(?:loop|function|code))\b", re.I),
    re.compile(r"\b(?:copied|copy[- ]?pasted|found\s+online|chatgpt|gpt|ai\s+wrote|friend\s+wrote|stack\s*overflow)\b", re.I),
    re.compile(r"\b(?:whatever|something\s+like\s+that|basically\s+does\s+the\s+thing|does\s+its\s+job)\b", re.I),
]

EDGE_CASE_KEYWORDS = {
    "empty", "none", "null", "zero", "negative", "duplicate", "single", "boundary",
    "overflow", "off-by-one", "unsorted", "disconnected", "cycle", "stale", "race",
    "mask", "0xff", "8-bit", "high-risk", "appeal", "false positive", "exemption",
    "counter-argument", "criticism", "limitation", "edge case", "worst case", "best case",
}


def _extract_snippet(lines: list[str], start: int, end: int, max_lines: int = 4) -> str:
    s = max(1, start)
    e = min(len(lines), max(s, min(end, s + max_lines - 1)))
    return "\n".join(f"L{idx}: {lines[idx - 1]}" for idx in range(s, e + 1))


def _analyze_python(code: str) -> dict[str, Any]:
    lines = code.splitlines()
    tree = ast.parse(code)

    functions: list[dict[str, Any]] = []
    loops: list[dict[str, Any]] = []
    conditionals: list[dict[str, Any]] = []
    variables: set[str] = set()
    calls: set[str] = set()
    probes: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if len(node.id) >= 2 and node.id not in {"True", "False", "None"}:
                variables.add(node.id)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.add(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.add(node.func.attr)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            args = [a.arg for a in node.args.args]
            fn_info = {
                "name": node.name,
                "args": args,
                "line_start": node.lineno,
                "line_end": end_ln,
                "has_return": any(isinstance(n, ast.Return) for n in ast.walk(node)),
            }
            functions.append(fn_info)
            probes.append({
                "id": f"fn_{node.name}_{node.lineno}",
                "kind": "function",
                "symbol": node.name,
                "line_start": node.lineno,
                "line_end": min(end_ln, node.lineno + 3),
                "snippet": _extract_snippet(lines, node.lineno, min(end_ln, node.lineno + 3)),
                "question_focus": (
                    f"walk through how `{node.name}({', '.join(args)})` (lines {node.lineno}-{end_ln}) "
                    "transforms its inputs and why you structured it this way"
                ),
                "edge_case_challenge": _infer_python_challenge(code, node.name, node.lineno, end_ln),
                "symbols": [node.name, *args],
            })
        elif isinstance(node, (ast.While, ast.For)):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            loop_kind = "while" if isinstance(node, ast.While) else "for"
            cond_src = ast.unparse(node.test) if isinstance(node, ast.While) else ast.unparse(node.iter)
            loop_info = {
                "kind": loop_kind,
                "condition": cond_src,
                "line_start": node.lineno,
                "line_end": end_ln,
            }
            loops.append(loop_info)
            probes.append({
                "id": f"loop_{loop_kind}_{node.lineno}",
                "kind": "loop",
                "symbol": cond_src,
                "line_start": node.lineno,
                "line_end": min(end_ln, node.lineno + 4),
                "snippet": _extract_snippet(lines, node.lineno, min(end_ln, node.lineno + 4)),
                "question_focus": (
                    f"explain the loop invariant and termination guarantee of `{loop_kind} {cond_src}` "
                    f"on line {node.lineno}"
                ),
                "edge_case_challenge": _infer_loop_challenge(loop_kind, cond_src, code, node.lineno),
                "symbols": re.findall(r"[A-Za-z_][A-Za-z0-9_]*", cond_src),
            })
        elif isinstance(node, ast.If):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            cond_src = ast.unparse(node.test)
            conditionals.append({
                "condition": cond_src,
                "line_start": node.lineno,
                "line_end": end_ln,
            })
            if len(probes) < 8:
                probes.append({
                    "id": f"branch_{node.lineno}",
                    "kind": "conditional",
                    "symbol": cond_src,
                    "line_start": node.lineno,
                    "line_end": min(end_ln, node.lineno + 2),
                    "snippet": _extract_snippet(lines, node.lineno, min(end_ln, node.lineno + 2)),
                    "question_focus": (
                        f"justify the branch condition `if {cond_src}` on line {node.lineno} "
                        "and what breaks if that comparison were relaxed or inverted"
                    ),
                    "edge_case_challenge": (
                        f"Suppose an adversarial input hits the exact boundary of `if {cond_src}` on line {node.lineno} "
                        "— does your branch still preserve correctness without off-by-one or silent state drift?"
                    ),
                    "symbols": re.findall(r"[A-Za-z_][A-Za-z0-9_]*", cond_src),
                })

    # Detect domain-specific structures for rich viva probing
    features: list[str] = []
    lower = code.lower()
    if "// 2" in code or "mid" in variables:
        features.append("binary_search_partition")
    if "heapq" in calls or "heappop" in calls or "heappush" in calls:
        features.append("priority_queue_graph")
    if any(op in code for op in ("<<", ">>", "&", "|", "^", "~")):
        features.append("bitmask_embedded")
    if "dict" in calls or "set" in calls or "{" in code:
        features.append("hash_or_graph_state")

    # Prioritize probes: main function -> main loop -> key conditional
    probes.sort(key=lambda p: (0 if p["kind"] == "function" else (1 if p["kind"] == "loop" else 2), p["line_start"]))

    if not probes:
        probes.append({
            "id": "script_root",
            "kind": "block",
            "symbol": "main_logic",
            "line_start": 1,
            "line_end": min(len(lines), 4),
            "snippet": _extract_snippet(lines, 1, min(len(lines), 4)),
            "question_focus": "walk through the control flow in lines 1-4 and explain its time complexity",
            "edge_case_challenge": "What happens if the input collection is empty or contains unexpected values?",
            "symbols": sorted(list(variables))[:8],
        })

    return {
        "kind": "code",
        "language": "python",
        "ast_valid": True,
        "line_count": len(lines),
        "functions": functions,
        "loops": loops,
        "conditionals": conditionals,
        "variables": sorted(variables),
        "calls": sorted(calls),
        "features": features,
        "probes": probes[:6],
        "summary": (
            f"Parsed Python AST ({len(lines)} lines, {len(functions)} function(s), "
            f"{len(loops)} loop(s), {len(conditionals)} branch(es))."
        ),
    }


def _infer_python_challenge(code: str, fn_name: str, start: int, end: int) -> str:
    low = code.lower()
    if "mid" in low and ("low" in low or "left" in low):
        return (
            f"Devil's Advocate on `{fn_name}` (L{start}-L{end}): what happens if the input array contains "
            "duplicate keys, is empty, or is NOT sorted? And what breaks if `while low <= high` is changed to `low < high`?"
        )
    if "heappop" in low or "dijkstra" in low or "dist" in low:
        return (
            f"Devil's Advocate on `{fn_name}` (L{start}-L{end}): what happens if the graph contains a negative edge weight "
            "or a disconnected target node, and why must stale entries popped from the heap be skipped?"
        )
    if "<<" in code or "&" in code or "mask" in low or "irq" in low or "gpio" in low:
        return (
            f"Devil's Advocate on `{fn_name}` (L{start}-L{end}): what happens if an out-of-range pin index (>= 8) is passed, "
            "or if two interrupts fire concurrently during a read-modify-write on the register bitmask?"
        )
    return (
        f"Devil's Advocate on `{fn_name}` (L{start}-L{end}): suppose an adversarial test passes an empty input, "
        "extreme boundary values, or duplicate entries — where could your current logic fail or degrade in complexity?"
    )


def _infer_loop_challenge(loop_kind: str, cond_src: str, code: str, lineno: int) -> str:
    low = code.lower()
    if "<=" in cond_src and ("low" in cond_src or "left" in cond_src):
        return (
            f"On line {lineno} (`{loop_kind} {cond_src}`), if we pass a 1-element list `[target]` or update "
            "`low = mid` instead of `low = mid + 1`, can the loop hang infinitely? Prove why or why not."
        )
    if "heap" in low or "queue" in low or "pq" in low:
        return (
            f"In `{loop_kind} {cond_src}` (L{lineno}), how many times can the same vertex be pushed onto the priority queue "
            "in a dense graph, and what is the resulting worst-case Big-O time complexity?"
        )
    return (
        f"In `{loop_kind} {cond_src}` (L{lineno}), prove that the loop strictly makes progress toward termination "
        "on every iteration — even under adversarial or empty inputs."
    )


def _analyze_generic_code(code: str, language: str) -> dict[str, Any]:
    lines = code.splitlines()
    functions: list[dict[str, Any]] = []
    loops: list[dict[str, Any]] = []
    conditionals: list[dict[str, Any]] = []
    probes: list[dict[str, Any]] = []
    variables: set[str] = set()

    fn_re = re.compile(r"\b(?:function\s+|def\s+|(?:public|private|static)\s+\w+\s+)([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)")
    loop_re = re.compile(r"\b(for|while)\s*\(?([^:{)]+)")
    if_re = re.compile(r"\b(?:if|elif)\s*\(?([^:{)]+)")

    for idx, line in enumerate(lines, start=1):
        for tok in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b", line):
            if tok not in {"function", "return", "const", "let", "var", "while", "for", "else", "true", "false"}:
                variables.add(tok)
        m_fn = fn_re.search(line)
        if m_fn:
            name, args = m_fn.group(1), m_fn.group(2)
            functions.append({"name": name, "args": [a.strip() for a in args.split(",") if a.strip()], "line_start": idx, "line_end": min(len(lines), idx + 6)})
            probes.append({
                "id": f"fn_{name}_{idx}",
                "kind": "function",
                "symbol": name,
                "line_start": idx,
                "line_end": min(len(lines), idx + 3),
                "snippet": _extract_snippet(lines, idx, idx + 3),
                "question_focus": f"walk through `{name}` starting on line {idx} and explain your key design choices",
                "edge_case_challenge": f"How does `{name}` (L{idx}) behave on empty, null, or boundary inputs?",
                "symbols": [name],
            })
        m_lp = loop_re.search(line)
        if m_lp:
            loops.append({"kind": m_lp.group(1), "condition": m_lp.group(2).strip(), "line_start": idx, "line_end": min(len(lines), idx + 4)})
            probes.append({
                "id": f"loop_{idx}",
                "kind": "loop",
                "symbol": m_lp.group(2).strip(),
                "line_start": idx,
                "line_end": min(len(lines), idx + 3),
                "snippet": _extract_snippet(lines, idx, idx + 3),
                "question_focus": f"explain the termination condition and complexity of the `{m_lp.group(1)}` loop on line {idx}",
                "edge_case_challenge": f"Could the loop on line {idx} ever skip the last element or fail to terminate?",
                "symbols": re.findall(r"[A-Za-z_][A-Za-z0-9_]*", m_lp.group(2)),
            })
        m_if = if_re.search(line)
        if m_if:
            conditionals.append({"condition": m_if.group(1).strip(), "line_start": idx, "line_end": idx})

    if not probes:
        probes.append({
            "id": "code_root",
            "kind": "block",
            "symbol": "submission",
            "line_start": 1,
            "line_end": min(len(lines), 4),
            "snippet": _extract_snippet(lines, 1, 4),
            "question_focus": "explain the overall structure and edge-case handling in lines 1-4",
            "edge_case_challenge": "Which boundary input is most likely to break your current logic?",
            "symbols": sorted(list(variables))[:8],
        })

    return {
        "kind": "code",
        "language": language,
        "ast_valid": False,
        "line_count": len(lines),
        "functions": functions,
        "loops": loops,
        "conditionals": conditionals,
        "variables": sorted(variables),
        "calls": [],
        "features": ["generic_code_scan"],
        "probes": probes[:6],
        "summary": f"Analyzed {language} code ({len(lines)} lines, {len(functions)} function(s), {len(loops)} loop(s)).",
    }


def _analyze_essay(text: str) -> dict[str, Any]:
    lines = text.splitlines()
    paragraphs: list[dict[str, Any]] = []
    cur_start: int | None = None
    cur_lines: list[str] = []

    for idx, raw in enumerate(lines, start=1):
        if raw.strip():
            if cur_start is None:
                cur_start = idx
            cur_lines.append(raw.strip())
        elif cur_start is not None:
            paragraphs.append({
                "line_start": cur_start,
                "line_end": idx - 1,
                "text": " ".join(cur_lines),
            })
            cur_start = None
            cur_lines = []
    if cur_start is not None:
        paragraphs.append({
            "line_start": cur_start,
            "line_end": len(lines),
            "text": " ".join(cur_lines),
        })

    citations = sorted(set(re.findall(
        r"\b(?:EU AI Act|UK GDPR|GDPR|QAA|HEPI|Jisc|Equality Act|Human Rights Act|Article\s+\d+(?:\(\d+\))?|Section\s+\d+|Annex\s+[IVX]+)\b",
        text,
        re.I,
    )))

    domain_terms = sorted(set(
        w.lower() for w in re.findall(r"\b[A-Za-z][A-Za-z-]{4,}\b", text)
        if w.lower() not in {"about", "their", "which", "where", "there", "these", "those", "should", "would", "could", "using", "being"}
    ))[:40]

    probes: list[dict[str, Any]] = []
    for p_idx, para in enumerate(paragraphs[:4], start=1):
        first_sent = para["text"].split(".")[0].strip()
        short_quote = first_sent[:110] + ("..." if len(first_sent) > 110 else "")
        terms_in_para = re.findall(r"\b[A-Za-z][A-Za-z-]{4,}\b", para["text"])[:8]
        if p_idx == 1:
            q_focus = f"defend your core thesis in lines {para['line_start']}-{para['line_end']} (\"{short_quote}\") in your own words"
            challenge = (
                f"Devil's Advocate on your thesis (L{para['line_start']}-L{para['line_end']}): a university dean argues "
                "that automated AI-detectors are faster and cheaper than oral vivas. How do you rebut that using statutory duties and due process?"
            )
        elif p_idx == 2:
            cit_hint = f" (e.g., {', '.join(citations[:3])})" if citations else ""
            q_focus = f"explain how the legal/policy authority you cite in lines {para['line_start']}-{para['line_end']}{cit_hint} directly constrains university assessment tools"
            challenge = (
                f"Devil's Advocate on L{para['line_start']}-L{para['line_end']}: if a university claims its AI tool is only 'advisory', "
                "does it escape Article 22 UK GDPR or EU AI Act Annex III high-risk obligations?"
            )
        else:
            q_focus = f"unpack the counter-argument or safeguard proposed in lines {para['line_start']}-{para['line_end']}"
            challenge = (
                f"Devil's Advocate on L{para['line_start']}-L{para['line_end']}: what concrete failure mode (such as accent bias "
                "or student anxiety) could undermine your proposed safeguard in real deployment?"
            )
        probes.append({
            "id": f"para_{p_idx}",
            "kind": "argument",
            "symbol": f"Paragraph {p_idx}",
            "line_start": para["line_start"],
            "line_end": para["line_end"],
            "snippet": _extract_snippet(lines, para["line_start"], para["line_end"]),
            "question_focus": q_focus,
            "edge_case_challenge": challenge,
            "symbols": [*citations, *terms_in_para],
        })

    if not probes:
        probes.append({
            "id": "essay_root",
            "kind": "argument",
            "symbol": "Thesis",
            "line_start": 1,
            "line_end": max(1, min(len(lines), 3)),
            "snippet": _extract_snippet(lines, 1, max(1, min(len(lines), 3))),
            "question_focus": "state your central claim and cite the key statutory or empirical evidence behind it",
            "edge_case_challenge": "What is the strongest counter-argument a critic could raise against your thesis?",
            "symbols": citations or domain_terms[:8],
        })

    return {
        "kind": "essay",
        "language": "markdown",
        "ast_valid": True,
        "line_count": len(lines),
        "functions": [],
        "loops": [],
        "conditionals": [],
        "variables": domain_terms,
        "calls": citations,
        "citations": citations,
        "paragraphs": len(paragraphs),
        "features": ["essay_claim_analysis"],
        "probes": probes,
        "summary": f"Analyzed essay/brief ({len(lines)} lines, {len(paragraphs)} section(s), {len(citations)} statutory/policy citation(s)).",
    }


def analyze_submission(code_or_text: str, assignment_type: str = "code", language: str = "python") -> dict[str, Any]:
    """Inspect a student's code or essay submission and return structured AST/claim metadata + probes."""
    text = (code_or_text or "").strip()
    if not text:
        return {
            "kind": assignment_type,
            "language": language,
            "ast_valid": False,
            "line_count": 0,
            "functions": [],
            "loops": [],
            "conditionals": [],
            "variables": [],
            "calls": [],
            "features": [],
            "probes": [{
                "id": "empty_submission",
                "kind": "block",
                "symbol": "submission",
                "line_start": 1,
                "line_end": 1,
                "snippet": "",
                "question_focus": "summarise the approach you intended to submit",
                "edge_case_challenge": "What edge case should your solution handle first?",
                "symbols": [],
            }],
            "summary": "Submission is empty; awaiting student paste or upload.",
        }

    if assignment_type == "essay" or language.lower() in {"essay", "markdown", "md", "text"}:
        return _analyze_essay(text)

    if language.lower() in {"python", "py"}:
        try:
            return _analyze_python(text)
        except SyntaxError:
            return _analyze_generic_code(text, "python")

    return _analyze_generic_code(text, language)


def evaluate_defense(
    student_answer: str,
    analysis: dict[str, Any],
    rubric: list[dict[str, Any]],
    active_probe: dict[str, Any] | None = None,
    current_scores: dict[str, int] | None = None,
    focus_criterion_id: str | None = None,
) -> dict[str, Any]:
    """Score a student's oral/written defense against their actual submission symbols & rubric.

    With `focus_criterion_id` only that criterion's score may change; every other score is
    preserved exactly as supplied in `current_scores`.
    """
    answer = (student_answer or "").strip()
    lower = answer.lower()
    words = re.findall(r"[A-Za-z0-9_]+", lower)
    word_count = len(words)

    # Collect known symbols from submission
    submission_symbols: set[str] = set()
    for fn in analysis.get("functions", []):
        submission_symbols.add(str(fn.get("name", "")).lower())
        for a in fn.get("args", []):
            submission_symbols.add(str(a).lower())
    for v in analysis.get("variables", []):
        if len(str(v)) >= 2:
            submission_symbols.add(str(v).lower())
    for c in analysis.get("calls", []):
        submission_symbols.add(str(c).lower())
    for cit in analysis.get("citations", []):
        submission_symbols.add(str(cit).lower())
    if active_probe:
        for s in active_probe.get("symbols", []):
            if len(str(s)) >= 2:
                submission_symbols.add(str(s).lower())

    grounded_symbols: list[str] = []
    for sym in sorted(submission_symbols):
        if len(sym) >= 2 and re.search(rf"\b{re.escape(sym)}\b", lower):
            grounded_symbols.append(sym)

    # Also detect explicit line references ("line 6", "L10")
    line_refs = re.findall(r"\b(?:line\s+\d+|l\d+)\b", lower)
    reasoning_hits = [kw for kw in REASONING_KEYWORDS if kw in lower]
    edge_hits = [kw for kw in EDGE_CASE_KEYWORDS if kw in lower]
    evasion_hits = [p.pattern for p in EVASIVE_PATTERNS if p.search(answer)]

    # Compute structural depth score (0..100)
    score = 20
    score += min(32, len(grounded_symbols) * 9)
    score += min(28, len(reasoning_hits) * 7)
    score += min(16, len(edge_hits) * 8)
    score += min(8, len(line_refs) * 6)
    if word_count >= 18:
        score += 10
    elif word_count >= 10:
        score += 5
    elif word_count < 7:
        score -= 18

    if evasion_hits:
        score -= 35

    score = max(5, min(98, score))

    # Determine classification
    if evasion_hits or (score < 42) or (word_count < 8 and not grounded_symbols and not reasoning_hits):
        quality = "weak"
        authorship_delta = -15 if evasion_hits else -12
    elif score >= 68 and (len(grounded_symbols) >= 1 or len(reasoning_hits) >= 2):
        quality = "strong"
        authorship_delta = +10
    else:
        quality = "partial"
        authorship_delta = +2

    # Update rubric criterion scores cleanly
    updated_scores = dict(current_scores or {})
    rubric_deltas: dict[str, int] = {}
    for idx, crit in enumerate(rubric):
        # Same key rule as api/teaching.criterion_key so focused targets always match stored scores.
        cid = str(crit.get("id") or f"R{idx + 1}")
        if focus_criterion_id and cid != focus_criterion_id:
            continue
        prev = int(updated_scores.get(cid, 35))
        crit_tokens = set(re.findall(r"[a-z]{4,}", f"{crit.get('name', '')} {crit.get('criteria', '')}".lower()))
        overlap = len(crit_tokens.intersection(set(words)))
        if quality == "strong":
            delta = 18 + min(12, overlap * 5) + (6 if edge_hits and idx >= 1 else 0)
        elif quality == "partial":
            delta = 6 + min(8, overlap * 4)
        else:
            delta = -6 if prev > 20 else 0
        new_val = max(10, min(98, prev + delta))
        updated_scores[cid] = new_val
        rubric_deltas[cid] = new_val - prev

    verified_claims: list[str] = []
    if grounded_symbols:
        verified_claims.append(f"Grounded in submission symbols: {', '.join(grounded_symbols[:5])}")
    if line_refs:
        verified_claims.append(f"Cited submission lines: {', '.join(line_refs[:3])}")
    if reasoning_hits:
        verified_claims.append(f"Technical/analytical reasoning terms: {', '.join(reasoning_hits[:5])}")
    if edge_hits:
        verified_claims.append(f"Addressed boundary/counter-case concepts: {', '.join(edge_hits[:4])}")

    unverified_gaps: list[str] = []
    if not grounded_symbols:
        unverified_gaps.append("Did not reference specific identifiers, functions, or citations from the submission")
    if not edge_hits:
        unverified_gaps.append("Edge-case, complexity bound, or counter-argument not yet defended")
    if evasion_hits:
        unverified_gaps.append("Response contained vague or non-committal phrasing")

    return {
        "quality": quality,
        "turn_score": score,
        "authorship_delta": authorship_delta,
        "grounded_symbols": grounded_symbols[:8],
        "reasoning_hits": reasoning_hits[:8],
        "edge_hits": edge_hits[:6],
        "evasion_detected": bool(evasion_hits),
        "updated_rubric_scores": updated_scores,
        "rubric_deltas": rubric_deltas,
        "verified_claims": verified_claims,
        "unverified_gaps": unverified_gaps,
    }
