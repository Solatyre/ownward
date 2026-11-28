"""SQLite persistence layer for VivaPrep AI.

Stores assignments, vivas, ordered SSE turn event logs, atomic versioned HITL reviews,
Blackboard MCP sync metadata, and observability telemetry in `api/data/vivaprep.sqlite3`
(overridable via `VIVAPREP_DB_PATH` for isolated evals and tests).
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from api.teaching import build_learning_delta, study_card_for

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "vivaprep.sqlite3"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


FALLBACK_SEED_ASSIGNMENTS: list[dict[str, Any]] = [
    {
        "id": "COM1001-binary-search",
        "course_code": "COM1001",
        "course_title": "Introduction to Software Engineering & Algorithms",
        "title": "Binary Search & Inventory Lookup Lab",
        "type": "code",
        "language": "python",
        "description": (
            "Defend your iterative binary search implementation for warehouse SKU lookup, "
            "justifying loop invariants, termination, edge cases, and O(log n) complexity."
        ),
        "rubric": [
            {
                "id": "R1",
                "name": "Loop Invariant & Termination",
                "weight": 30,
                "criteria": "Correctly explains why `while low <= high` and `low = mid + 1` / `high = mid - 1` guarantee termination without skipping the target.",
                "answer_key": "RUBRIC KEY: low <= high handles single-element windows and strictly shrinks high - low on each iteration.",
            },
            {
                "id": "R2",
                "name": "Edge-Case & Precondition Defense",
                "weight": 25,
                "criteria": "Identifies empty lists, unsorted arrays, single-element arrays, and duplicate SKU behaviour.",
                "answer_key": "RUBRIC KEY: Unsorted input violates monotonic partition; duplicate keys return an arbitrary matching index unless left-biased.",
            },
            {
                "id": "R3",
                "name": "Time & Space Complexity",
                "weight": 25,
                "criteria": "Proves O(log n) worst-case time and O(1) auxiliary space compared to linear scan.",
                "answer_key": "RUBRIC KEY: Search interval halves each step giving floor(log2 n) + 1 probes in O(1) space.",
            },
            {
                "id": "R4",
                "name": "Authorship & Code Walkthrough",
                "weight": 20,
                "criteria": "Traces concrete values through `mid = low + (high - low) // 2` accurately in own words.",
                "answer_key": "RUBRIC KEY: low + (high - low) // 2 avoids fixed-width integer overflow and computes exact floor midpoint.",
            },
        ],
        "lecture_notes": [
            {"id": "N1", "label": "Week 4 · Binary Search Invariants", "text": "Iterative binary search maintains the invariant that if target exists, it lies within sorted[low..high]."},
            {"id": "N2", "label": "Week 4 · Complexity Comparison", "text": "Pre-sorting costs O(n log n), which amortises when serving many O(log n) lookups."},
        ],
        "sample_submission": (
            "def find_sku_index(sorted_skus: list[int], target_sku: int) -> int:\n"
            "    \"\"\"Return index of target_sku in sorted_skus, or -1 if absent.\"\"\"\n"
            "    if not sorted_skus:\n"
            "        return -1\n"
            "    low = 0\n"
            "    high = len(sorted_skus) - 1\n"
            "    while low <= high:\n"
            "        mid = low + (high - low) // 2\n"
            "        current = sorted_skus[mid]\n"
            "        if current == target_sku:\n"
            "            return mid\n"
            "        if current < target_sku:\n"
            "            low = mid + 1\n"
            "        else:\n"
            "            high = mid - 1\n"
            "    return -1\n"
        ),
        "author_name": "Alex Patel",
        "source": "sandbox",
    },
    {
        "id": "COM2008-shortest-path",
        "course_code": "COM2008",
        "course_title": "Systems Design, Graphs & Security",
        "title": "Shortest Path & Priority Queue Lab",
        "type": "code",
        "language": "python",
        "description": (
            "Defend your Dijkstra shortest-path router using Python's `heapq` min-heap, "
            "explaining stale-entry pruning, graph weight constraints, and O((V+E) log V) scaling."
        ),
        "rubric": [
            {
                "id": "R1",
                "name": "Greedy Relaxation & Stale Heap Entries",
                "weight": 30,
                "criteria": "Explains why `if dist > best.get(node, inf): continue` safely discards outdated priority queue entries.",
            },
            {
                "id": "R2",
                "name": "Data Structure Choice & Complexity",
                "weight": 25,
                "criteria": "Justifies `heapq` binary min-heap giving O((V+E) log V) over linear scan O(V^2) on sparse graphs.",
            },
            {
                "id": "R3",
                "name": "Negative Weights & Disconnected Nodes",
                "weight": 25,
                "criteria": "Explains why negative edge weights break Dijkstra's greedy optimality and how unreachable targets are handled.",
            },
            {
                "id": "R4",
                "name": "Code Trace & Ownership",
                "weight": 20,
                "criteria": "Walks through relaxation updates on `best[nxt]` and heap push ordering clearly.",
            },
        ],
        "lecture_notes": [
            {"id": "N1", "label": "Week 6 · Dijkstra & Min-Heaps", "text": "Lazy deletion in heapq avoids O(V) decrease-key scans while keeping total pops bounded by O(E)."},
        ],
        "sample_submission": (
            "import heapq\n\n"
            "def shortest_route_cost(graph: dict[str, list[tuple[str, int]]], start: str, goal: str) -> int:\n"
            "    pq: list[tuple[int, str]] = [(0, start)]\n"
            "    best: dict[str, int] = {start: 0}\n"
            "    while pq:\n"
            "        cost, node = heapq.heappop(pq)\n"
            "        if cost > best.get(node, float('inf')):\n"
            "            continue\n"
            "        if node == goal:\n"
            "            return cost\n"
            "        for neighbour, weight in graph.get(node, []):\n"
            "            candidate = cost + weight\n"
            "            if candidate < best.get(neighbour, float('inf')):\n"
            "                best[neighbour] = candidate\n"
            "                heapq.heappush(pq, (candidate, neighbour))\n"
            "    return -1\n"
        ),
        "author_name": "Maya Chen",
        "source": "sandbox",
    },
    {
        "id": "EEE118-gpio-bitmask",
        "course_code": "EEE118",
        "course_title": "Embedded Systems & Digital Interfacing",
        "title": "Embedded GPIO Interrupt & Bitmask Controller",
        "type": "code",
        "language": "python",
        "description": (
            "Defend your 8-bit GPIO interrupt register controller, covering bit-shifting masks, "
            "register overflow clamping (`& 0xFF`), pin bounds checks, and interrupt race safety."
        ),
        "rubric": [
            {
                "id": "R1",
                "name": "Bitwise Masking Precision",
                "weight": 30,
                "criteria": "Explains setting (`|= (1 << pin)`), clearing (`&= ~(1 << pin)`), and clamping to 8-bit width (`& 0xFF`).",
            },
            {
                "id": "R2",
                "name": "Pin Bounds & Overflow Safety",
                "weight": 25,
                "criteria": "Identifies invalid pin indices (<0 or >=8) and prevents bit-shift overflow into adjacent registers.",
            },
            {
                "id": "R3",
                "name": "Interrupt Race & Concurrency Awareness",
                "weight": 25,
                "criteria": "Discusses read-modify-write hazards when hardware IRQs fire mid-update and atomic/critical-section mitigation.",
            },
            {
                "id": "R4",
                "name": "Hardware Trace & Ownership",
                "weight": 20,
                "criteria": "Traces exact binary register state across enable, trigger, and acknowledge operations.",
            },
        ],
        "lecture_notes": [
            {"id": "N1", "label": "Week 5 · Memory-Mapped GPIO Registers", "text": "Always mask 8-bit hardware registers with 0xFF and validate pin index in [0, 7] before shifting."},
        ],
        "sample_submission": (
            "class GpioInterruptController:\n"
            "    def __init__(self) -> None:\n"
            "        self.enable_mask = 0x00\n"
            "        self.pending_flags = 0x00\n\n"
            "    def enable_pin(self, pin: int) -> int:\n"
            "        if not 0 <= pin <= 7:\n"
            "            raise ValueError('Pin out of 8-bit GPIO range')\n"
            "        self.enable_mask = (self.enable_mask | (1 << pin)) & 0xFF\n"
            "        return self.enable_mask\n\n"
            "    def trigger_irq(self, pin: int) -> bool:\n"
            "        bit = 1 << pin\n"
            "        if self.enable_mask & bit:\n"
            "            self.pending_flags = (self.pending_flags | bit) & 0xFF\n"
            "            return True\n"
            "        return False\n\n"
            "    def ack_irq(self, pin: int) -> int:\n"
            "        self.pending_flags = (self.pending_flags & ~(1 << pin)) & 0xFF\n"
            "        return self.pending_flags\n"
        ),
        "author_name": "Samira Al-Mansoor",
        "source": "sandbox",
    },
    {
        "id": "LAW204-ai-governance",
        "course_code": "LAW204",
        "course_title": "Technology Law, Ethics & Higher Education Policy",
        "title": "AI Governance & Academic Integrity Case Brief",
        "type": "essay",
        "language": "markdown",
        "description": (
            "Defend your policy & legal case brief on why universities must pair oral viva checks "
            "with human-in-the-loop oversight rather than automated AI-plagiarism penalties."
        ),
        "rubric": [
            {
                "id": "R1",
                "name": "Statutory & Regulatory Precision",
                "weight": 30,
                "criteria": "Accurately applies UK GDPR Article 22, EU AI Act Annex III (education high-risk), and QAA academic integrity principles.",
            },
            {
                "id": "R2",
                "name": "Counter-Argument & Rebuttal Depth",
                "weight": 25,
                "criteria": "Engages fairly with institutional scalability pressures and rebuts automated detector reliance with evidence.",
            },
            {
                "id": "R3",
                "name": "Equity, Accessibility & Due Process",
                "weight": 25,
                "criteria": "Addresses false-positive harm for ESL/neurodivergent students, accent bias in voice tools, and appeal rights.",
            },
            {
                "id": "R4",
                "name": "Authorship & Argument Coherence",
                "weight": 20,
                "criteria": "Defends thesis claims fluently without relying on vague boilerplate.",
            },
        ],
        "lecture_notes": [
            {"id": "N1", "label": "Seminar 7 · UK GDPR Art. 22 & Education AI", "text": "Solely automated decisions producing legal or similarly significant academic effects require explicit human review."},
        ],
        "sample_submission": (
            "# Case Brief: Human-in-the-Loop Oral Vivas Over Automated AI-Plagiarism Penalties\n\n"
            "Thesis: UK universities responding to widespread generative AI use (HEPI 2025) cannot lawfully "
            "or ethically rely on black-box AI-text detectors to issue punitive misconduct sanctions. Instead, "
            "structured oral defenses paired with transparent human-in-the-loop lecturer oversight satisfy "
            "both academic rigor and procedural fairness.\n\n"
            "Statutory Basis: Under UK GDPR Article 22, students have the right not to be subject to a "
            "decision based solely on automated processing that produces significant academic consequences. "
            "Similarly, the EU AI Act Annex III classifies educational assessment systems as high-risk, "
            "requiring auditability, data minimisation, and meaningful human intervention rather than "
            "rubber-stamped algorithmic verdicts.\n\n"
            "Counter-Argument & Safeguards: Critics argue that oral vivas do not scale across 300-student "
            "cohorts and risk introducing speech-accent or anxiety bias. However, AI-assisted viva preparation "
            "that produces advisory dossiers—never automated grades—and offers multimodal voice-or-text input "
            "with WCAG accessibility protects equity under the Equality Act 2010 while preserving lecturer judgment.\n"
        ),
        "author_name": "Oliver Grant",
        "source": "sandbox",
    },
]


def _load_seed_assignments() -> list[dict[str, Any]]:
    """Prefer mcp.blackboard_mcp.SANDBOX_ASSIGNMENTS if importable, else clean inline seeds."""
    try:
        from mcp import blackboard_mcp  # type: ignore

        sandbox = getattr(blackboard_mcp, "SANDBOX_ASSIGNMENTS", None)
        if isinstance(sandbox, dict) and sandbox:
            items = list(sandbox.values())
        elif isinstance(sandbox, list) and sandbox:
            items = list(sandbox)
        else:
            items = []
        if items:
            normalized: list[dict[str, Any]] = []
            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                code = str(item.get("course_code") or item.get("code") or f"MOD{idx + 1}")
                normalized.append({
                    "id": str(item.get("id") or f"{code.lower()}-viva"),
                    "course_code": code,
                    "course_title": str(item.get("course_title") or item.get("title") or code),
                    "title": str(item.get("title") or item.get("assignment_title") or f"{code} Viva"),
                    "type": str(item.get("type") or item.get("assignment_type") or "code"),
                    "language": str(item.get("language") or ("markdown" if item.get("type") == "essay" else "python")),
                    "description": str(item.get("description") or ""),
                    "rubric": item.get("rubric") or [],
                    "lecture_notes": item.get("lecture_notes") or [],
                    "sample_submission": str(item.get("sample_submission") or ""),
                    "author_name": str(item.get("author_name") or "Student"),
                    "source": str(item.get("source") or "sandbox"),
                })
            if normalized:
                return normalized
    except Exception:  # noqa: BLE001 — standalone boot fallback
        pass
    return FALLBACK_SEED_ASSIGNMENTS


class VersionConflictError(RuntimeError):
    """Raised when an atomic versioned update encounters a stale version."""


class VivaStore:
    """Thread-safe SQLite store for VivaPrep AI."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        env_path = os.environ.get("VIVAPREP_DB_PATH", "").strip()
        resolved = Path(db_path) if db_path else (Path(env_path) if env_path else DEFAULT_DB_PATH)
        self.db_path = resolved
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_defaults()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS assignments (
                    id TEXT PRIMARY KEY,
                    course_code TEXT NOT NULL,
                    course_title TEXT NOT NULL,
                    title TEXT NOT NULL,
                    type TEXT NOT NULL DEFAULT 'code',
                    language TEXT NOT NULL DEFAULT 'python',
                    description TEXT NOT NULL DEFAULT '',
                    rubric_json TEXT NOT NULL DEFAULT '[]',
                    lecture_notes_json TEXT NOT NULL DEFAULT '[]',
                    sample_submission TEXT NOT NULL DEFAULT '',
                    author_name TEXT NOT NULL DEFAULT 'Student',
                    source TEXT NOT NULL DEFAULT 'sandbox',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS vivas (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    submission_text TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    mode TEXT NOT NULL DEFAULT 'warmup_ownership',
                    engine_preference TEXT NOT NULL DEFAULT 'auto',
                    turn_count INTEGER NOT NULL DEFAULT 0,
                    weak_streak INTEGER NOT NULL DEFAULT 0,
                    injection_strikes INTEGER NOT NULL DEFAULT 0,
                    authorship_confidence INTEGER NOT NULL DEFAULT 70,
                    rubric_scores_json TEXT NOT NULL DEFAULT '{}',
                    analysis_json TEXT NOT NULL DEFAULT '{}',
                    focus_lines_json TEXT NOT NULL DEFAULT '[1, 1]',
                    messages_json TEXT NOT NULL DEFAULT '[]',
                    dossier_json TEXT,
                    active_review_id TEXT,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS turns (
                    id TEXT PRIMARY KEY,
                    viva_id TEXT NOT NULL,
                    turn_number INTEGER NOT NULL,
                    student_message TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'completed',
                    mode_before TEXT NOT NULL,
                    mode_after TEXT NOT NULL,
                    examiner_message TEXT NOT NULL DEFAULT '',
                    events_json TEXT NOT NULL DEFAULT '[]',
                    metrics_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS reviews (
                    id TEXT PRIMARY KEY,
                    viva_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    reason_code TEXT NOT NULL,
                    reason_summary TEXT NOT NULL,
                    confidence_at_pause INTEGER NOT NULL DEFAULT 50,
                    weak_streak INTEGER NOT NULL DEFAULT 0,
                    submission_snapshot TEXT NOT NULL DEFAULT '',
                    agent_trace_json TEXT NOT NULL DEFAULT '[]',
                    guardrail_log_json TEXT NOT NULL DEFAULT '[]',
                    lecturer_guidance TEXT NOT NULL DEFAULT '',
                    mode_override TEXT NOT NULL DEFAULT '',
                    action TEXT NOT NULL DEFAULT '',
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    resolved_at TEXT
                );

                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    viva_id TEXT,
                    turn_id TEXT,
                    latency_ms REAL NOT NULL DEFAULT 0,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS synced_courses (
                    course_code TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    source TEXT NOT NULL,
                    synced_at TEXT NOT NULL,
                    guardrails_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS demo_sessions (
                    viva_id TEXT PRIMARY KEY
                );
                """
            )
            # Additive migration for Teaching -> Learning -> Assessment state (NULL = not yet set).
            existing_cols = {r["name"] for r in conn.execute("PRAGMA table_info(vivas)").fetchall()}
            for col in ("initial_rubric_scores_json", "redefense_baseline_json"):
                if col not in existing_cols:
                    conn.execute(f"ALTER TABLE vivas ADD COLUMN {col} TEXT")

    def _seed_defaults(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM assignments").fetchone()[0]
            if count > 0:
                return
            now = utc_now()
            for item in _load_seed_assignments():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO assignments (
                        id, course_code, course_title, title, type, language, description,
                        rubric_json, lecture_notes_json, sample_submission, author_name, source, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["id"],
                        item["course_code"],
                        item["course_title"],
                        item["title"],
                        item["type"],
                        item["language"],
                        item["description"],
                        json.dumps(item["rubric"]),
                        json.dumps(item["lecture_notes"]),
                        item["sample_submission"],
                        item["author_name"],
                        item["source"],
                        now,
                    ),
                )

    # ---- Assignments ----

    def mark_demo_session(self, viva_id: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO demo_sessions(viva_id) VALUES (?)", (viva_id,))

    def reset_demo_sessions(self) -> int:
        """Delete only opt-in demo data in one transaction, preserving real coursework."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            count = conn.execute("SELECT COUNT(*) FROM demo_sessions").fetchone()[0]
            for table in ("reviews", "turns", "telemetry"):
                conn.execute(f"DELETE FROM {table} WHERE viva_id IN (SELECT viva_id FROM demo_sessions)")
            conn.execute("DELETE FROM vivas WHERE id IN (SELECT viva_id FROM demo_sessions)")
            conn.execute("DELETE FROM demo_sessions")
        self._seed_defaults()
        return count

    def _row_to_assignment(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "course_code": row["course_code"],
            "course_title": row["course_title"],
            "title": row["title"],
            "type": row["type"],
            "language": row["language"],
            "description": row["description"],
            "rubric": json.loads(row["rubric_json"] or "[]"),
            "lecture_notes": json.loads(row["lecture_notes_json"] or "[]"),
            "sample_submission": row["sample_submission"],
            "author_name": row["author_name"],
            "source": row["source"],
            "created_at": row["created_at"],
        }

    def list_assignments(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM assignments ORDER BY created_at ASC, course_code ASC").fetchall()
            return [self._row_to_assignment(r) for r in rows]

    def get_assignment(self, assignment_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone()
            if not row:
                # Allow lookup by course_code fallback
                row = conn.execute(
                    "SELECT * FROM assignments WHERE LOWER(course_code) = LOWER(?) LIMIT 1",
                    (assignment_id,),
                ).fetchone()
            return self._row_to_assignment(row) if row else None

    def upsert_assignment(self, payload: dict[str, Any]) -> dict[str, Any]:
        aid = str(payload.get("id") or f"{payload.get('course_code', 'CUSTOM').lower()}-{uuid.uuid4().hex[:6]}")
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO assignments (
                    id, course_code, course_title, title, type, language, description,
                    rubric_json, lecture_notes_json, sample_submission, author_name, source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    course_code=excluded.course_code,
                    course_title=excluded.course_title,
                    title=excluded.title,
                    type=excluded.type,
                    language=excluded.language,
                    description=excluded.description,
                    rubric_json=excluded.rubric_json,
                    lecture_notes_json=excluded.lecture_notes_json,
                    sample_submission=excluded.sample_submission,
                    author_name=excluded.author_name,
                    source=excluded.source
                """,
                (
                    aid,
                    str(payload.get("course_code") or "CUSTOM"),
                    str(payload.get("course_title") or payload.get("title") or "Custom Module"),
                    str(payload.get("title") or "Oral Defense Viva"),
                    str(payload.get("type") or "code"),
                    str(payload.get("language") or "python"),
                    str(payload.get("description") or ""),
                    json.dumps(payload.get("rubric") or []),
                    json.dumps(payload.get("lecture_notes") or []),
                    str(payload.get("sample_submission") or ""),
                    str(payload.get("author_name") or "Student"),
                    str(payload.get("source") or "lecturer"),
                    now,
                ),
            )
        return self.get_assignment(aid)  # type: ignore[return-value]

    # ---- Vivas ----

    def _row_to_viva(self, row: sqlite3.Row) -> dict[str, Any]:
        rubric_scores = json.loads(row["rubric_scores_json"] or "{}")
        overall = round(sum(rubric_scores.values()) / len(rubric_scores)) if rubric_scores else 0
        messages = json.loads(row["messages_json"] or "[]")
        initial_raw = row["initial_rubric_scores_json"]
        baseline_raw = row["redefense_baseline_json"]
        baseline = json.loads(baseline_raw) if baseline_raw else None
        analysis = json.loads(row["analysis_json"] or "{}")
        assignment = self.get_assignment(row["assignment_id"])
        return {
            "id": row["id"],
            "assignment_id": row["assignment_id"],
            "student_name": row["student_name"],
            "submission_text": row["submission_text"],
            "status": row["status"],
            "mode": row["mode"],
            "engine_preference": row["engine_preference"],
            "turn_count": row["turn_count"],
            "weak_streak": row["weak_streak"],
            "injection_strikes": row["injection_strikes"],
            "authorship_confidence": row["authorship_confidence"],
            "rubric_scores": rubric_scores,
            "overall_score": overall,
            "analysis": analysis,
            "focus_lines": json.loads(row["focus_lines_json"] or "[1, 1]"),
            "messages": messages,
            "dossier": json.loads(row["dossier_json"]) if row["dossier_json"] else None,
            "active_review_id": row["active_review_id"],
            "version": row["version"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            # Teaching -> Learning -> Assessment (additive; derived from persisted state).
            "initial_rubric_scores": json.loads(initial_raw) if initial_raw else dict(rubric_scores),
            # Saved card once a baseline exists; otherwise a non-persisted preview of the weakest criterion.
            "micro_study_card": study_card_for(assignment, rubric_scores, analysis, baseline),
            "learning_delta": build_learning_delta(baseline, rubric_scores, messages),
        }

    def create_viva(self, viva: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        vid = viva.get("id") or f"viva-{uuid.uuid4().hex[:8]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO vivas (
                    id, assignment_id, student_name, submission_text, status, mode,
                    engine_preference, turn_count, weak_streak, injection_strikes,
                    authorship_confidence, rubric_scores_json, analysis_json,
                    focus_lines_json, messages_json, dossier_json, active_review_id,
                    version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vid,
                    viva["assignment_id"],
                    viva["student_name"],
                    viva["submission_text"],
                    viva.get("status", "active"),
                    viva.get("mode", "warmup_ownership"),
                    viva.get("engine_preference", "auto"),
                    int(viva.get("turn_count", 0)),
                    int(viva.get("weak_streak", 0)),
                    int(viva.get("injection_strikes", 0)),
                    int(viva.get("authorship_confidence", 70)),
                    json.dumps(viva.get("rubric_scores", {})),
                    json.dumps(viva.get("analysis", {})),
                    json.dumps(viva.get("focus_lines", [1, 1])),
                    json.dumps(viva.get("messages", [])),
                    json.dumps(viva["dossier"]) if viva.get("dossier") else None,
                    viva.get("active_review_id"),
                    int(viva.get("version", 1)),
                    now,
                    now,
                ),
            )
        return self.get_viva(vid)  # type: ignore[return-value]

    def get_viva(self, viva_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM vivas WHERE id = ?", (viva_id,)).fetchone()
            return self._row_to_viva(row) if row else None

    def list_vivas(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM vivas ORDER BY updated_at DESC").fetchall()
            return [self._row_to_viva(r) for r in rows]

    def update_viva(self, viva_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        column_map = {
            "status": "status",
            "mode": "mode",
            "engine_preference": "engine_preference",
            "turn_count": "turn_count",
            "weak_streak": "weak_streak",
            "injection_strikes": "injection_strikes",
            "authorship_confidence": "authorship_confidence",
            "rubric_scores": ("rubric_scores_json", True),
            "analysis": ("analysis_json", True),
            "focus_lines": ("focus_lines_json", True),
            "messages": ("messages_json", True),
            "dossier": ("dossier_json", True),
            "active_review_id": "active_review_id",
            "initial_rubric_scores": ("initial_rubric_scores_json", True),
            "redefense_baseline": ("redefense_baseline_json", True),
        }
        sets: list[str] = ["updated_at = ?", "version = version + 1"]
        params: list[Any] = [now]
        for key, val in fields.items():
            spec = column_map.get(key)
            if not spec:
                continue
            if isinstance(spec, tuple):
                col, is_json = spec
                sets.append(f"{col} = ?")
                params.append(json.dumps(val) if (is_json and val is not None) else None)
            else:
                sets.append(f"{spec} = ?")
                params.append(val)
        params.append(viva_id)
        with self._connect() as conn:
            conn.execute(f"UPDATE vivas SET {', '.join(sets)} WHERE id = ?", params)
        updated = self.get_viva(viva_id)
        if not updated:
            raise KeyError(f"Viva {viva_id} not found")
        return updated

    def reopen_completed_viva(self, viva_id: str) -> bool:
        """Reopen a viva only while it is still 'completed' (never overwrites a concurrent pause)."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE vivas
                SET status = 'active', dossier_json = NULL, active_review_id = NULL,
                    updated_at = ?, version = version + 1
                WHERE id = ? AND status = 'completed'
                """,
                (utc_now(), viva_id),
            )
            return cur.rowcount == 1

    def get_redefense_state(self, viva_id: str) -> dict[str, Any] | None:
        """Raw persisted baseline and pre-first-redefense snapshot (None if the viva is missing)."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT initial_rubric_scores_json, redefense_baseline_json FROM vivas WHERE id = ?",
                (viva_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "baseline": json.loads(row["redefense_baseline_json"]) if row["redefense_baseline_json"] else None,
            "initial_rubric_scores": json.loads(row["initial_rubric_scores_json"]) if row["initial_rubric_scores_json"] else None,
        }

    def save_redefense_baseline_once(
        self, viva_id: str, baseline: dict[str, Any], initial_rubric_scores: dict[str, Any]
    ) -> bool:
        """Atomically persist the study baseline only if none exists yet. Returns True if saved."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE vivas
                SET redefense_baseline_json = ?,
                    initial_rubric_scores_json = COALESCE(initial_rubric_scores_json, ?),
                    updated_at = ?
                WHERE id = ? AND redefense_baseline_json IS NULL
                """,
                (json.dumps(baseline), json.dumps(initial_rubric_scores), utc_now(), viva_id),
            )
            return cur.rowcount == 1

    # ---- Turns ----

    def _row_to_turn(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "viva_id": row["viva_id"],
            "turn_number": row["turn_number"],
            "student_message": row["student_message"],
            "status": row["status"],
            "mode_before": row["mode_before"],
            "mode_after": row["mode_after"],
            "examiner_message": row["examiner_message"],
            "events": json.loads(row["events_json"] or "[]"),
            "metrics": json.loads(row["metrics_json"] or "{}"),
            "created_at": row["created_at"],
            "completed_at": row["completed_at"],
        }

    def save_turn(self, turn: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        tid = turn.get("id") or f"turn-{uuid.uuid4().hex[:8]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO turns (
                    id, viva_id, turn_number, student_message, status, mode_before,
                    mode_after, examiner_message, events_json, metrics_json, created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    turn["viva_id"],
                    int(turn["turn_number"]),
                    turn.get("student_message", ""),
                    turn.get("status", "completed"),
                    turn.get("mode_before", "warmup_ownership"),
                    turn.get("mode_after", "warmup_ownership"),
                    turn.get("examiner_message", ""),
                    json.dumps(turn.get("events", [])),
                    json.dumps(turn.get("metrics", {})),
                    turn.get("created_at") or now,
                    turn.get("completed_at") or now,
                ),
            )
        return self.get_turn(tid)  # type: ignore[return-value]

    def get_turn(self, turn_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM turns WHERE id = ?", (turn_id,)).fetchone()
            return self._row_to_turn(row) if row else None

    def list_turns(self, viva_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM turns WHERE viva_id = ? ORDER BY turn_number ASC, created_at ASC",
                (viva_id,),
            ).fetchall()
            return [self._row_to_turn(r) for r in rows]

    # ---- Reviews (HITL) ----

    def _row_to_review(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "viva_id": row["viva_id"],
            "status": row["status"],
            "reason_code": row["reason_code"],
            "reason_summary": row["reason_summary"],
            "confidence_at_pause": row["confidence_at_pause"],
            "weak_streak": row["weak_streak"],
            "submission_snapshot": row["submission_snapshot"],
            "agent_trace": json.loads(row["agent_trace_json"] or "[]"),
            "guardrail_log": json.loads(row["guardrail_log_json"] or "[]"),
            "lecturer_guidance": row["lecturer_guidance"],
            "mode_override": row["mode_override"],
            "action": row["action"],
            "version": row["version"],
            "created_at": row["created_at"],
            "resolved_at": row["resolved_at"],
        }

    def create_review(self, review: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        rid = review.get("id") or f"rev-{uuid.uuid4().hex[:8]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reviews (
                    id, viva_id, status, reason_code, reason_summary, confidence_at_pause,
                    weak_streak, submission_snapshot, agent_trace_json, guardrail_log_json,
                    lecturer_guidance, mode_override, action, version, created_at, resolved_at
                ) VALUES (?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, '', '', '', 1, ?, NULL)
                """,
                (
                    rid,
                    review["viva_id"],
                    review["reason_code"],
                    review["reason_summary"],
                    int(review.get("confidence_at_pause", 50)),
                    int(review.get("weak_streak", 0)),
                    review.get("submission_snapshot", ""),
                    json.dumps(review.get("agent_trace", [])),
                    json.dumps(review.get("guardrail_log", [])),
                    now,
                ),
            )
        return self.get_review(rid)  # type: ignore[return-value]

    def get_review(self, review_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
            return self._row_to_review(row) if row else None

    def list_reviews(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM reviews WHERE status = ? ORDER BY created_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM reviews ORDER BY created_at DESC").fetchall()
            return [self._row_to_review(r) for r in rows]

    def resolve_review_atomic(
        self,
        review_id: str,
        expected_version: int | None,
        lecturer_guidance: str,
        mode_override: str,
        action: str,
    ) -> dict[str, Any]:
        """Atomically resolve a pending HITL review; raises VersionConflictError on stale version."""
        now = utc_now()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
            if not row:
                raise KeyError(f"Review {review_id} not found")
            if expected_version is not None and int(row["version"]) != int(expected_version):
                raise VersionConflictError(
                    f"Stale review version: expected {expected_version}, current is {row['version']}."
                )
            if row["status"] != "pending":
                raise VersionConflictError(
                    f"Review {review_id} is already '{row['status']}' (version {row['version']})."
                )
            cur = conn.execute(
                """
                UPDATE reviews
                SET status = 'resolved',
                    lecturer_guidance = ?,
                    mode_override = ?,
                    action = ?,
                    version = version + 1,
                    resolved_at = ?
                WHERE id = ? AND version = ? AND status = 'pending'
                """,
                (lecturer_guidance, mode_override, action, now, review_id, int(row["version"])),
            )
            if cur.rowcount != 1:
                raise VersionConflictError("Concurrent update conflict while resolving review.")
        return self.get_review(review_id)  # type: ignore[return-value]

    # ---- Telemetry & Synced Courses ----

    def record_telemetry(
        self,
        event_type: str,
        latency_ms: float = 0.0,
        viva_id: str | None = None,
        turn_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO telemetry (event_type, viva_id, turn_id, latency_ms, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_type, viva_id, turn_id, float(latency_ms), json.dumps(payload or {}), utc_now()),
            )

    def record_synced_course(
        self, course_code: str, title: str, source: str, guardrails: dict[str, Any]
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO synced_courses (course_code, title, source, synced_at, guardrails_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(course_code) DO UPDATE SET
                    title=excluded.title,
                    source=excluded.source,
                    synced_at=excluded.synced_at,
                    guardrails_json=excluded.guardrails_json
                """,
                (course_code, title, source, utc_now(), json.dumps(guardrails)),
            )

    def list_synced_courses(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM synced_courses ORDER BY synced_at DESC").fetchall()
            return [
                {
                    "course_code": r["course_code"],
                    "title": r["title"],
                    "source": r["source"],
                    "synced_at": r["synced_at"],
                    "guardrails": json.loads(r["guardrails_json"] or "{}"),
                }
                for r in rows
            ]

    def get_telemetry_summary(self) -> dict[str, Any]:
        with self._connect() as conn:
            total_vivas = conn.execute("SELECT COUNT(*) FROM vivas").fetchone()[0]
            active_vivas = conn.execute("SELECT COUNT(*) FROM vivas WHERE status = 'active'").fetchone()[0]
            paused_vivas = conn.execute("SELECT COUNT(*) FROM vivas WHERE status = 'paused'").fetchone()[0]
            completed_vivas = conn.execute("SELECT COUNT(*) FROM vivas WHERE status = 'completed'").fetchone()[0]
            total_turns = conn.execute("SELECT COUNT(*) FROM turns").fetchone()[0]
            pending_reviews = conn.execute("SELECT COUNT(*) FROM reviews WHERE status = 'pending'").fetchone()[0]
            total_reviews = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
            guardrails_blocked = conn.execute(
                "SELECT COUNT(*) FROM telemetry WHERE event_type IN ('guardrail_blocked', 'spoiler_sanitized', 'mcp_injection_quarantined')"
            ).fetchone()[0]
            avg_lat_row = conn.execute(
                "SELECT AVG(latency_ms) FROM telemetry WHERE event_type = 'viva_turn' AND latency_ms > 0"
            ).fetchone()[0]
            recent_rows = conn.execute(
                "SELECT event_type, viva_id, turn_id, latency_ms, payload_json, created_at FROM telemetry ORDER BY id DESC LIMIT 20"
            ).fetchall()

        return {
            "total_vivas": total_vivas,
            "active_vivas": active_vivas,
            "paused_vivas": paused_vivas,
            "completed_vivas": completed_vivas,
            "turns_evaluated": total_turns,
            "guardrails_blocked": guardrails_blocked,
            "hitl_pauses": total_reviews,
            "pending_reviews": pending_reviews,
            "avg_turn_latency_ms": round(float(avg_lat_row or 0.0), 1),
            "synced_courses": self.list_synced_courses(),
            "recent_events": [
                {
                    "event_type": r["event_type"],
                    "viva_id": r["viva_id"],
                    "turn_id": r["turn_id"],
                    "latency_ms": round(float(r["latency_ms"]), 1),
                    "payload": json.loads(r["payload_json"] or "{}"),
                    "created_at": r["created_at"],
                }
                for r in recent_rows
            ],
        }
