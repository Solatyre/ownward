# VivaPrep AI — Devpost Submission

## Tagline
Glass-box multi-agent oral & code-defense viva examiner with a Blackboard Learn MCP server, programmatic Python guardrails, WCAG 2.2 AA voice accessibility, and a Lecturer Review control (human-in-the-loop, HITL).

---

## Inspiration

UK higher education needs practical ways to discuss what students understand alongside their submitted work. The [HEPI 2025 Student Generative AI Survey](https://www.hepi.ac.uk/reports/student-generative-ai-survey-2025/) reports that 88% of 1,041 surveyed students used generative AI for assessments. This includes legitimate learning support; it is not a cheating rate.

Individual oral vivas can gather useful evidence, but staff time matters. In an illustrative scenario, **300 students × 15 minutes = 75 hours**, before preparation or marking. This is arithmetic, not a measured baseline or a savings claim. [Jisc’s 2024/25 findings](https://digitalinsights.jisc.ac.uk/reports-and-briefings/our-reports/2024-25-uk-higher-education-students-digital-experience-insights-survey-findings/) describe device-access barriers, motivating keyboard input and adaptable presentation. The [EEF Feedback Toolkit](https://educationendowmentfoundation.org.uk/education-evidence/teaching-learning-toolkit/feedback) informs our actionable-feedback design with **school-level evidence**, not proof of university learning outcomes.

We built **VivaPrep AI** to make authentic, low-anxiety oral vivas scalable, transparent, inclusive, and firmly under human lecturer control.

---

## What It Does

**VivaPrep AI** transforms a university assignment, grading rubric, and student submission (code or essay) into a live, adaptive 1-on-1 oral defense with full glass-box observability:

1. **Blackboard Learn MCP Server (`vivaprep-blackboard-mcp`):** A standard **MCP JSON-RPC 2.0 (`2024-11-05`)** server exposing 4 typed tools (`blackboard_list_courses`, `blackboard_fetch_assignment`, `blackboard_extract_viva_pack`, `blackboard_export_mcp_config`). Connects legitimately—never scraping behind login walls—via **Official Blackboard Learn REST API** (HTTPS-only, memory-only scrubbed tokens), **Local Course Export Upload** (`.html/.htm/.md/.txt/.py/.zip/.imscc`, zip-bomb bounded), or a built-in **University of Sheffield Sandbox Mirror** spanning CS, Engineering, and Law (`COM1001`, `COM2008`, `EEE118`, `LAW204`). Untrusted attachments pass through a deterministic Python prompt-injection quarantine *before* storage.
2. **4-Agent Glass-Box Multi-Agent Harness (Reply Level 2 & 3):** Every student turn streams live Server-Sent Events (SSE) with millisecond latencies through four decoupled agents:
   - **Code & Rubric Analyst** — runs real Python AST & structural essay analysis to target specific line numbers (`EXAMINER FOCUS`) and rubric criteria.
   - **Viva Supervisor** — verifies student claims against their actual submission, updates live rubric mastery & authorship confidence, and dynamically switches pedagogical modes.
   - **Examiner Persona** — conducts the viva across 4 adaptive modes: `Ownership Warm-Up` → `Socratic Deep-Dive` → `Devil's Advocate` (for strong defenses) → `Supportive Scaffold` (for struggling students).
   - **Integrity & Guardrail Gate** — enforces programmatic Python guardrails before and after every turn.
3. **Lecturer Human-in-the-Loop (HITL) Pause-Override-Resume:** On 3 consecutive weak/circular defenses (`circular_impasse`), low authorship confidence (`<35%`), or repeated integrity flags (`integrity_flag`), VivaPrep AI atomically pauses the session in SQLite and queues it in the **Lecturer Review** console (the human-in-the-loop, HITL, control). Lecturers inspect the full submission, 4-agent trace, and guardrail log, inject custom coaching guidance or override the mode (protected by atomic version checks returning `409 Conflict` on stale updates), and resume the exact live viva.
4. **Inclusive Everyday Access (WCAG 2.2 AA):** Features browser **🎙️ Voice-In** (`SpeechRecognition`) and **🔊 Read-Aloud** (`speechSynthesis`), 4 themes (**Studio Dark**, **Studio Light**, **High Contrast AAA**, **Warm Dyslexia**), **Focus Mode**, `A- / A+` font scaling, 320px responsive reflow, and an **Advisory Authorship Dossier** (strictly formative/advisory—never automated punitive grading).


5. **Teaching → Learning → Assessment Loop:** After a viva, the **Re-Defend Weakest Criterion** action targets the weakest rubric criterion below 70 and opens a **micro-study card**: the exact supplied lecture note(s), the submission lines the criterion refers to, and one focused question. The student's **actual typed answer** is then run through the same guarded turn pipeline (injection, PII, anti-spoiler and tool-budget checks, with HITL pauses respected). The **baseline** is persisted once and never overwritten on later visits. The dossier then shows **Before → After (+X pp)** for that criterion with quoted student evidence from both attempts. A generated question is never counted as student evidence, and the delta can be zero or negative.
6. **Class Re-Teaching Heatmap:** The **Lecturer Review** console (sections **Class summary** and **What should I teach next?**) aggregates real vivas by assignment and criterion, showing average scores, struggling criteria, HITL pause reasons, guardrail blocks and a recommended next-lecture focus. A synthetic baseline appears only with fewer than three real vivas and is labelled separately; it never enters real counts or reports.
7. **Memory-Only Engine Switcher (BYOK):** Lecturers can select `smart_structural`, OpenAI, Gemini or Anthropic and enter a key in an accessible dialog. The key lives only in server memory for the session, is never written to `.env`, SQLite, logs, responses or `localStorage`, and error messages never echo it. Local selection forces the local engine even when `.env` holds a key. The top bar separates the selected or configured engine from the engine that last produced a response.
8. **Executive Advisory Report & Booth Controls:** **Finish & Generate Dossier** opens a **University Assessment & Authorship Report** with quoted student evidence, rubric breakdown, strengths and gaps. **Print Report** and **Download Markdown Dossier** make it reviewable. The explicit advisory badge preserves lecturer grading authority. **Reset Demo** clears only sessions marked **Booth demo** and their reviews. Engine status distinguishes configured cloud access from actual response generation.

**Honest scope:** Sandbox coursework is demonstration content; the institution selector does not imply partnerships. Authorship/confidence scores are heuristic, not validated misconduct detection. The learning delta is a heuristic change in one session's criterion scores, not evidence of lasting learning; retention is a pilot question. The heatmap summarises the vivas recorded in this deployment and does not establish cohort effects. Browser speech support and network use vary. Our eight deterministic evals demonstrate specified workflow checks, not classroom effectiveness or production certification. See [verified evidence and claim boundaries](evidence.md).

---

## How We Built It

- **Backend (`api/`):** FastAPI + SQLite + SSE (`uvicorn`) with a resilient **3-Tier AI Engine** (`api/llm.py`):
  - **Tier 1 (Cloud API):** Optional OpenAI (`gpt-4o-mini`), Gemini (`gemini-2.5-flash`), or Anthropic (`claude-haiku-4-5`) via `httpx` with programmatic PII redaction before egress.
  - **Tier 2 (Local CLI):** Optional opt-in local Claude CLI (`15s` timeout).
  - **Tier 3 (Smart Structural AST Viva Engine):** Real Python `ast` + JS/essay structural analyzer (`api/analyzer.py`) that runs without API keys and serves as an automatic fallback after cloud failures; failed requests can add delay.
- **Programmatic Guardrails (`api/guardrails.py`):** Enforced in Python code—not prompt wishes: `LocalOriginMiddleware` (loopback-only, same-origin on mutating `/api/*`, strict body caps), `check_prompt_injection`, `check_anti_spoiler` (validates both AI turns and lecturer overrides so rubric answer keys never leak), `redact_pii` (strips emails and student IDs like `u1234567`), and `MAX_TOOLS_PER_TURN = 6`.
- **Blackboard MCP (`mcp/blackboard_mcp.py`):** Dual-mode JSON-RPC 2.0 server runnable over `stdio` (with ready-to-paste `mcp/mcp.json` for Claude Desktop / Cursor / Antigravity) and callable in-process by FastAPI with full RPC telemetry capture.
- **Frontend (`web/`):** Zero-build, zero-external-CDN modern ES modules + CSS design system served directly by FastAPI, with safe DOM construction (`dom.js`, zero `innerHTML`), readable inline code/emphasis and four themes designed for WCAG 2.2 AA.
- **Learning Loop & Analytics (`api/main.py`, `web/`):** `POST /api/vivas/{id}/redefend` (optional `answer`; without one it only persists the baseline and returns the micro-study card, never a scored answer), `initial_rubric_scores` and `learning_delta` on viva responses (additive SQLite migration), `GET /api/lecturer/analytics?synthetic=false` for real aggregates, and `POST /api/llm/configure` for session-memory keys, which passes the loopback and same-origin guard. Tests mock every provider call.
- **Automated Eval Harness (`api/evals.py`):** 8 deterministic end-to-end tests running against an isolated temporary SQLite database, callable in one click from the **Evals & Telemetry** tab.

---

## Challenges We Ran Into

- **Preventing Rubric Leakage Across Both AI and Human Overrides:** Ensuring the examiner never accidentally reveals rubric answer keys during `Supportive Scaffold` mode—or if a rushed lecturer pastes a solution snippet into an HITL override—required enforcing `check_anti_spoiler` symmetrically on both agent output and lecturer resume payloads.
- **Resilient Live Demos Without Fragile Vendor Lock-In:** Venue Wi-Fi and API quotas can derail live multi-agent demos. Designing the 3-tier engine with a genuinely submission-aware AST structural analyzer (referencing real functions, loops, variables, and line numbers) ensured smooth, substantive vivas whether running on Cloud LLMs or 100% locally.
- **Race-Safe Lecturer HITL Resumption:** Preventing two TAs or tabs from overwriting each other's HITL override required atomic SQLite version checks (`409 Conflict` on stale resume versions) while preserving ordered SSE event continuity.

---

## Accomplishments That We're Proud Of

- **8 Automated Eval Cases** in isolated rehearsal testing (run on demand; report the actual result of each run): prompt-injection blocking, anti-spoiler enforcement, Blackboard MCP quarantine, dynamic mode escalation (`devils_advocate`) and de-escalation (`supportive_scaffold`), 3-strike HITL auto-pause, atomic HITL resume with 409 conflict guard, and SQLite persistence across reload.
- **True Standards-Based VLE Integration:** A genuine MCP JSON-RPC 2.0 (`2024-11-05`) Blackboard server usable both inside VivaPrep AI and directly from Claude Desktop, Cursor, or Antigravity.
- **Cross-Disciplinary Proof:** Includes demonstration assignments for Python algorithms (`COM1001`, `COM2008`), embedded bitmask controllers (`EEE118`), and legal case briefs (`LAW204`).
- **Ethical Honesty:** Clearly separating verified rehearsal/eval metrics from target university pilot KPIs, and explicitly designing around false-positive anxiety, speech-accent equity, and rubric drift.

---

## What's Next

- **University Pilot Study (Target Deployment KPIs):** Partner with a Sheffield computing or law module to measure lecturer triage hours saved per 300-student cohort, time-to-feedback, student readiness, accessible completion by input mode, lecturer-AI HITL agreement rates, and whether next-lecture focus on heatmap criteria is followed by later cohort gains. Retention of any within-session learning delta is a pilot question, not a claim.
- **LTI 1.3 & Blackboard OAuth 2.0 Integration:** Graduate the Blackboard REST adapter into an institutional LTI 1.3 tool with role-based SSO.
- **Multilingual & Low-Latency Local Speech:** Add on-device Whisper ASR options to further improve accent equity and offline privacy.

---

## Built With

`Python` · `FastAPI` · `SQLite` · `Server-Sent Events (SSE)` · `Model Context Protocol (MCP JSON-RPC 2.0)` · `Python AST` · `OpenAI / Gemini / Anthropic APIs` · `JavaScript (ES Modules)` · `HTML5` · `CSS3 (WCAG 2.2 AA)` · `Web Speech API` · `Blackboard Learn REST API`
