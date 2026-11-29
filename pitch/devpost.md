# Devpost Submission — paste field by field

## Project name

Ownword (VivaPrep AI)

## Elevator pitch

AI practice vivas grounded in a student's own code or essay: targeted study on the weakest rubric criterion, and a lecturer who reviews the evidence and keeps the final say.

## Inspiration

AI can write coursework in seconds, but a student still has to understand it. The HEPI 2025 Student Generative AI Survey reports that 88% of 1,041 surveyed UK students used generative AI for assessments. Much of that is legitimate study support, so it is not a cheating rate, but it changes what assessment needs to check.

Oral vivas are one of the best ways to see whether someone understands their work, yet they cost a lot of staff time: 300 students x 15 minutes is 75 hours before preparation or marking (illustrative arithmetic, not a measured baseline). Jisc's 2024/25 student survey found 37% of respondents lacked a suitable device at some point, which pushed us towards keyboard-first, low-bandwidth, accessible design. We wanted a viva students could practise with, without anxiety, and that kept the lecturer firmly in charge.

## What it does

Ownword turns an assignment, its rubric and a student's submission (code or essay) into a live practice viva.

- **Grounded questions:** the examiner asks about the student's actual functions, lines and claims, with rubric and line citations.
- **Adaptive modes:** a strong answer escalates to Devil's Advocate; a struggling student gets Supportive Scaffold.
- **Lecturer in the loop:** three weak or circular answers pause the session. The lecturer reads the transcript and agent trace, adds a coaching cue and resumes the same session.
- **Teach, retry, compare:** after the viva, the weakest criterion opens a study card built from the lecture notes and the student's own lines. Only the student's typed retry is scored, and the report shows Before -> After for that criterion with quotes from both attempts.
- **Class insights:** criterion averages across real vivas and a "What should I teach next?" suggestion. A synthetic baseline appears only with fewer than three real vivas and is labelled.
- **Blackboard Learn MCP server:** imports courses from a labelled University of Sheffield sandbox, from uploaded course exports, or (opt-in) the official REST API, and quarantines prompt injections hidden in attachments before they reach the viva.
- **Advisory report:** a University Assessment & Authorship Report with quoted evidence, printable or downloadable as Markdown. It is advisory only; the lecturer keeps grading authority.
- **Accessible by default:** keyboard input, optional voice in and read-aloud, four themes (including High Contrast and Warm Dyslexia), font scaling, and layouts that work at 320px.

It runs with zero API keys using a local structural engine, and can optionally use OpenAI, Gemini or Anthropic.

Honest scope: scores are heuristic and do not establish authorship or misconduct. The learning delta is one session's change, not proof of lasting learning. Sandbox content is demonstration data and the institution list implies no partnership.

## How we built it

- **Backend:** FastAPI, SQLite and Server-Sent Events. Every student turn streams through a four-stage orchestrator: Code & Rubric Analyst, Viva Supervisor, Examiner Persona, Integrity & Guardrail Gate.
- **3-tier AI engine:** (1) optional cloud models (OpenAI, Gemini, Anthropic) via `httpx`; (2) an opt-in local Claude CLI with a 15-second timeout; (3) a default Smart Structural engine built on Python's `ast` module and a structural essay analyser, which needs no keys and is the automatic fallback.
- **Guardrails in code, not prompts:** loopback and same-origin middleware on mutating routes, prompt-injection detection, an anti-spoiler check on both AI turns and lecturer overrides, PII redaction of student emails and registration numbers before any cloud call, and a cap of 6 tool calls per turn.
- **Blackboard MCP:** a standalone JSON-RPC 2.0 server over stdio with 4 typed tools, also callable in-process by the API.
- **Frontend:** plain ES modules and CSS served by FastAPI. No build step, no CDN, no web fonts, safe DOM construction with no `innerHTML` on untrusted data.
- **Evals:** 8 deterministic end-to-end cases run against an isolated temporary SQLite database, one click from the Safety Checks tab. Current result: 8/8 passed.

## Challenges we ran into

- **Stopping rubric leaks from both sides.** The examiner must never reveal the answer key, even in Supportive Scaffold mode, and a rushed lecturer might paste a solution into an override. We run the same anti-spoiler check on AI output and on lecturer resume payloads.
- **Demos that survive bad Wi-Fi.** Venue networks and API quotas break live AI demos. Making the local AST engine genuinely submission-aware meant the viva still references real functions and line numbers with no network at all.
- **Race-safe resume.** Two lecturers or two tabs could overwrite each other's guidance. Atomic SQLite version checks reject stale resumes with HTTP 409 while keeping the event stream in order.

## Accomplishments that we're proud of

- 8 of 8 automated eval cases passing: injection blocking, anti-spoiler, Blackboard quarantine, mode escalation and de-escalation, three-strike pause, 409-safe resume and persistence across reload.
- A real MCP server for Blackboard Learn that works inside Ownword and from external MCP clients such as Claude Desktop or Cursor.
- Demonstration assignments across computing (`COM1001`, `COM2008`), engineering (`EEE118`) and law (`LAW204`).
- A frontend with zero external requests, four themes and no horizontal overflow at 320px.
- Keeping our claims honest: workflow test results are kept separate from the learning and workload outcomes a pilot would need to measure.

## What we learned

- Guardrails belong in code. A prompt that says "don't reveal the answer" is a wish; a Python check before streaming is a guarantee you can test.
- A good local fallback is a feature, not a compromise. It made the product cheaper, more private and more reliable to demo.
- Lecturers need control and evidence, not a verdict. Quoting the student's own words beside each judgement matters more than any score.
- Accessibility is easiest when designed in from the first screen: keyboard-first input, readable themes and narrow-screen layouts.

## What's next

- A pilot with a university module to measure lecturer review time, time to feedback, student readiness, completion by input mode and lecturer agreement with the supervisor's flags.
- Turning the Blackboard REST adapter into an LTI 1.3 tool with institutional single sign-on.
- Broader on-device speech recognition for accent equity and offline privacy.

## Built with

python, fastapi, sqlite, uvicorn, server-sent-events, model-context-protocol, json-rpc, python-ast, openai, gemini, anthropic, httpx, javascript, es-modules, html5, css3, web-speech-api, faster-whisper, blackboard-learn

## Try it out

- Repository: https://github.com/Solatyre/vivaprep-ai
- Project site: https://solatyre.github.io/vivaprep-ai/
- Pitch deck: https://solatyre.github.io/vivaprep-ai/slides.html

## Video demo

Video demo: [add YouTube or Vimeo link here]
