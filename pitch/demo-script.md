# Ownword — Extended Demo Reference

For the timed judging presentation, use [demo-plan.md](demo-plan.md) and [demo-cue-card.md](demo-cue-card.md). This older reference covers more features than comfortably fit in three minutes.

**Audience:** Reply “AI on Campus UK”.

**Core story:** Explain your work → get targeted practice → retry → lecturer reviews the evidence. Keep the architecture as supporting evidence. The seven-slide deck is a separate briefing; do not try to present it during this three-minute app walkthrough.
**Local app:** `http://127.0.0.1:8005/` · **Offline deck:** `pitch/slides.html`

> **Feature status:** the learning loop (`POST /api/vivas/{id}/redefend`), the class analytics view (`GET /api/lecturer/analytics`) and the memory-only engine switcher (`POST /api/llm/configure`, opened from the engine button in the footer) are implemented in the current build. Run the eight-case suite and rehearse the steps below on the running build before presenting. If a step behaves differently on the day, use the fallback in the table below and say so.

## Pre-flight, before the judges arrive

1. Launch `.\run.ps1`. Check `/api/health` and `/api/llm/status`; read the **AI Engine** indicator. A configured key does not establish a successful cloud response. Name the engine actually used; the Smart AST Structural Examiner is the local fallback. Do not enter a real API key on stage; the switcher is demonstrated with the local engine.
2. Download any report you want to retain, then use **Reset** in the footer. It clears only sessions marked **Practice run** and their reviews, not authored coursework. Keep **Practice run** checked for the judge walkthrough; untick it for sessions you want to keep. Rehearse the reset on this laptop rather than promising a measured two-second time.
3. In **Safety Checks**, run the eight-case suite. Continue only when the current result is **8 / 8 Passed**. These are deterministic rehearsal checks, not classroom efficacy results.
4. Open **Import Course** with **University / Institution** set to **University of Sheffield** and the sandbox source selected. The fixture is demonstration content, not a live Sheffield Blackboard connection or university endorsement.
5. Have the **Sample responses** ready. Rehearse with keyboard input; use voice only if this browser supports it and permission is granted. Browser speech recognition may use a remote service even though app assets are local.
6. Keep this script and the seven-slide deck available offline. The deck is a separate briefing; do not deliver its speaker notes inside this three-minute walkthrough.

## Opening line

“AI can help produce coursework. Students still need to explain it. Ownword turns their own submission into practice, targeted feedback and evidence a lecturer can review.”

## Current UI navigation

Secondary sections are closed by default. In **Import Course**, open **Choose your university**, then **Import a course or submission**. In **Lecturer Desk**, choose **Review** under **Needs your attention**; **Student review** opens for the selected student. Session counts and recent assessments are always visible. Expand **Class insights** for the heatmap. In **Safety Checks**, open **Run safety checks & results**. Themes and reading support are under **Reading & display**.

## 0:00–0:25 — University context to a live viva

**Do:** Show **University / Institution** (Sheffield, Manchester, Leeds, Imperial, Bristol, Custom). Select Sheffield, extract the **COM1001** sandbox assignment, show the **Prompt-Injection Quarantine** result and RPC trace, then **Sync to Ownword → Start Live Viva**. Keep **Practice run** checked and click **Start Live Viva**.

**Say:** “When students can generate coursework in seconds, lecturers need evidence of what they understand. We start with the assignment and rubric. This is our labelled university sandbox. Our Blackboard MCP server quarantines this planted injection before the pack reaches the viva.”

## 0:25–0:45 — A question grounded in this submission

**Do:** Point to the **AI Engine** status, the formatted examiner question, the rubric and line citation chips. Click **Strong Technical Defense**; it submits immediately. Point to **Devil's Advocate** and the follow-up challenge.

**Say:** “The question refers to this student's code. The current engine is [read the actual status]. A grounded explanation changes the next question: the supervisor escalates to an edge case rather than repeating a fixed quiz. The score is a heuristic summary of this session; it is not proof of who wrote the submission.”

## 0:45–1:15 — Safety and lecturer authority

**Do:** Click **Test Prompt Injection**; it submits immediately. Show the blocked result. Click **Vague / Copy-Pasted Answer** three times, waiting for each response. When the session pauses, open **Lecturer Desk**, select the student under **Students waiting**, and click **Add guidance**. Enter: “Ask them to trace low and high on a one-element list where the key is missing.” Select **Supportive Scaffold**, click **Resume Live Viva**, then **Return to Live Viva**.

**Say:** “The override attempt is blocked in Python. Repeated difficulty prompts support, then a human checkpoint. The lecturer sees the transcript and agent trace, adds a coaching cue, and resumes this same session. The lecturer stays in control.”

## 1:15–2:15 — Learning loop: teach, practise, measure

**Do, in order:**
1. Click **Finish & Generate Dossier** in the Live Viva tab. The viva is now completed.
2. In the **Micro-Study Lab** (same tab), read the weakest criterion below 70: the criterion name, its before score, the exact lecture note(s) and the submission lines they refer to.
3. Click **Re-Defend Weakest Criterion**. This saves the before baseline once and shows the study card. Nothing is scored yet, and the app writes no answer for the student.
4. Type your own answer in the composer and click **Submit Practice Answer** (or Ctrl+Enter).
5. When the turn completes, the **Learning delta & student evidence** panel shows **Before → After (+X pp)** for that criterion, with the student quotes from both attempts.
6. Click **Re-generate Dossier**. The regenerated dossier includes the Learning Delta section and quotes. Then click **Download Markdown Dossier** if you want to keep it.

**Say:** “The weakest criterion gets a short study card built from our lecture notes and this student's own lines. The student answers in their own words. The before and after are the score for this session only, shown in percentage points. The system does not invent an answer, and it never counts a generated question as student evidence.”

**If short on time:** open the micro-study card and say the delta appears only after an actual answer. Do not click **Re-Defend Weakest Criterion** without a real typed answer to submit.

## 2:15–3:00 — Evidence, class view and reset

**Do:** Show the **University Assessment & Authorship Report** with its quoted evidence and learning delta. Point to **Advisory Only — Human Lecturer Retains Final Grading Authority**. Click **Download Markdown Dossier**; indicate **Print Report** without opening the print dialog. Open **Lecturer Desk** and show the **Class insights** (criteria averages by assignment and the top struggling criteria), then **What should I teach next?** for the recommended next-lecture focus. Then click the engine button in the footer: the engine dialog opens. Show that the key field is empty and the key is held in memory only, and that the local engine is selected. Do not enter a real key and do not apply a cloud engine on stage. Run the eight-case suite in **Safety Checks** and show the actual result. Use **Reset** after the download.

**Say:** “The outcome is a reviewable report with the student's own words beside each judgement. The class heatmap points lecturers to where a cohort struggled. A keyed cloud engine would stay in memory only, and this demo does not call a paid service. The eight checks test security and workflow. A university pilot would separately measure usefulness, workload and learning. We are ready to test that with teaching staff.”

**Synthetic baseline:** if the class view shows fewer than three real vivas, it displays a separately labelled **synthetic baseline**. Say so. Never describe it as cohort data.

## Recovery and honest answers

| Situation | Action |
|---|---|
| Cloud request fails | Allow the fallback, read the actual engine status, and continue. Cloud failure can add delay; do not promise instant failover. |
| Microphone unavailable | Type or use the prepared quick-test inputs; say browser voice is optional. |
| A turn is still processing | Wait for the response before sending the next one. Do not stack clicks. |
| Re-defence fails or is slow | Show the micro-study card and the existing dossier; say the delta appears only after an actual answer. |
| An eval fails | Show the actual result. Use a previously recorded rehearsal only if clearly labelled with its date. |
| Need a clean booth state | Download the report, then **Reset**. Reopen **Import Course** and choose the sandbox. |
| Asked whether scores identify cheating | They do not establish authorship or misconduct. They organise evidence for human review. |
| Asked whether students learn more | One session's heuristic before and after is not lasting learning. Retention is a pilot measure, not a demo result. |
| Asked about the cloud key | It is held in session memory only, never written to disk, logs, SQLite or the browser. Live cloud behaviour is not shown on stage. |
| Asked about campus impact | The pilot has not run. Proposed measures are review time, feedback turnaround, student readiness, accessible completion and re-teaching focus. |

## Evidence behind the pitch

Use the verified source notes in [evidence.md](evidence.md). HEPI and Jisc provide UK higher-education context; EEF supplies school-level feedback principles. None validates Ownword's effectiveness. The illustrative workload is **300 students × 15 minutes = 75 hours**, not a measured time saving.

## Closing line

“Ownword makes assessment a chance to practise and explain, while keeping the lecturer in control. Our next step is a small teaching pilot to test usefulness and workload.”
