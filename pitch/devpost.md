# Ownward

## Elevator pitch

Turn coursework into a conversation. Ownward helps students explain their work, practise weak areas and get support from their lecturer.

## Inspiration

Producing an assignment and understanding it are different things. As AI becomes part of university life, students need opportunities to explain their reasoning, recognise gaps and practise without the pressure of a formal assessment.

Lecturers need useful evidence too: what can a student explain, where are they struggling, and who needs a conversation? We built Ownward around that shared need. Rather than treating every uncertain answer as misconduct, it creates a practice-and-feedback loop with a lecturer in control.

## What it does

Ownward turns a code or essay submission and its rubric into a guided practice viva. Students answer questions about their own work by typing or, where supported, speaking. Questions can refer to specific submission lines, and the workflow can move between introductory questions, deeper challenges and supportive scaffolding.

After a session, students can revisit a weak rubric criterion, read a focused study card and submit another answer. A report preserves their responses and compares the session's heuristic scores before and after practice. The result can improve, stay unchanged or decline; we do not manufacture progress.

Lecturer Desk shows session counts, students needing attention and searchable assessments. When a session pauses for review, a lecturer can inspect the evidence, add guidance and resume it. Class insights help surface topics that may need further teaching.

Reading controls include four colour themes, adjustable text size and Focus mode. Keyboard input works without a microphone; speech features depend on browser support.

## Why it fits Reply — AI on Campus UK

Ownward connects three parts of university education: practice, assessment and teaching. The student gains a space to explain and retry. The lecturer gains reviewable evidence and intervention controls. Coursework becomes the beginning of a learning conversation, rather than simply a file to mark.

This is a prototype aligned with the track's education theme. We are not claiming a verified Level 1–3 classification or an institutional deployment.

## How we built it

The backend uses Python, FastAPI and SQLite. A four-stage orchestration pipeline separates submission analysis, session supervision, examiner response generation and guardrail checks. Server-Sent Events expose progress to the interface. These are inspectable workflow responsibilities, not a claim that four independent autonomous language models are running.

Cloud-provider adapters support OpenAI, Gemini and Anthropic. A local structural engine provides a no-key fallback. The demonstration should identify the engine actually used; provider-mock tests do not prove live cloud response quality.

A Blackboard MCP server supplies typed tools for course and assignment import. The demonstration uses labelled sandbox catalogues or local exports. A live REST adapter exists, but institutional credentials and deployment have not been demonstrated.

The frontend uses HTML, CSS and native JavaScript modules, with no frontend build step or external asset CDN. Python guardrails check injection attempts and answer leakage, redact configured PII patterns before cloud calls, and enforce a per-turn tool budget. Lecturer updates use version checks to prevent stale decisions from silently overwriting newer ones.

## Challenges we ran into

The most important design challenge was keeping the product focused. An early interface exposed too many technical controls. We reworked it into a student practice workspace and a separate lecturer review flow, while keeping detailed traces available when needed.

We also had to preserve the distinction between a generated question and student evidence. A retry only becomes assessable after the student submits an actual answer. The original baseline is retained so later comparisons remain traceable.

Another challenge was making lecturer intervention reliable. A paused session must resume with the right guidance, without losing its history or accepting conflicting updates from two reviewers.

## Accomplishments that we're proud of

- A working path from submission-grounded practice to targeted study, retry and lecturer review.
- Reports that retain quoted student evidence rather than presenting only a score.
- Code-enforced guardrails and an isolated eight-case evaluation suite.
- Automated coverage of the demo workflow, API contracts, provider mocks and MCP behaviour.
- Adjustable reading controls tested across four themes and narrow screens, including enlarged text.

The latest release-check results should accompany the repository. These tests establish specific software behaviours; they are not evidence of educational effectiveness or a complete independent accessibility audit.

## What we learned

Useful educational AI needs more than a convincing answer. Students need a clear next step, lecturers need evidence they can question, and the interface needs to make both tasks straightforward. Exposing every technical feature at once makes that harder.

We also learned to distinguish working software from validated outcomes. A change in a heuristic score is something to inspect, not proof that a student has learned or that the system can establish authorship.

## What's next for Ownward

Our next step is a small teaching pilot with student and lecturer feedback. We would measure usefulness, student readiness, review time, accessible completion and whether understanding persists after the session.

Further work includes institutional authentication, deployment controls, broader rubric validation and more private speech options. Ownward remains a formative prototype: it does not determine grades or establish misconduct.

## Built with

Python, FastAPI, SQLite, JavaScript, HTML, CSS, Server-Sent Events, Model Context Protocol, Python AST, Playwright, Web Speech API, OpenAI/Gemini/Anthropic adapters, Blackboard Learn REST adapter.
