import { api } from './api.js';
import { h, append, clear, chip, announce, clampPct, formatMs } from './dom.js';

export function createLecturerView(root, ctx) {
  const state = {
    reviews: [],
    selectedReviewId: '',
    selectedDetail: null,
    guidanceText: '',
    modeOverride: 'supportive_scaffold',
    resumedVivaId: '',
    busy: false,
    errorMsg: '',
    infoMsg: '',

    // New assignment authoring form
    authorCourseCode: 'COM3012',
    authorTitle: 'Distributed Consensus & Raft Log Replication',
    authorType: 'code',
    authorDescription: 'Defend leader election safety, log matching invariants, and network partition handling.',
    authorRubricRaw:
      'Invariant Reasoning | 40 | Explains Election Safety and Log Matching invariants\nEdge Cases & Faults | 35 | Handles split-vote and stale term RPCs\nComplexity & Clarity | 25 | Justifies heartbeat timers and message overhead',
    authorSample:
      'def handle_append_entries(state, term, leader_id, prev_idx, entries):\n    if term < state.current_term:\n        return False\n    state.current_term = term\n    state.log = state.log[:prev_idx + 1] + entries\n    return True\n',
    authorBusy: false,
    authorNotice: '',

    // Cohort analytics (real data by default; synthetic baseline is an explicit opt-in)
    analytics: null,
    analyticsError: '',
    analyticsLoading: false,
    syntheticEnabled: false,
  };

  async function loadAnalytics(restoreFocusId = null) {
    state.analyticsLoading = true;
    state.analyticsError = '';
    try {
      state.analytics = await api.lecturerAnalytics(state.syntheticEnabled);
    } catch (err) {
      state.analyticsError = `Cohort analytics unavailable: ${err.message}`;
    } finally {
      state.analyticsLoading = false;
      render();
      if (restoreFocusId) document.getElementById(restoreFocusId)?.focus();
    }
  }

  function criteriaBars(criteria) {
    return h(
      'div',
      { class: 'stack analytics-bars', style: { gap: '10px' } },
      criteria.map((c) => {
        const pct = clampPct(c.average_score <= 1 && c.average_score > 0 ? c.average_score * 100 : c.average_score);
        const name = c.criterion_name || c.criterion_id || 'Criterion';
        return h(
          'div',
          { class: 'rubric-item' },
          h(
            'div',
            { class: 'rubric-meta' },
            h('span', { class: 'rubric-name' }, name),
            h('span', { class: 'rubric-score' }, `${pct}% avg · ${Number(c.student_count) || 0} student${Number(c.student_count) === 1 ? '' : 's'}`)
          ),
          h(
            'div',
            {
              class: 'progress-track',
              role: 'progressbar',
              'aria-label': `${name} cohort average`,
              'aria-valuenow': String(pct),
              'aria-valuemin': '0',
              'aria-valuemax': '100',
            },
            h('div', { class: `progress-fill ${pct < 70 ? 'progress-fill--warn' : ''}`, style: { width: `${pct}%` } })
          )
        );
      })
    );
  }

  function analyticsBody(a, label) {
    const criteria = Array.isArray(a.criteria) ? a.criteria : [];
    const struggling = Array.isArray(a.top_struggling_criteria) ? a.top_struggling_criteria : [];
    const reasons = Array.isArray(a.hitl_pause_reasons) ? a.hitl_pause_reasons : [];
    return h(
      'div',
      { class: 'stack' },
      label ? h('p', { class: 'chip chip--sky', style: { alignSelf: 'flex-start' } }, label) : null,
      h(
        'div',
        { class: 'row' },
        chip(`Cohort size: ${Number(a.cohort_size) || 0}`, 'indigo'),
        chip(`Guardrail blocks: ${Number(a.guardrail_blocks) || 0}`, Number(a.guardrail_blocks) > 0 ? 'rose' : '')
      ),
      criteria.length
        ? criteriaBars(criteria)
        : h('p', { class: 'muted', style: { margin: '0' } }, 'No scored criteria yet. Complete a viva to populate the cohort view.'),
      h(
        'div',
        { class: 'split-grid' },
        h(
          'section',
          { class: 'kpi-card' },
          h('h3', { class: 'kpi-label' }, 'Top struggling criteria'),
          struggling.length
            ? h(
                'ul',
                { class: 'dossier-list' },
                struggling.map((s) =>
                  h('li', null, typeof s === 'string' ? s : `${s.criterion_name || s.criterion_id || 'Criterion'}${s.average_score !== undefined ? ` (${clampPct(s.average_score)}%)` : ''}`)
                )
              )
            : h('p', { class: 'muted', style: { margin: '0' } }, 'None identified.')
        ),
        h(
          'section',
          { class: 'kpi-card' },
          h('h3', { class: 'kpi-label' }, 'HITL pause reasons'),
          reasons.length
            ? h(
                'ul',
                { class: 'dossier-list' },
                reasons.map((r) => h('li', null, `${String(r.reason || 'unspecified').replace(/_/g, ' ')}: ${Number(r.count) || 0}`))
              )
            : h('p', { class: 'muted', style: { margin: '0' } }, 'No pauses recorded.')
        )
      ),
      a.recommended_focus
        ? h(
            'div',
            { class: 'banner banner--indigo' },
            h('div', null, h('p', { class: 'banner-title' }, 'Recommended focus for the next lecture'), h('p', { class: 'banner-body' }, String(a.recommended_focus)))
          )
        : null
    );
  }

  function buildAnalyticsCard() {
    const a = state.analytics;
    const synth = a && a.synthetic_baseline && typeof a.synthetic_baseline === 'object' ? a.synthetic_baseline : null;
    return h(
      'section',
      { id: 'lecturer-analytics', class: 'card stack', 'aria-labelledby': 'analytics-title' },
      h(
        'div',
        { class: 'card-header' },
        h(
          'div',
          null,
          h('h2', { id: 'analytics-title', class: 'card-title' }, 'Cohort Analytics: Next-Lecture Focus'),
          h('p', { class: 'card-subtitle' }, 'Real vivas only, grouped by assignment and criterion. Advisory; no student is graded here.')
        ),
        h('button', { type: 'button', class: 'btn btn--sm', disabled: state.analyticsLoading, onClick: () => loadAnalytics() }, state.analyticsLoading ? 'Loading…' : 'Refresh')
      ),
      state.analyticsError ? h('div', { class: 'banner banner--rose', role: 'alert' }, h('p', { class: 'banner-body' }, state.analyticsError)) : null,
      !a && !state.analyticsError ? h('p', { class: 'muted', style: { margin: '0' } }, 'Loading cohort analytics…') : null,
      a ? analyticsBody(a, null) : null,
      a && a.synthetic_available
        ? h(
            'label',
            { class: 'demo-session-option', for: 'analytics-synthetic-toggle' },
            h('input', {
              id: 'analytics-synthetic-toggle',
              type: 'checkbox',
              checked: state.syntheticEnabled,
              onChange: (e) => {
                state.syntheticEnabled = e.target.checked;
                loadAnalytics('analytics-synthetic-toggle');
              },
            }),
            'Fewer than 3 real vivas. Show a clearly labelled synthetic baseline (illustrative only, never mixed into real counts).'
          )
        : null,
      synth ? analyticsBody(synth, 'SYNTHETIC BASELINE — illustrative, not real students') : null
    );
  }

  async function loadReviews(focusReviewId = null) {
    state.busy = true;
    state.errorMsg = '';
    render();
    try {
      const res = await api.listReviews();
      const items = Array.isArray(res) ? res : res.items || res.reviews || [];
      state.reviews = items;
      const pendingCount = items.filter((r) => r.status === 'pending' || !r.status).length;
      ctx.updateHitlBadge(pendingCount);

      if (focusReviewId && items.some((r) => String(r.id) === String(focusReviewId))) {
        await selectReview(focusReviewId);
      } else if (items.length > 0) {
        const target = items.find((r) => r.status === 'pending') || items[0];
        await selectReview(target.id);
      } else {
        state.selectedReviewId = '';
        state.selectedDetail = null;
      }
    } catch (err) {
      state.errorMsg = `Failed to load Lecturer HITL queue: ${err.message}`;
    } finally {
      state.busy = false;
      render();
    }
  }

  async function selectReview(reviewId) {
    state.selectedReviewId = reviewId;
    state.errorMsg = '';
    try {
      const detail = await api.getReview(reviewId);
      state.selectedDetail = detail.review || detail;
      if (!state.guidanceText) {
        state.guidanceText =
          'Guide the student step by step to trace their loop/invariant with a 3-element concrete example without revealing the answer.';
      }
    } catch (err) {
      state.errorMsg = `Could not inspect review ${reviewId}: ${err.message}`;
    }
    render();
  }

  async function submitDecision(action) {
    const rev = state.selectedDetail;
    if (!rev || state.busy) return;
    if (action === 'resume' && !state.guidanceText.trim()) {
      state.errorMsg = 'Please enter lecturer coaching guidance or a custom follow-up question before resuming.';
      render();
      return;
    }

    state.busy = true;
    state.errorMsg = '';
    state.infoMsg = '';
    render();
    try {
      const payload = {
        action,
        guidance: state.guidanceText.trim(),
        lecturer_guidance: state.guidanceText.trim(),
        mode_override: state.modeOverride,
        next_mode: state.modeOverride,
        expected_version: rev.version ?? 1,
        version: rev.version ?? 1,
      };
      const res = await api.resumeReview(rev.id, payload);
      state.resumedVivaId = res.viva_id || rev.viva_id || (res.viva && res.viva.id) || '';
      state.infoMsg =
        action === 'finalize'
          ? `Approved & finalized viva ${state.resumedVivaId}.`
          : `Resumed live viva ${state.resumedVivaId} with lecturer guidance in ${state.modeOverride.replace(/_/g, ' ')} mode.`;
      state.guidanceText = '';
      announce(state.infoMsg);
      await loadReviews(rev.id);
      ctx.emit('telemetry-updated');
    } catch (err) {
      state.errorMsg =
        err.status === 409
          ? 'Version conflict (409): This checkpoint was already updated. Refreshing queue…'
          : `Override rejected: ${err.message}`;
      if (err.status === 409) await loadReviews();
    } finally {
      state.busy = false;
      render();
    }
  }

  async function createNewAssignment(ev) {
    ev.preventDefault();
    if (state.authorBusy) return;
    state.authorBusy = true;
    state.authorNotice = '';
    state.errorMsg = '';
    render();

    try {
      const rubric = state.authorRubricRaw
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line, idx) => {
          const parts = line.split('|').map((p) => p.trim());
          return {
            id: `crit_${idx + 1}`,
            name: parts[0] || `Criterion ${idx + 1}`,
            weight: Number(parts[1]) || Math.round(100 / Math.max(1, idx + 1)),
            criteria: parts[2] || parts[0] || '',
          };
        });

      const res = await api.createAssignment({
        course_code: state.authorCourseCode.trim() || 'MOD101',
        title: state.authorTitle.trim(),
        type: state.authorType,
        language: state.authorType === 'code' ? 'python' : 'markdown',
        description: state.authorDescription.trim(),
        rubric,
        sample_submission: state.authorSample,
      });
      const createdId = (res.assignment && res.assignment.id) || res.id;
      state.authorNotice = `Created assignment "${state.authorTitle}" (${state.authorCourseCode}). Now available in Live Viva!`;
      announce(state.authorNotice);
      ctx.emit('assignment-synced', { assignmentId: createdId });
    } catch (err) {
      state.errorMsg = `Could not create assignment: ${err.message}`;
    } finally {
      state.authorBusy = false;
      render();
    }
  }

  function reasonTone(reason) {
    if (reason === 'integrity_flag') return 'rose';
    if (reason === 'low_authorship_confidence') return 'amber';
    return 'amber';
  }

  function render() {
    clear(root);
    const rev = state.selectedDetail;
    const isPending = rev && (rev.status === 'pending' || !rev.status);

    const queueCard = h(
      'div',
      { class: 'card stack' },
      h(
        'div',
        { class: 'card-header' },
        h(
          'div',
          null,
          h('h2', { class: 'card-title' }, 'Paused Viva HITL Queue'),
          h('p', { class: 'card-subtitle' }, 'Atomic SQLite checkpoints awaiting lecturer review')
        ),
        h(
          'button',
          { type: 'button', class: 'btn btn--sm', disabled: state.busy, onClick: () => loadReviews() },
          state.busy ? 'Refreshing…' : 'Refresh'
        )
      ),
      state.reviews.length > 0
        ? h(
            'div',
            { class: 'stack', style: { gap: '8px' } },
            state.reviews.map((r) => {
              const conf = r.confidence_at_pause ?? r.authorship_confidence ?? r.confidence ?? 0;
              const confPct = conf <= 1 && conf > 0 ? Math.round(conf * 100) : clampPct(conf);
              const selected = String(r.id) === String(state.selectedReviewId);
              return h(
                'button',
                {
                  type: 'button',
                  class: `review-item ${selected ? 'review-item--selected' : ''}`,
                  onClick: () => selectReview(r.id),
                },
                h(
                  'div',
                  { class: 'row row--between', style: { width: '100%' } },
                  h('strong', null, r.student_name || `Viva ${r.viva_id}`),
                  chip(r.status || 'pending', r.status === 'pending' ? 'amber' : 'emerald')
                ),
                h(
                  'div',
                  { class: 'row' },
                  chip(r.reason_code || 'circular_impasse', reasonTone(r.reason_code)),
                  chip(`Authorship ${confPct}%`, confPct < 40 ? 'rose' : 'indigo'),
                  chip(`v${r.version ?? 1}`, '')
                )
              );
            })
          )
        : h(
            'div',
            { class: 'empty-state' },
            'No paused vivas in the queue yet. Trigger 3 vague answers in Live Viva (using the Judge Quick-Test Bar) to see an automatic HITL pause!'
          )
    );

    const detailCard = rev
      ? h(
          'div',
          { class: 'card card--elevated stack' },
          h(
            'div',
            { class: 'card-header' },
            h(
              'div',
              null,
              h('h2', { class: 'card-title' }, `HITL Checkpoint: ${rev.student_name || rev.viva_id}`),
              h('p', { class: 'card-subtitle' }, `Review ID: ${rev.id} · Viva ID: ${rev.viva_id} · Optimistic Lock v${rev.version ?? 1}`)
            ),
            h(
              'div',
              { class: 'row' },
              chip(rev.reason_code || 'circular_impasse', reasonTone(rev.reason_code)),
              chip(rev.status || 'pending', isPending ? 'amber' : 'emerald')
            )
          ),

          rev.reason_summary
            ? h('div', { class: 'banner banner--amber' }, h('p', { class: 'banner-body' }, rev.reason_summary))
            : null,

          rev.submission_snapshot || rev.submission || rev.submission_code
            ? h(
                'div',
                { class: 'stack', style: { gap: '6px' } },
                h('h3', { class: 'field-label', style: { margin: '0' } }, 'Student Submission Snapshot'),
                h('pre', { class: 'code-block', style: { maxHeight: '200px' } }, rev.submission_snapshot || rev.submission || rev.submission_code)
              )
            : null,

          Array.isArray(rev.agent_trace) && rev.agent_trace.length > 0
            ? h(
                'div',
                { class: 'stack', style: { gap: '6px' } },
                h('h3', { class: 'field-label', style: { margin: '0' } }, 'Intermediate 4-Agent Reasoning Trace'),
                h(
                  'div',
                  { class: 'table-wrap' },
                  h(
                    'table',
                    { class: 'data-table' },
                    h('thead', null, h('tr', null, h('th', null, 'Agent'), h('th', null, 'Summary'), h('th', null, 'Latency'))),
                    h(
                      'tbody',
                      null,
                      rev.agent_trace.map((step) =>
                        h(
                          'tr',
                          null,
                          h('td', { class: 'mono' }, step.agent || step.name || '—'),
                          h('td', null, step.summary || step.detail || step.message || '—'),
                          h('td', { class: 'mono' }, formatMs(step.latency_ms))
                        )
                      )
                    )
                  )
                )
              )
            : null,

          Array.isArray(rev.guardrail_log) && rev.guardrail_log.length > 0
            ? h(
                'div',
                { class: 'stack', style: { gap: '6px' } },
                h('h3', { class: 'field-label', style: { margin: '0' } }, 'Guardrail Audit Log'),
                h(
                  'div',
                  { class: 'row' },
                  rev.guardrail_log.map((g) => {
                    const isBlocked = g.blocked === true || g.status === 'blocked';
                    return chip(
                      `${g.gate || g.name || g.guardrail || 'check'}: ${g.status ? String(g.status).toUpperCase() : isBlocked ? 'BLOCKED' : 'PASS'}`,
                      isBlocked ? 'rose' : 'emerald'
                    );
                  })
                )
              )
            : null,

          // Override Controls
          h(
            'div',
            { class: 'stack', style: { gap: '10px', paddingTop: '6px', borderTop: '1px solid var(--border-subtle)' } },
            h(
              'div',
              { class: 'field' },
              h('label', { class: 'field-label', for: 'hitl-guidance-input' }, 'Lecturer Custom Question / Coaching Cue (Anti-Spoiler Checked)'),
              h('textarea', {
                id: 'hitl-guidance-input',
                class: 'textarea',
                disabled: !isPending || state.busy,
                value: state.guidanceText,
                placeholder: 'Enter a tailored follow-up probe or scaffold cue for the Examiner to deliver…',
                onInput: (e) => {
                  state.guidanceText = e.target.value;
                },
              })
            ),
            h(
              'div',
              { class: 'row row--between' },
              h(
                'div',
                { class: 'field', style: { maxWidth: '280px' } },
                h('label', { class: 'field-label', for: 'hitl-mode-select' }, 'Override Examiner Mode'),
                h(
                  'select',
                  {
                    id: 'hitl-mode-select',
                    class: 'select',
                    disabled: !isPending || state.busy,
                    value: state.modeOverride,
                    onChange: (e) => {
                      state.modeOverride = e.target.value;
                    },
                  },
                  h('option', { value: 'supportive_scaffold' }, 'Supportive Scaffold'),
                  h('option', { value: 'socratic_deep_dive' }, 'Socratic Deep-Dive'),
                  h('option', { value: 'devils_advocate' }, "Devil's Advocate"),
                  h('option', { value: 'warmup_ownership' }, 'Ownership Warm-Up')
                )
              ),
              h(
                'div',
                { class: 'row' },
                h(
                  'button',
                  {
                    type: 'button',
                    class: 'btn btn--primary',
                    disabled: !isPending || state.busy,
                    onClick: () => submitDecision('resume'),
                  },
                  'Resume Live Viva'
                ),
                h(
                  'button',
                  {
                    type: 'button',
                    class: 'btn btn--emerald',
                    disabled: !isPending || state.busy,
                    onClick: () => submitDecision('finalize'),
                  },
                  'Approve & Finalize'
                )
              )
            )
          )
        )
      : h(
          'div',
          { class: 'card empty-state' },
          'Select a paused viva checkpoint on the left to inspect its submission, 4-agent trace, and override controls.'
        );

    const authoringCard = h(
      'form',
      { class: 'card stack', onSubmit: createNewAssignment },
      h(
        'div',
        { class: 'card-header' },
        h(
          'div',
          null,
          h('h2', { class: 'card-title' }, 'Quick Rubric & Assignment Authoring'),
          h('p', { class: 'card-subtitle' }, 'Publish a custom oral defense assignment & rubric live into SQLite')
        )
      ),
      state.authorNotice
        ? h('div', { class: 'banner banner--emerald', role: 'status' }, h('p', { class: 'banner-body' }, state.authorNotice))
        : null,
      h(
        'div',
        { class: 'row' },
        h(
          'div',
          { class: 'field', style: { flex: '0 1 160px' } },
          h('label', { class: 'field-label', for: 'author-code' }, 'Course Code'),
          h('input', {
            id: 'author-code',
            type: 'text',
            class: 'input',
            required: true,
            value: state.authorCourseCode,
            onInput: (e) => {
              state.authorCourseCode = e.target.value;
            },
          })
        ),
        h(
          'div',
          { class: 'field', style: { flex: '2 1 240px' } },
          h('label', { class: 'field-label', for: 'author-title' }, 'Assignment Title'),
          h('input', {
            id: 'author-title',
            type: 'text',
            class: 'input',
            required: true,
            value: state.authorTitle,
            onInput: (e) => {
              state.authorTitle = e.target.value;
            },
          })
        ),
        h(
          'div',
          { class: 'field', style: { flex: '0 1 150px' } },
          h('label', { class: 'field-label', for: 'author-type' }, 'Defense Type'),
          h(
            'select',
            {
              id: 'author-type',
              class: 'select',
              value: state.authorType,
              onChange: (e) => {
                state.authorType = e.target.value;
              },
            },
            h('option', { value: 'code' }, 'Code Defense'),
            h('option', { value: 'essay' }, 'Essay / Case Brief')
          )
        )
      ),
      h(
        'div',
        { class: 'split-grid' },
        h(
          'div',
          { class: 'field' },
          h('label', { class: 'field-label', for: 'author-rubric' }, 'Rubric Criteria (Name | Weight | Description per line)'),
          h('textarea', {
            id: 'author-rubric',
            class: 'textarea',
            value: state.authorRubricRaw,
            onInput: (e) => {
              state.authorRubricRaw = e.target.value;
            },
          })
        ),
        h(
          'div',
          { class: 'field' },
          h('label', { class: 'field-label', for: 'author-sample' }, 'Default Sample Submission'),
          h('textarea', {
            id: 'author-sample',
            class: 'textarea textarea--code',
            style: { minHeight: '110px' },
            value: state.authorSample,
            onInput: (e) => {
              state.authorSample = e.target.value;
            },
          })
        )
      ),
      h(
        'div',
        { class: 'row' },
        h(
          'button',
          { type: 'submit', class: 'btn btn--primary', disabled: state.authorBusy },
          state.authorBusy ? 'Publishing…' : 'Publish Assignment & Rubric'
        )
      )
    );

    append(
      root,
      h(
        'div',
        { class: 'stack' },
        state.errorMsg
          ? h('div', { class: 'banner banner--rose', role: 'alert' }, h('p', { class: 'banner-body' }, state.errorMsg))
          : null,
        state.infoMsg
          ? h(
              'div',
              { class: 'banner banner--emerald', role: 'status' },
              h('div', null, h('p', { class: 'banner-title' }, 'HITL Decision Applied'), h('p', { class: 'banner-body' }, state.infoMsg)),
              state.resumedVivaId
                ? h(
                    'button',
                    {
                      type: 'button',
                      class: 'btn btn--primary',
                      onClick: () => ctx.navigateTo('viva', { vivaId: state.resumedVivaId }),
                    },
                    'Return to Live Viva →'
                  )
                : null
            )
          : null,
        buildAnalyticsCard(),
        h('div', { class: 'split-grid' }, queueCard, detailCard),
        authoringCard
      )
    );
  }

  return {
    init: () => {
      loadAnalytics();
      return loadReviews();
    },
    refresh: (reviewId = null) => {
      loadAnalytics();
      return loadReviews(reviewId);
    },
  };
}
