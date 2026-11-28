# VivaPrep AI — Swarm Rules & Architecture Contract

## Project Root & Live URL
- Root: `C:/Users/genie/Desktop/Projects/vivaprep-ai`
- Local server: `powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Port 8005` -> `http://127.0.0.1:8005/`
- Target track: **Reply — AI on Campus UK (Levels 1, 2 & 3)** + OpenAI Everyday Access + SWICS Inclusive Hack + TechVision Unique Stack.

## Disjoint Ownership (Parallel Workers)
- **Backend (`api/**`, `run.ps1`, `.env.example`)**: FastAPI + SQLite (`api/data/vivaprep.sqlite3`, overridable via `VIVAPREP_DB_PATH`), 3-tier AI engine (`api/llm.py`), AST/essay analyzer (`api/analyzer.py`), Python guardrails (`api/guardrails.py`), 4-agent Level 3 orchestrator (`api/orchestrator.py`), 8-case isolated evals (`api/evals.py`), REST/SSE/HITL/MCP bridge (`api/main.py`).
- **Blackboard MCP (`mcp/**`)**: Standalone JSON-RPC 2.0 MCP Server (`mcp/blackboard_mcp.py`, `mcp/mcp.json`) with `UK_INSTITUTIONS` dropdown (Sheffield, Manchester, Leeds, Imperial, Bristol, Custom), 4 typed MCP tools, sandbox mirror, `.html/.md/.py/.zip/.imscc` upload parser, opt-in HTTPS Blackboard Learn REST API, and prompt-injection quarantine.
- **Frontend (`web/**`)**: Pure ES modules + CSS served directly by FastAPI (no npm build step, ZERO external CDN/font/image requests, ZERO `.innerHTML` on untrusted data, WCAG 2.2 AA, 4 themes, `0px` overflow at `320px`).
- **Pitch & Docs (`pitch/**`, `README.md`)**: 7-slide self-contained `pitch/slides.html`, `pitch/demo-script.md`, `pitch/devpost.md`, `README.md`.

## Non-Negotiable Invariants
1. Keep all **8/8 automated eval cases** passing (`POST /api/evals/run` against isolated temp SQLite).
2. Keep Python guardrails enforced **in code** (`LocalOriginMiddleware`, `check_prompt_injection`, `check_anti_spoiler`, `redact_pii`, `MAX_TOOLS_PER_TURN = 6`).
3. Keep `web/` 100% zero external requests, WCAG 2.2 AA accessible, zero literal `"null"` text nodes, zero console errors.
4. Keep `python -m mcp.blackboard_mcp` working cleanly over stdio JSON-RPC 2.0.
5. Never expose API keys or Blackboard Bearer tokens in logs, responses, or `localStorage`.

## Verification Commands
- Backend/MCP syntax: `python -m py_compile api/*.py mcp/*.py`
- Frontend syntax: `Get-ChildItem web\js\*.js | ForEach-Object { node --check $_.FullName }`
- Automated 8-case evals: run against isolated `VIVAPREP_DB_PATH` via `api.evals.run_all_evals()` or `POST /api/evals/run` -> must be **8/8 passed**.
