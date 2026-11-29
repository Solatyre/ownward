# Ownword (VivaPrep AI)

**Students explain their own coursework out loud; AI asks questions grounded in their submission and rubric; lecturers review the evidence and keep the final say.**

[Landing page](https://solatyre.github.io/vivaprep-ai/) · [Pitch deck](pitch/slides.html) ([online](https://solatyre.github.io/vivaprep-ai/slides.html)) · [3-minute demo plan](pitch/demo-plan.md) · [Demo script](pitch/demo-script.md) · [Devpost copy](pitch/devpost.md) · [Evidence and limits](pitch/evidence.md)

## Why

AI can produce coursework in seconds, but a student still needs to understand and explain it. The [HEPI 2025 survey](https://www.hepi.ac.uk/reports/student-generative-ai-survey-2025/) reports that 88% of 1,041 surveyed UK students used generative AI for assessments (this includes legitimate study support; it is not a cheating rate). One-to-one oral vivas show understanding, but they are expensive: 300 students x 15 minutes is 75 hours of staff time before marking (illustrative arithmetic, not a measured baseline). Ownword turns a student's own submission into a practice viva, targeted study on their weakest criterion, and an advisory report that a lecturer reviews.

## Hackathon tracks targeted

- **Reply — AI on Campus UK (Levels 1-3)**: rethinking assessment, learning and the lecturer's role ([alignment notes](pitch/reply-track.md))
- **OpenAI Everyday Access**: works with zero API keys; optional OpenAI / Gemini / Anthropic engine
- **SWICS Inclusive Hack**: keyboard-first, optional voice, reading tools, four themes including high contrast and a dyslexia-friendly theme
- **TechVision Unique Stack**: Blackboard Learn MCP server, Python AST analysis, zero-build ES-module frontend

## Screenshots

| Live viva | Lecturer Desk |
|---|---|
| ![Live viva workspace: an examiner question citing specific lines of the student's code, with rubric chips and the answer composer](vivaprep-viva.png) | ![Lecturer Desk: a paused student session waiting for review, with guidance and resume controls](vivaprep-lecturer.png) |
| **Blackboard import** | **Safety checks** |
| ![Blackboard import: University of Sheffield sandbox course extracted through the MCP server, with a planted prompt injection quarantined](vivaprep-blackboard.png) | ![Safety checks: the eight automated eval cases with their pass results](vivaprep-evals.png) |

## Features

- **Submission-grounded viva**: questions cite the student's actual functions, lines and essay claims (Python `ast` + structural essay analysis in `api/analyzer.py`).
- **Adaptive examiner modes**: Ownership Warm-Up, Socratic Deep-Dive, Devil's Advocate for strong answers, Supportive Scaffold for struggling students.
- **Lecturer human-in-the-loop**: three weak or circular answers pause the session; the lecturer reads the transcript and agent trace, adds guidance and resumes the same session (stale resumes are rejected with HTTP 409).
- **Teach, retry, compare**: after a viva, the weakest criterion below 70 opens a study card (lecture notes + the student's own lines). Only the student's typed retry is scored; the report shows Before -> After for that criterion with quotes from both attempts.
- **Class insights**: per-criterion averages across real vivas and a "What should I teach next?" suggestion. A synthetic baseline appears only with fewer than three real vivas, and is labelled.
- **Blackboard Learn MCP server**: JSON-RPC 2.0 over stdio, 4 tools, labelled sandbox mirror, course-export upload (`.html/.md/.txt/.py/.zip/.imscc`), opt-in HTTPS REST API, prompt-injection quarantine before storage.
- **Advisory report**: University Assessment & Authorship Report with quoted evidence, printable or downloadable as Markdown. Scores are heuristic and advisory; they do not establish authorship or misconduct.
- **Memory-only engine switcher**: pick the local engine or enter a cloud key that stays in server memory for the session only.

## Architecture

```mermaid
flowchart LR
    UI["web/ — ES modules + CSS<br/>no build step, no CDN<br/>WCAG 2.2 AA, 4 themes"]
    API["FastAPI (api/main.py)<br/>REST + SSE + HITL"]
    ORCH["4-agent orchestrator<br/>Analyst → Supervisor →<br/>Examiner → Integrity Gate"]
    LLM["3-tier AI engine (api/llm.py)<br/>1. Cloud: OpenAI / Gemini / Anthropic<br/>2. Local Claude CLI (opt-in)<br/>3. Smart Structural AST engine (default)"]
    GR["Python guardrails<br/>injection · anti-spoiler ·<br/>PII redaction · 6 tools/turn"]
    DB[("SQLite<br/>api/data/vivaprep.sqlite3")]
    MCP["Blackboard MCP<br/>mcp/blackboard_mcp.py<br/>JSON-RPC 2.0 · quarantine"]
    UI -->|fetch + SSE| API
    API --> ORCH
    ORCH --> LLM
    ORCH --> GR
    API --> DB
    API --> MCP
```

## Quickstart

Requires Python 3.10+. No API keys needed.

**Windows (PowerShell)**

```powershell
python -m pip install -r api\requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Port 8005
```

**macOS / Linux** (`run.ps1` just loads `.env` and starts uvicorn)

```bash
python3 -m pip install -r api/requirements.txt
python3 -m uvicorn api.main:app --host 127.0.0.1 --port 8005
```

Open <http://127.0.0.1:8005/>. On macOS/Linux, export any `.env` variables yourself first (for example `set -a; . ./.env; set +a`).

### Optional environment variables

Copy `.env.example` to `.env` and set any one provider. Leave everything blank to run fully locally.

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI engine |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Google Gemini engine |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Anthropic engine |
| `VIVAPREP_DB_PATH` | Override the SQLite path (default `api/data/vivaprep.sqlite3`) |

Optional on-device speech-to-text (`api/stt.py`) activates if `faster-whisper` is installed; otherwise the browser's speech features or the keyboard are used.

## Verification

```powershell
python -m py_compile api/*.py mcp/*.py
Get-ChildItem web\js\*.js | ForEach-Object { node --check $_.FullName }
```

The 8-case eval suite runs against an isolated temporary SQLite database, with no cloud calls. Run it from the **Safety Checks** tab, via `POST /api/evals/run`, or from Python with `api.evals.run_all_evals()`. Current result: **8/8 passed**.

1. Prompt injection blocked in Python
2. Rubric answer-key leak caught before streaming
3. Planted injection in a Blackboard attachment quarantined
4. Strong answer escalates to Devil's Advocate
5. Weak answer de-escalates to Supportive Scaffold
6. Three circular answers pause the viva for lecturer review
7. Lecturer guidance resumes the same viva; stale versions get HTTP 409
8. Scores and transcript persist across a fresh database reload

These checks test workflow and security behaviour. They do not establish classroom effectiveness.

## Blackboard MCP server

```bash
python -m mcp.blackboard_mcp
```

Speaks MCP JSON-RPC 2.0 over stdio. Paste `mcp/mcp.json` into Claude Desktop, Cursor or another MCP client.

| Tool | Purpose |
|---|---|
| `blackboard_list_courses` | List sandbox (`COM1001`, `COM2008`, `EEE118`, `LAW204`) or live REST courses |
| `blackboard_fetch_assignment` | Fetch assignment sheet, rubric, lecture notes and sample submission |
| `blackboard_extract_viva_pack` | Build a viva pack from a course or uploaded export, with injection quarantine |
| `blackboard_export_mcp_config` | Return a ready-to-paste `mcp.json` |

The institution selector (Sheffield, Manchester, Leeds, Imperial, Bristol, Custom) is configuration only and implies no university partnership. The sandbox is demonstration content.

## Accessibility and privacy

- Zero external requests from `web/`: no CDN, web fonts or remote images. Safe DOM construction, no `innerHTML` on untrusted data.
- Designed for WCAG 2.2 AA; four themes (Studio Dark, Studio Light, High Contrast, Warm Dyslexia), font scaling, focus mode, no horizontal overflow at 320px.
- Keyboard input always works; voice input and read-aloud are optional.
- `redact_pii` strips student emails and registration numbers before any cloud call.
- API keys and Blackboard tokens are never logged, returned in responses or stored in `localStorage`. Keys entered in the app live in server memory only.
- Mutating API routes accept loopback, same-origin requests only (`LocalOriginMiddleware`).

## Project structure

```text
api/      FastAPI app, orchestrator, AI engine, analyzer, guardrails, SQLite store, evals
mcp/      Blackboard Learn MCP server + mcp.json
web/      Zero-build accessible frontend
pitch/    slides.html, demo plan, demo script, Devpost copy, evidence
docs/     GitHub Pages landing site
run.ps1   One-command launcher
```

## Honest scope

This is a hackathon prototype. Session scores are heuristic. The learning delta is one session's score change, not proof of lasting learning. Sandbox data and any synthetic class baseline are labelled. See [pitch/evidence.md](pitch/evidence.md) for sources and claim limits.
