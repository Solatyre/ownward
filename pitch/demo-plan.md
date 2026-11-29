# Ownward — Reply demo plan

**Format:** three-minute core demo, then questions. Confirm the organiser's actual time allowance before presenting.
**App:** http://127.0.0.1:8005/
**Story:** Explain your work → targeted practice → evidence for your lecturer.

Use this plan instead of trying to fit the full feature tour in `demo-script.md` into three minutes. Timings are targets: rehearse twice on the presentation laptop with a stopwatch.

## Team roles

- **Presenter:** explains the student and lecturer benefits; speaks to judges rather than reading the screen.
- **Operator:** controls the app, waits for responses, watches the clock and points to evidence. Keeps this plan on paper or another device.
- With one presenter, pause speaking while typing. With two, only one person speaks at a time.

## Ten minutes before judging

1. Start the app with `powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Port 8005`. Hide notifications and unrelated tabs.
2. Use the engine you have successfully rehearsed. Read the footer indicator. Name the actual engine, including the local structural fallback if that is running. Do not configure keys on stage.
3. Open **Safety Checks → Run safety checks & results → Run 8-Case Automated Eval Suite**. Verify the actual **8/8** result. Run this before the presentation, not during it. If it fails, investigate or use a clearly labelled earlier recording; do not claim a current pass.
4. Preserve any needed reports before using **Reset**. It clears sessions marked **Practice run** and their reviews. Do not reset after preparing backup sessions.
5. Choose **[COM1001] Binary Search & Inventory Lookup Lab** in Practice Viva. Use **Demo Student** as the name; keep **Practice run** checked. Describe the assignment as demonstration material.
6. Rehearse the opening answer and completion. Verify that a criterion below 70 produces a study card and that a real retry can be demonstrated. If no weak criterion is available, use another rehearsed session rather than manufacturing a result.
7. Prepare a completed rehearsal with report evidence and a study card. Label it **Prepared rehearsal** when shown. Make a local backup recording if you plan to rely on one; this plan does not supply a recording.
8. Set Studio Light, normal text size, Focus mode off. Close Reading & display. Use typing for the main demo; microphone support and permissions vary.
9. Return to the clean Practice Viva setup screen. Do not present all seven slides alongside this three-minute walkthrough; the deck is separate supporting material.

## Three-minute core demo

### 0:00–0:20 — The problem

**Operator:** Leave the setup screen still.

**Presenter:**
> “AI can help produce coursework. Students still need to explain it. Ownward gives them a place to practise with their own submission, get help where they struggle, and give their lecturer evidence to review.”

**Fallback:** If the app cannot load, use your local recording, introduced as a recorded rehearsal. Do not spend the slot fixing the server.

### 0:20–0:50 — The student's own work

**Operator:** Briefly open **Review or upload your submission**, point to the code, close it, and click **Start Live Viva**. Wait for the response. Point to the examiner's question and a submission-line citation.

**Presenter:**
> “This is our sample coursework. The question refers to this submission and its rubric, so the student has to explain their reasoning. They can type or speak. Today we're using [actual engine name].”

**Fallback:** Explain the visible submission while waiting. After roughly ten seconds without progress, switch to the prepared rehearsal and identify it clearly.

### 0:50–1:20 — Answer and follow up

**Operator:** Enter a short answer that responds to the actual question. Click **Send Defense**, wait, then point to the follow-up.

For a matching binary-search question, an illustrative answer is:
> “The input must be sorted. When the middle item is below the target, the target cannot be in the lower half, so low moves to mid plus one. Otherwise the upper boundary moves down.”

Do not paste that answer if the question concerns something else. A rehearsed answer is acceptable; do not describe it as spontaneous. Alternatively, use **Sample responses → Strong Technical Defense**, explicitly introduced as a built-in demonstration answer.

**Presenter:**
> “The response becomes evidence for the next step. A confident explanation can lead to an edge case; difficulty can lead to more support. The goal is useful practice, not just another generated answer.”

**Fallback:** Describe the actual follow-up. Do not promise a particular mode change or score.

### 1:20–2:10 — Turn a gap into practice

**Operator:**

1. Click **Finish & Generate Dossier**.
2. Open **Study lab · re-defend weak spots** and point to the weakest criterion.
3. Click **Re-Defend Weakest Criterion**. Read the study card and question.
4. Enter a relevant answer, then **Submit Practice Answer**.
5. Show the actual before/after result and student evidence.

**Presenter:**
> “Finishing the session is not the end of the learning. A weak criterion leads to focused study and another attempt. This comparison uses the student's actual answers. It is a heuristic change within this session—not proof of lasting learning.”

**Time cut:** If it is already **1:50** before the retry is submitted, show the study card and explain that the comparison appears only after an actual answer. Move on rather than rushing.

**Fallback:** If no weak criterion is available, say so and show the labelled prepared rehearsal. If the score does not improve, show that honestly; practice is not a guaranteed score increase.

### 2:10–2:40 — The lecturer's view

**Operator:** If the retry completed, click **Re-generate Dossier**. Point to one quoted student response. Switch to **Lecturer Desk** and show the visible **Session summary**, **Needs your attention**, and **Recent assessments**. Search for Demo Student if helpful.

**Presenter:**
> “Now let's see what the lecturer receives. The report preserves the student's words. The lecturer can see recent sessions and students needing support, then inspect the evidence. These scores are advisory; the lecturer keeps the final assessment decision.”

**Fallback:** An empty attention queue is fine: say no intervention is waiting in this session. Do not fabricate a pending review. If report regeneration is slow, identify the existing report as the earlier version.

### 2:40–3:00 — Close

**Operator:** Stop clicking. Leave Lecturer Desk visible.

**Presenter:**
> “For Reply's AI on Campus challenge, we're connecting practice, assessment and teaching: students explain their work, get targeted help, and lecturers stay in control. Our next step is a teaching pilot to test usefulness and workload. Ownward makes coursework the start of a learning conversation.”

**Stop at three minutes.** Invite questions instead of starting another feature tour.

## Optional follow-ups

### Lecturer intervention — 60–90 seconds

Use a separately prepared paused rehearsal, labelled honestly, or create one live if time allows:

1. In an active viva, open **Sample responses**. Submit **Vague / Copy-Pasted Answer** three times, waiting for each response. Identify these as built-in demo answers.
2. In **Lecturer Desk → Needs your attention**, click **Review** or **Add guidance** for the student.
3. Under **Student review → Coaching guidance**, enter: “Ask them to trace low and high on a one-element list where the key is missing.” Select **Supportive Scaffold**.
4. Click **Resume Live Viva**, then **Return to Live Viva**. Show the actual resumed session.

**Say:** “When the student gets stuck, the lecturer can intervene and resume the same session.”

**Fallback:** Show the prepared paused review and explain the controls. Do not claim a successful resume unless it occurred.

### Course import — 30–45 seconds

Open **Import Course → Choose your university**, then **Import a course or submission**. Show a labelled sandbox or prepared export, extract the pack, and inspect it. **Sync to Ownward → Start Live Viva** is available if another session is needed.

**Say:** “We start with an assignment, rubric and submission. This is a demonstration catalogue, not a live institutional deployment.”

**Fallback:** Show a previously extracted pack. Do not attempt real university login or enter tokens on stage.

### Accessibility — 15–20 seconds

Open **Reading & display**, select **Warm Dyslexia**, increase text size, then close the panel. Restore the presentation theme afterwards.

**Say:** “Students can adjust presentation and use keyboard input. Speech is optional.”

**Fallback:** Describe the available controls if time is short; do not claim independent accessibility certification.

### Technical depth — 30–45 seconds

Open **Behind the scenes · 4-agent safety & adaptation trace**. Explain the analyst, supervisor, examiner and guardrail responsibilities. In Safety Checks, show the result obtained during preflight, identifying it as that run.

**Say:** “The workflow exposes its stages, and Python enforces the guardrails. Eight isolated checks cover security and workflow behaviour; they do not validate educational effectiveness.”

**Fallback:** Use a labelled rehearsal trace. Do not imply each processing stage is an independent autonomous LLM.

## If the slot is only 90 seconds

| Time | Show |
|---|---|
| 0:00–0:15 | Problem and setup screen. |
| 0:15–0:45 | Start, grounded question, one answer. |
| 0:45–1:05 | Follow-up; explain targeted practice. |
| 1:05–1:20 | Lecturer overview and a labelled prepared report. |
| 1:20–1:30 | Reply connection and close. |

Skip import, live intervention, settings, configuration and on-stage evals.

## Backup recording — 75-second shot list

Record after a successful rehearsal, save locally and test playback without a network. Introduce it as **Recorded rehearsal**.

| Time | Capture | Voiceover point |
|---|---|---|
| 0–10 s | Setup and sample submission | Students need to explain their own work. |
| 10–30 s | Grounded question, answer, follow-up | Practice follows the submission and the response. |
| 30–50 s | Study card, actual retry and actual result | A gap becomes another opportunity to practise. |
| 50–65 s | Quoted report evidence and Lecturer Desk | Lecturers inspect evidence and remain in control. |
| 65–75 s | Closing screen | Practice, assessment and teaching connected. |

Do not edit a failed action to imply success or invent a score gain.

## Likely questions

| Question | Answer |
|---|---|
| Why not a chatbot? | This connects the submission, rubric, structured practice, retained student evidence and lecturer intervention. Show those connections. |
| Is this a cheating detector? | No. Scores do not establish authorship or misconduct. |
| Does it improve learning? | Not yet established. A pilot would measure usefulness and retention. |
| Is Blackboard live? | The main demo is a labelled sandbox. An adapter exists; institutional deployment is not demonstrated. |
| What is the AI doing? | Name the actual engine and distinguish generation from deterministic analysis, scoring and guardrails. |
| What would you measure next? | Student readiness, lecturer review time, accessible completion and retention after practice. |

## Rehearsal sign-off

- [ ] Actual engine identified and working.
- [ ] Current 8/8 result checked.
- [ ] Main path rehearsed twice within three minutes.
- [ ] Study path verified with a real answer.
- [ ] Prepared-session fallback labelled.
- [ ] Recording made and playable, if relying on it.
- [ ] No real student data, credentials or unrelated notifications visible.
- [ ] Both presenters know the 1:50 time cut and closing line.
