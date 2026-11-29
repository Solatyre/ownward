import { api } from './api.js';
import { h, append, clear, chip, announce, clampPct, formatMs, pageHead, icon, disclosure, setDisclosureOpen } from './dom.js';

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

    // <details> open state survives re-renders
    techOpen: false,
    authorOpen: false,
    rubricOpen: false,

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

    // Assessment overview (real sessions from api.listVivas; null = still loading)
    vivas: null,
    vivasError: '',
    ovQuery: '',
    ovStatus: 'all',
    ovShowAll: false,
  };

  const OV_LIMIT = 10;
  const OV_STATUS = {
    completed: { label: 'Completed', tone: 'emerald' },
    paused: { label: 'Review required', tone: 'amber' },
    active: { label: 'In progress', tone: '' },
  };
  // Anything that is neither completed nor paused counts as in progress.
  const ovKey = (v) => (v && (v.status === 'completed' || v.status === 'paused') ? v.status : 'active');

  async function loadVivas() {
    state.vivasError = '';
    try {
      const res = await api.listVivas();
      state.vivas = Array.isArray(res) ? res : res.items || res.vivas || [];
    } catch (err) {
      state.vivasError = `Could not load assessments: ${err.message}`;
      if (!state.vivas) state.vivas = [];
    } finally {
      render();
    }
  }

  function fmtDate(iso) {
    const d = new Date(iso);
    if (!iso || Number.isNaN(d.getTime())) return '—';
    return d.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  }

  function ovFiltered() {
    const q = state.ovQuery.trim().toLowerCase();
    return (state.vivas || []).filter((v) => {
      if (state.ovStatus !== 'all' && ovKey(v) !== state.ovStatus) return false;
      if (!q) return true;
      const hay = [v.student_name, v.course_code, v.assignment_title, OV_STATUS[ovKey(v)].label].join(' ').toLowerCase();
      return hay.includes(q);
    });
  }

  function openAssessment(v) {
    if (v.status === 'paused' && v.active_review_id) ctx.navigateTo('lecturer', { reviewId: v.active_review_id });
    else ctx.navigateTo('viva', { vivaId: v.id });
  }

  function statCard(iconName, label, value) {
    return h('div', { class: 'stat-card' },
      h('div', { class: 'stat-label' }, icon(iconName, 18), h('span', null, label)),
      h('p', { class: 'stat-value' }, value));
  }

  function buildOverview() {
    const loading = state.vivas === null;
    const list = state.vivas || [];
    const n = (k) => (loading || state.vivasError ? '—' : String(list.filter((v) => ovKey(v) === k).length));
    const total = loading || state.vivasError ? '—' : String(list.length);

    const results = h('div', { class: 'ov-results', id: 'ov-results' });
    const count = h('span', { class: 'ov-count muted', role: 'status' });

    function fillResults() {
      clear(results);
      if (loading) {
        count.textContent = '';
        append(results, h('p', { class: 'ov-state', role: 'status' }, 'Loading assessments…'));
        return;
      }
      if (state.vivasError) {
        count.textContent = '';
        append(results, h('div', { class: 'banner banner--rose', role: 'alert' },
          h('p', { class: 'banner-body' }, state.vivasError),
          h('button', { type: 'button', class: 'btn btn--sm', id: 'ov-retry', onClick: () => { state.vivas = null; render(); loadVivas(); } }, 'Retry')));
        return;
      }
      if (!list.length) {
        count.textContent = '';
        append(results, h('div', { class: 'ov-state' },
          h('p', { class: 'ov-state-title' }, 'No assessments yet'),
          h('p', { class: 'muted' }, 'Practice vivas appear here as soon as a student starts one.'),
          h('button', { type: 'button', class: 'btn btn--sm', onClick: () => ctx.navigateTo('viva') }, 'Open Student View')));
        return;
      }
      const rows = ovFiltered();
      count.textContent = `Showing ${Math.min(rows.length, state.ovShowAll ? rows.length : OV_LIMIT)} of ${rows.length}`;
      if (!rows.length) {
        append(results, h('div', { class: 'ov-state' },
          h('p', { class: 'ov-state-title' }, 'No assessments match'),
          h('p', { class: 'muted' }, 'Try a different search or status.'),
          h('button', { type: 'button', class: 'btn btn--sm', id: 'ov-clear', onClick: () => { state.ovQuery = ''; state.ovStatus = 'all'; render(); } }, 'Clear filters')));
        return;
      }
      const shown = state.ovShowAll ? rows : rows.slice(0, OV_LIMIT);
      const th = (t, cls) => h('th', { scope: 'col', class: cls || null }, t);
      append(results,
        h('div', { class: 'table-wrap ov-table-wrap', tabindex: '0', role: 'region', 'aria-label': 'Recent assessments table' },
          h('table', { class: 'data-table ov-table' },
            h('thead', null, h('tr', null, th('Student'), th('Assessment'), th('Score'), th('Status'), th('Created'), th('Action', 'ov-th-action'))),
            h('tbody', null, shown.map((v) => {
              const meta = OV_STATUS[ovKey(v)];
              const name = v.student_name || 'Student';
              const review = v.status === 'paused' && v.active_review_id;
              const course = [v.course_code, v.assignment_title].filter(Boolean).join(' · ') || '—';
              return h('tr', null,
                h('th', { scope: 'row', class: 'ov-student' }, name),
                h('td', null, course),
                h('td', { class: 'ov-score' }, v.status === 'completed' ? `${clampPct(v.overall_score)}%` : '—'),
                h('td', null, h('span', { class: `chip status-chip${meta.tone ? ` chip--${meta.tone}` : ''}` }, meta.label)),
                h('td', { class: 'ov-date' }, fmtDate(v.created_at)),
                h('td', { class: 'ov-action' },
                  h('button', { type: 'button', class: 'btn btn--sm', 'aria-label': `${review ? 'Review' : 'Open'} ${name}, ${course}`, onClick: () => openAssessment(v) }, review ? 'Review' : 'Open')));
            })))),
        rows.length > OV_LIMIT
          ? h('button', { type: 'button', class: 'btn btn--sm btn--ghost ov-more', id: 'ov-more', onClick: () => { state.ovShowAll = !state.ovShowAll; render(); } },
              state.ovShowAll ? 'Show fewer' : `Show all ${rows.length}`)
          : null);
    }
    fillResults();

    const statusSelect = h('select', {
      id: 'ov-status', class: 'select ov-select',
      onChange: (e) => { state.ovStatus = e.target.value; fillResults(); },
    },
      [['all', 'All statuses'], ['completed', 'Completed'], ['paused', 'Review required'], ['active', 'In progress']]
        .map(([v, t]) => h('option', { value: v, selected: v === state.ovStatus }, t)));

    const pending = state.reviews.filter((r) => r && (r.status === 'pending' || !r.status)).length;
    const pendingHint = loading || state.vivasError ? 'Loading summary' : `${list.length} sessions · ${pending} awaiting guidance`;

    return h('section', { class: 'ov stack', 'aria-labelledby': 'ov-title' },
      pageHead('', 'Lecturer desk', 'Review students who need support, then check recent practice sessions.', 'ov-title'),
      h('section', { id: 'lecturer-summary-disclosure', class: 'session-summary', 'aria-labelledby': 'session-summary-title' },
        h('div', { class: 'session-summary-heading' },
          h('h3', { id: 'session-summary-title' }, 'Session summary'),
          h('p', { class: 'muted' }, pendingHint)),
        h('div', { class: 'stat-grid', 'aria-busy': loading ? 'true' : 'false' },
          statCard('file', 'Total sessions', total),
          statCard('check', 'Completed', n('completed')),
          statCard('flag', 'Review required', n('paused')),
          statCard('clock', 'In progress', n('active')))),
      buildQueueCard(),
      h('section', { id: 'lecturer-assessments-disclosure', class: 'assessments-section', 'aria-labelledby': 'recent-assessments-title' },
        h('div', { class: 'ov-bar' },
          h('div', { class: 'ov-bar-title' }, h('h3', { id: 'recent-assessments-title', class: 'ov-heading' }, 'Recent assessments'), count),
          h('div', { class: 'ov-controls' },
            h('label', { class: 'ov-search' },
              h('span', { class: 'sr-only' }, 'Search assessments'),
              icon('search', 16),
              h('input', {
                id: 'ov-search', type: 'search', class: 'ov-search-input', placeholder: 'Search assessments…',
                autocomplete: 'off', value: state.ovQuery,
                onInput: (e) => { state.ovQuery = e.target.value; fillResults(); },
              })),
            h('label', { class: 'ov-select-wrap' }, h('span', { class: 'sr-only' }, 'Filter by status'), statusSelect),
            h('button', { type: 'button', class: 'btn btn--sm btn--ghost', id: 'ov-refresh', onClick: () => loadVivas() }, 'Refresh'))),
        results));
  }

  async function loadAnalytics(restoreFocusId = null) {
    state.analyticsLoading = true;
    state.analyticsError = '';
    try {
      state.analytics = await api.lecturerAnalytics(state.syntheticEnabled);
    } catch (err) {
      state.analyticsError = `Class heatmap unavailable: ${err.message}`;
    } finally {
      state.analyticsLoading = false;
      render();
      if (restoreFocusId) document.getElementById(restoreFocusId)?.focus();
    }
  }

  function toPct(v) {
    const n = Number(v);
    if (!Number.isFinite(n)) return 0;
    return clampPct(n <= 1 && n > 0 ? n * 100 : n);
  }

  function scoreTone(pct) {
    if (pct < 45) return 'rose';
    if (pct < 70) return 'amber';
    return 'emerald';
  }

  function confidenceBand(pct) {
    if (pct < 45) return 'Low';
    if (pct < 70) return 'Moderate';
    return 'High';
  }

  const REASON_META = {
    circular_impasse: {
      badge: 'Stuck after 3 tries',
      title: 'Student stuck after 3 tries',
      explanation:
        'The student struggled to explain their own code three times in a row. A quick human hint can get them unstuck.',
      recommended: 'Send a short guided hint & resume',
      tone: 'amber',
    },
    low_authorship_confidence: {
      badge: 'Ownership check',
      title: 'Needs ownership check',
      explanation: 'Low confidence that the student can explain the submitted lines on their own.',
      recommended: 'Send a short guided hint & resume',
      tone: 'amber',
    },
    low_confidence: {
      badge: 'Ownership check',
      title: 'Needs ownership check',
      explanation: 'Low confidence that the student can explain the submitted lines on their own.',
      recommended: 'Send a short guided hint & resume',
      tone: 'amber',
    },
    authorship_doubt: {
      badge: 'Ownership check',
      title: 'Needs ownership check',
      explanation: 'Low confidence that the student can explain the submitted lines on their own.',
      recommended: 'Send a short guided hint & resume',
      tone: 'amber',
    },
    integrity_flag: {
      badge: 'Integrity check',
      title: 'Integrity check requested',
      explanation: 'A prompt-injection or rubric-override attempt was blocked during the viva.',
      recommended: 'Review flagged message & decide',
      tone: 'rose',
    },
    prompt_injection: {
      badge: 'Integrity check',
      title: 'Integrity check requested',
      explanation: 'A prompt-injection or rubric-override attempt was blocked during the viva.',
      recommended: 'Review flagged message & decide',
      tone: 'rose',
    },
    injection_strikes: {
      badge: 'Integrity check',
      title: 'Integrity check requested',
      explanation: 'A prompt-injection or rubric-override attempt was blocked during the viva.',
      recommended: 'Review flagged message & decide',
      tone: 'rose',
    },
    weak_streak: {
      badge: 'Stuck after 3 tries',
      title: 'Student stuck after 3 tries',
      explanation:
        'The student struggled to explain their own code three times in a row. A quick human hint can get them unstuck.',
      recommended: 'Send a short guided hint & resume',
      tone: 'amber',
    },
  };

  const CUES = [
    {
      id: 'cue-trace-empty',
      icon: '',
      label: 'Ask to trace an empty input',
      text: 'Ask the student to walk step-by-step through what happens when the input list is empty, without revealing the answer.',
    },
    {
      id: 'cue-step-by-step',
      icon: '',
      label: 'Guide step-by-step on highlighted line',
      text: 'Guide the student line-by-line through the highlighted loop or condition using a tiny 3-item example.',
    },
    {
      id: 'cue-time-complexity',
      icon: '',
      label: 'Probe time complexity & trade-off',
      text: 'Ask the student to explain the time complexity of their solution and whether any repeated work could be avoided.',
    },
  ];

  function humanise(code) {
    return String(code || '').replace(/_/g, ' ').trim();
  }

  function getReasonMeta(code) {
    const key = String(code || 'circular_impasse');
    if (REASON_META[key]) return REASON_META[key];
    const clean = humanise(key);
    return {
      badge: 'Needs support',
      title: 'Needs lecturer check',
      explanation: clean
        ? `The viva paused for a quick human check (${clean}).`
        : 'The viva paused for a quick human check before continuing.',
      recommended: 'Send a short guided hint & resume',
      tone: 'amber',
    };
  }

  function plainReason(code) {
    return getReasonMeta(code).badge;
  }

  function authorshipConfidence(rev) {
    const raw = rev.confidence_at_pause;
    if (raw === undefined || raw === null || raw === '' || !Number.isFinite(Number(raw))) {
      return { valueText: 'Not enough data yet', tone: 'muted', pct: null };
    }
    const pct = toPct(raw);
    return {
      valueText: `${pct}% · ${confidenceBand(pct)}`,
      tone: scoreTone(pct),
      pct,
    };
  }

  // Individual evidence only: this student's own rubric scores. Never class-wide data.
  function weakestAreaInfo(rev) {
    const rawScores = rev.rubric_scores && typeof rev.rubric_scores === 'object' ? Object.entries(rev.rubric_scores) : [];
    const valid = [];
    for (const [k, v] of rawScores) {
      const num = v && typeof v === 'object' ? Number(v.score ?? v.value) : Number(v);
      if (v !== null && v !== '' && Number.isFinite(num)) {
        valid.push([String(k), num]);
      }
    }
    if (!valid.length) {
      return { label: 'Awaiting scored turn', pct: null, tone: 'muted' };
    }
    valid.sort((a, b) => a[1] - b[1]);
    const [key, rawScore] = valid[0];
    const pct = toPct(rawScore);
    const rubric = rev.assignment && Array.isArray(rev.assignment.rubric) ? rev.assignment.rubric : [];
    const match = rubric.find((c, idx) => {
      if (!c) return false;
      const cid = String(c.id || c.name || `crit_${idx + 1}`);
      return cid === key || String(c.id || '') === key || String(c.name || '') === key;
    });
    let name = match && typeof match.name === 'string' ? match.name.trim() : '';
    if (!name) {
      if (/^(crit|criterion|c|r)?[\s_-]*\d+$/i.test(key) || /^[0-9a-f-]{16,}$/i.test(key)) {
        name = 'Lowest rubric area';
      } else {
        name = humanise(key);
      }
    }
    return {
      label: `${name} (${pct}%)`,
      pct,
      tone: scoreTone(pct),
    };
  }

  function recommendedStep(rev, conf, meta) {
    if (rev.status && rev.status !== 'pending') {
      return { text: 'Completed — no action needed', tone: 'emerald' };
    }
    if (meta.tone === 'rose') {
      return { text: meta.recommended, tone: 'rose' };
    }
    if (conf.pct !== null && conf.pct >= 75) {
      return { text: 'Approve & finalize', tone: 'emerald' };
    }
    return { text: meta.recommended || 'Send a short guided hint & resume', tone: 'indigo' };
  }

  function buildSummaryCardForReview(rev) {
    const meta = getReasonMeta(rev.reason_code);
    const conf = authorshipConfidence(rev);
    const weakest = weakestAreaInfo(rev);
    const rec = recommendedStep(rev, conf, meta);
    const isPending = rev.status === 'pending' || !rev.status;
    const cardTone = isPending ? meta.tone : 'emerald';

    return h(
      'section',
      {
        class: `lec-pause-card lec-pause-card--${cardTone}`,
        'aria-labelledby': 'lec-pause-title',
      },
      h(
        'div',
        { class: 'lec-pause-head' },
        h('h3', { id: 'lec-pause-title', class: 'lec-pause-title' }, isPending ? meta.title : 'Review completed'),
        h(
          'p',
          { class: 'lec-pause-explain' },
          isPending
            ? meta.explanation
            : 'This paused viva has already been reviewed and resolved.'
        )
      ),
      h(
        'div',
        { class: 'lec-stat-grid' },
        // Tile 1: Authorship Confidence + color bar
        h(
          'div',
          { class: `lec-stat-tile lec-stat-tile--${conf.tone}` },
          h('span', { class: 'lec-stat-label' }, 'Authorship Confidence'),
          h('strong', { class: 'lec-stat-value' }, conf.valueText),
          conf.pct !== null
            ? h(
                'div',
                {
                  class: 'progress-track lec-stat-track',
                  role: 'progressbar',
                  'aria-label': 'Authorship confidence',
                  'aria-valuenow': String(conf.pct),
                  'aria-valuemin': '0',
                  'aria-valuemax': '100',
                },
                h('div', {
                  class: `lec-stat-fill lec-stat-fill--${conf.tone}`,
                  style: { width: `${conf.pct}%` },
                })
              )
            : null
        ),
        // Tile 2: Weakest Area
        h(
          'div',
          { class: `lec-stat-tile lec-stat-tile--${weakest.tone}` },
          h('span', { class: 'lec-stat-label' }, 'Weakest Area'),
          h('strong', { class: 'lec-stat-value' }, weakest.label)
        ),
        // Tile 3: Recommended Step
        h(
          'div',
          { class: `lec-stat-tile lec-stat-tile--${rec.tone}` },
          h('span', { class: 'lec-stat-label' }, 'Recommended Step'),
          h('strong', { class: 'lec-stat-value' }, rec.text)
        )
      )
    );
  }

  function buildCoachingCues(isPending) {
    return h(
      'div',
      { class: 'stack', style: { gap: '7px' }, role: 'group', 'aria-labelledby': 'lec-cues-label' },
      h('p', { id: 'lec-cues-label', class: 'field-label', style: { margin: '0' } }, 'One-click coaching cues'),
      h(
        'div',
        { class: 'lec-cues' },
        CUES.map((cue) => {
          const isActive = state.guidanceText.trim() === cue.text.trim();
          return h(
            'button',
            {
              id: cue.id,
              type: 'button',
              class: `btn btn--sm lec-cue ${isActive ? 'lec-cue--active' : ''}`,
              disabled: !isPending || state.busy,
              'aria-label': cue.label,
              'aria-pressed': isActive ? 'true' : 'false',
              onClick: () => {
                state.guidanceText = cue.text;
                const input = document.getElementById('hitl-guidance-input');
                if (input) {
                  input.value = cue.text;
                  input.focus();
                }
                // Update pressed state across cue chips without disturbing textarea focus
                for (const c of CUES) {
                  const btn = document.getElementById(c.id);
                  if (!btn) continue;
                  const active = c.id === cue.id;
                  btn.setAttribute('aria-pressed', active ? 'true' : 'false');
                  btn.classList.toggle('lec-cue--active', active);
                }
                announce(`Coaching cue selected: ${cue.label}. Ready to edit or resume.`);
              },
            },
            h('span', { class: 'lec-cue-icon', 'aria-hidden': 'true' }, cue.icon),
            h('span', null, cue.label)
          );
        })
      )
    );
  }

  function criteriaBars(criteria) {
    const sorted = [...criteria].sort((a, b) => toPct(a.average_score) - toPct(b.average_score));
    return h(
      'ul',
      { class: 'lec-bars', 'aria-label': 'Class topic mastery indicators, lowest first' },
      sorted.map((c) => {
        const pct = toPct(c.average_score);
        const tone = scoreTone(pct);
        const name = c.criterion_name || c.criterion_id || 'Topic';
        const n = Number(c.student_count) || 0;
        return h(
          'li',
          { class: 'lec-bar' },
          h(
            'div',
            { class: 'lec-bar-head' },
            h('span', { class: 'lec-bar-name' }, name),
            h(
              'span',
              { class: 'lec-bar-val' },
              `${pct}%`,
              h('span', { class: 'muted' }, ` · ${n} student${n === 1 ? '' : 's'}`)
            )
          ),
          h(
            'div',
            {
              class: 'progress-track lec-track',
              role: 'progressbar',
              'aria-label': `${name} class indicator`,
              'aria-valuenow': String(pct),
              'aria-valuemin': '0',
              'aria-valuemax': '100',
            },
            h('div', {
              class: `lec-stat-fill lec-stat-fill--${tone}`,
              style: { width: `${pct}%` },
            })
          )
        );
      })
    );
  }

  function analyticsBody(a, label) {
    const criteria = Array.isArray(a.criteria) ? a.criteria : [];
    const struggling = Array.isArray(a.top_struggling_criteria) ? a.top_struggling_criteria : [];
    const cohort = Number(a.cohort_size) || 0;
    const needsHelp = state.reviews.filter((r) => r.status === 'pending' || !r.status).length;
    const topName = struggling.length
      ? typeof struggling[0] === 'string'
        ? struggling[0]
        : struggling[0].criterion_name || struggling[0].criterion_id || ''
      : '';
    const focusText = topName
      ? `Revisit ${topName} using a 3-minute worked example in your next lecture.`
      : a.recommended_focus
      ? String(a.recommended_focus)
      : '';

    return h(
      'div',
      { class: 'stack', style: { gap: '12px' } },
      label ? h('p', { class: 'chip chip--sky', style: { alignSelf: 'flex-start', margin: '0' } }, label) : null,
      h(
        'div',
        { class: 'lec-reteach-box' },
        h('span', { class: 'lec-reteach-eyebrow' }, 'What to re-teach next lecture'),
        focusText
          ? h('p', { class: 'lec-focus' }, focusText)
          : h(
              'p',
              { class: 'muted', style: { margin: '0', fontSize: '0.86rem' } },
              'Re-teaching recommendations appear once students complete a viva.'
            ),
        h(
          'div',
          { class: 'row', style: { marginTop: '4px' } },
          chip(`${cohort} student${cohort === 1 ? '' : 's'} tracked`, 'indigo'),
          chip(`${needsHelp} waiting now`, needsHelp > 0 ? 'amber' : 'emerald')
        )
      ),
      criteria.length
        ? h(
            'div',
            { class: 'stack', style: { gap: '8px' } },
            h('h3', { class: 'field-label', style: { margin: '0' } }, 'Lowest-scoring topics first'),
            criteriaBars(criteria)
          )
        : h(
            'p',
            { class: 'muted', style: { margin: '0', fontSize: '0.84rem' } },
            'No class topic scores yet. Completed vivas will populate the heatmap here.'
          )
    );
  }

  function buildHeatmapCard() {
    const a = state.analytics;
    const synth = a && a.synthetic_baseline && typeof a.synthetic_baseline === 'object' ? a.synthetic_baseline : null;
    return h(
      'section',
      { id: 'lecturer-analytics', class: 'card stack', 'aria-labelledby': 'analytics-title' },
      h(
        'div',
        { class: 'card-header', style: { marginBottom: '2px' } },
        h(
          'div',
          null,
          h('h2', { id: 'analytics-title', class: 'card-title' }, 'Class Misconception Heatmap'),
          h('p', { class: 'card-subtitle' }, 'Real vivas only · Each bar is the average practice score for that topic across students. Practice signals, never grades.')
        ),
        h(
          'button',
          {
            id: 'lec-refresh-analytics',
            type: 'button',
            class: 'btn btn--sm',
            disabled: state.analyticsLoading,
            onClick: () => loadAnalytics(),
          },
          state.analyticsLoading ? 'Loading…' : 'Refresh'
        )
      ),
      state.analyticsError
        ? h('div', { class: 'banner banner--rose', role: 'alert' }, h('p', { class: 'banner-body' }, state.analyticsError))
        : null,
      !a && !state.analyticsError ? h('p', { class: 'muted', style: { margin: '0' } }, 'Loading class heatmap…') : null,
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
            'Fewer than 3 real vivas. Show a clearly labelled example class (illustrative only, never mixed into real counts).'
          )
        : null,
      synth ? analyticsBody(synth, 'EXAMPLE CLASS — illustrative, not real students') : null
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
        await selectReview(focusReviewId, false, true);
      } else if (items.length > 0) {
        const target = items.find((r) => r.status === 'pending') || items[0];
        await selectReview(target.id);
      } else {
        selectSeq += 1;
        state.selectedReviewId = '';
        state.selectedDetail = null;
        state.guidanceText = '';
      }
    } catch (err) {
      state.errorMsg = `Could not load the review list: ${err.message}`;
    } finally {
      state.busy = false;
      render();
    }
  }

  let selectSeq = 0;

  async function selectReview(reviewId, focusGuidance = false, reveal = false) {
    const seq = ++selectSeq;
    // Only explicit user/navigation selections reveal the review; the default pending
    // selection on load stays collapsed.
    if (reveal || focusGuidance) setDisclosureOpen('lec-review', true);
    if (focusGuidance) setDisclosureOpen('lec-coaching', true);
    const changed = String(reviewId) !== String(state.selectedReviewId);
    state.selectedReviewId = reviewId;
    state.errorMsg = '';
    if (changed) {
      // Never leave another student's review or draft guidance attached to this selection.
      state.selectedDetail = null;
      state.guidanceText = '';
      render();
    }
    let ok = false;
    try {
      const detail = await api.getReview(reviewId);
      if (seq !== selectSeq) return;
      state.selectedDetail = detail.review || detail;
      if (!state.guidanceText) {
        state.guidanceText = CUES[1].text;
      }
      ok = true;
    } catch (err) {
      if (seq !== selectSeq) return;
      state.selectedDetail = null;
      state.errorMsg = `Could not open this student's review: ${err.message}`;
    }
    render();
    if (focusGuidance && ok) {
      pendingFocusId = null;
      document.getElementById('hitl-guidance-input')?.focus();
    } else if (reveal && ok) {
      pendingFocusId = null;
      document.querySelector('#lecturer-review-disclosure > summary')?.focus();
    }
  }

  async function submitDecision(action) {
    const rev = state.selectedDetail;
    if (!rev || state.busy) return;
    if (action === 'resume' && !state.guidanceText.trim()) {
      state.errorMsg = 'Please add a short hint or pick one of the coaching cues before resuming.';
      setDisclosureOpen('lec-coaching', true);
      render();
      document.getElementById('hitl-guidance-input')?.focus();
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
          ? 'Review approved and finalized.'
          : 'Viva resumed with your guidance. The student can continue right away.';
      state.guidanceText = '';
      announce(state.infoMsg);
      await loadReviews(rev.id);
      ctx.emit('telemetry-updated');
    } catch (err) {
      if (err.status === 409) {
        await loadReviews(rev.id);
        // Set after the reload, which clears messages, so the conflict stays visible.
        state.errorMsg =
          'Another reviewer updated this student first, so the list was refreshed. Please check the latest state before deciding.';
      } else {
        state.errorMsg = `Your decision could not be saved: ${err.message}`;
      }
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
      state.errorMsg = `Could not create the assignment: ${err.message}`;
    } finally {
      state.authorBusy = false;
      render();
    }
  }

  function buildQueueCard() {
    const pendingReviews = state.reviews.filter((r) => r.status === 'pending' || !r.status);
    const pendingCount = pendingReviews.length;
    return h(
      'section',
      { id: 'lecturer-queue-disclosure', class: 'attention-section stack', 'aria-labelledby': 'queue-title' },
      h(
        'div',
        { class: 'card-header', style: { marginBottom: '2px' } },
        h(
          'div',
          null,
          h('h2', { id: 'queue-title', class: 'card-title' }, 'Needs your attention'),
          h(
            'p',
            { class: 'card-subtitle' },
            pendingCount > 0
              ? `${pendingCount} paused viva${pendingCount === 1 ? '' : 's'} ready for a quick hint`
              : 'All caught up — no paused vivas'
          )
        ),
        h(
          'button',
          {
            id: 'lec-refresh-queue',
            type: 'button',
            class: 'btn btn--sm',
            disabled: state.busy,
            onClick: () => loadReviews(),
          },
          state.busy ? 'Refreshing…' : 'Refresh'
        )
      ),
      pendingReviews.length > 0
        ? h(
            'ul',
            { class: 'lec-queue' },
            pendingReviews.map((r) => {
              const selected = String(r.id) === String(state.selectedReviewId);
              const name = r.student_name || 'A student';
              const done = r.status && r.status !== 'pending';
              const reasonMeta = getReasonMeta(r.reason_code);
              const courseTag = r.course_code ? `${r.course_code}` : '';
              return h(
                'li',
                { class: `lec-student ${selected ? 'lec-student--selected' : ''}` },
                h(
                  'div',
                  { class: 'row row--between' },
                  h(
                    'div',
                    { class: 'lec-student-id' },
                    h('strong', null, name),
                    courseTag ? h('span', { class: 'muted lec-student-course' }, ` · ${courseTag}`) : null
                  ),
                  done ? chip('Reviewed', 'emerald') : chip(plainReason(r.reason_code), reasonMeta.tone)
                ),
                h(
                  'div',
                  { class: 'row' },
                  h(
                    'button',
                    {
                      id: `lec-review-${r.id}`,
                      type: 'button',
                      class: selected ? 'btn btn--sm btn--primary' : 'btn btn--sm',
                      'aria-pressed': selected ? 'true' : 'false',
                      'aria-label': `Review student ${name}`,
                      onClick: () => selectReview(r.id, false, true),
                    },
                    'Review'
                  ),
                  !done
                    ? h(
                        'button',
                        {
                          id: `lec-guide-${r.id}`,
                          type: 'button',
                          class: 'btn btn--sm',
                          'aria-label': `Add guidance for ${name}`,
                          onClick: () => selectReview(r.id, true),
                        },
                        'Add guidance'
                      )
                    : null
                )
              );
            })
          )
        : h(
            'div',
            { class: 'empty-state' },
            'Nobody needs review right now. When a student gets stuck in a viva, they will appear here.'
          )
    );
  }

  function technicalDetails(rev) {
    const trace = Array.isArray(rev.agent_trace) ? rev.agent_trace : [];
    const guard = Array.isArray(rev.guardrail_log) ? rev.guardrail_log : [];
    const a = state.analytics;
    const reasons = a && Array.isArray(a.hitl_pause_reasons) ? a.hitl_pause_reasons : [];
    const blockedCount = guard.filter((g) => g && (g.blocked === true || String(g.status || '').toLowerCase() === 'blocked')).length;

    let summaryLabel = 'Inspect AI Reasoning Trace & Safety Checks';
    if (trace.length > 0) {
      const stepPart = `${trace.length} step${trace.length === 1 ? '' : 's'}`;
      const safetyPart = blockedCount > 0 ? `${blockedCount} blocked` : 'all passed';
      summaryLabel = `Inspect AI Reasoning Trace & Safety Checks (${stepPart} · ${safetyPart})`;
    } else if (guard.length > 0) {
      const safetyPart = blockedCount > 0 ? `${blockedCount} blocked` : 'all passed';
      summaryLabel = `Inspect AI Reasoning Trace & Safety Checks (${guard.length} check${guard.length === 1 ? '' : 's'} · ${safetyPart})`;
    }

    return h(
      'details',
      {
        class: 'tech-drawer lec-details',
        open: state.techOpen,
        onToggle: (e) => {
          state.techOpen = e.target.open;
        },
      },
      h('summary', null, summaryLabel),
      h(
        'div',
        { class: 'stack tech-drawer-body' },
        trace.length > 0
          ? h(
              'div',
              { class: 'stack', style: { gap: '6px' } },
              h('h4', { class: 'field-label', style: { margin: '0' } }, 'Intermediate 4-Agent Reasoning Trace'),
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
                    trace.map((step) =>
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
        guard.length > 0
          ? h(
              'div',
              { class: 'stack', style: { gap: '6px' } },
              h('h4', { class: 'field-label', style: { margin: '0' } }, 'Guardrail Audit Log'),
              h(
                'div',
                { class: 'row' },
                guard.map((g) => {
                  const isBlocked = g.blocked === true || String(g.status || '').toLowerCase() === 'blocked';
                  return chip(
                    `${g.gate || g.name || g.guardrail || 'check'}: ${g.status ? String(g.status).toUpperCase() : isBlocked ? 'BLOCKED' : 'PASS'}`,
                    isBlocked ? 'rose' : 'emerald'
                  );
                })
              )
            )
          : null,
        rev.reason_summary
          ? h('p', { class: 'mono muted', style: { margin: '0', overflowWrap: 'anywhere' } }, `System trigger: ${rev.reason_summary}`)
          : null,
        h(
          'p',
          { class: 'mono muted', style: { margin: '0', overflowWrap: 'anywhere' } },
          `Review ID: ${rev.id}${rev.viva_id ? ` · Viva: ${rev.viva_id}` : ''} · Optimistic Lock v${rev.version ?? 1} · Code: ${rev.reason_code || 'circular_impasse'}`
        ),
        reasons.length > 0
          ? h(
              'div',
              { class: 'stack', style: { gap: '6px' } },
              h('h4', { class: 'field-label', style: { margin: '0' } }, 'Pause reasons across class'),
              h(
                'ul',
                { class: 'dossier-list' },
                reasons.map((r) => h('li', null, `${String(r.reason || 'unspecified').replace(/_/g, ' ')}: ${Number(r.count) || 0}`))
              )
            )
          : null,
        trace.length === 0 && guard.length === 0 && reasons.length === 0
          ? h('p', { class: 'muted', style: { margin: '0' } }, 'No agent trace records attached to this review.')
          : null
      )
    );
  }

  function buildDetailCard() {
    const rev = state.selectedDetail;
    if (!rev) {
      return h(
        'section',
        { class: 'card lec-welcome stack' },
        h('div', { class: 'lec-welcome-head' },
          h('h2', { class: 'card-title', style: { fontSize: '1.15rem' } }, 'Welcome to your Lecturer Desk'),
          h('p', { class: 'card-subtitle', style: { marginTop: '4px' } },
            'Ownward runs short 1-on-1 oral check-ins on student coursework so you can verify understanding and spot class-wide weak topics — while keeping final grading authority in your hands.')
        ),
        h('div', { class: 'lec-start-grid' },
          h('div', { class: 'lec-start-card' },
            h('span', { class: 'lec-start-num' }, 'Step 1'),
            h('h3', { class: 'lec-start-title' }, 'Import a course from Blackboard'),
            h('p', { class: 'lec-start-desc' }, 'Pull in an assignment brief, rubric, and lecture notes — or upload an export file.'),
            h('button', { type: 'button', class: 'btn btn--sm btn--primary', onClick: () => ctx.navigateTo('blackboard') }, 'Open Course Import')
          ),
          h('div', { class: 'lec-start-card' },
            h('span', { class: 'lec-start-num' }, 'Step 2'),
            h('h3', { class: 'lec-start-title' }, 'Preview the student viva'),
            h('p', { class: 'lec-start-desc' }, 'Try a 2-minute oral defense yourself to see how questions adapt to student code or essays.'),
            h('button', { type: 'button', class: 'btn btn--sm', onClick: () => ctx.navigateTo('viva') }, 'Try Student View')
          ),
          h('div', { class: 'lec-start-card' },
            h('span', { class: 'lec-start-num' }, 'Step 3'),
            h('h3', { class: 'lec-start-title' }, 'See class-wide weak topics'),
            h('p', { class: 'lec-start-desc' }, 'When students finish vivas, topics they struggled with appear on the left — or preview an example class now.'),
            h('button', {
              type: 'button',
              class: 'btn btn--sm',
              onClick: () => {
                setDisclosureOpen('lec-insights', true);
                const cb = document.getElementById('analytics-synthetic-toggle');
                if (cb && !cb.checked) cb.click();
                document.getElementById('lecturer-analytics-disclosure')?.scrollIntoView({ block: 'nearest' });
              },
            }, 'Preview Example Class')
          )
        )
      );
    }
    const isPending = rev.status === 'pending' || !rev.status;
    const submission = rev.submission_snapshot || rev.submission || rev.submission_code;
    const courseLine = [rev.course_code, rev.assignment_title].filter(Boolean).join(' · ');

    let evidence = Array.isArray(rev.evidence) && rev.evidence.length
      ? rev.evidence
      : Array.isArray(rev.evidence_quotes)
      ? rev.evidence_quotes
      : [];
    if (!evidence.length && Array.isArray(rev.messages)) {
      evidence = rev.messages
        .filter((m) => m && m.role === 'student' && !m.blocked && typeof m.text === 'string' && m.text.trim())
        .slice(-2)
        .map((m) => ({ quote: m.text }));
    } else {
      evidence = evidence.slice(-2);
    }

    return h(
      'section',
      { class: 'card card--elevated stack', 'aria-labelledby': 'review-title' },
      h(
        'div',
        { class: 'card-header', style: { marginBottom: '0' } },
        h(
          'div',
          null,
          h('h2', { id: 'review-title', class: 'card-title' }, rev.student_name || 'Student'),
          h(
            'p',
            { class: 'card-subtitle' },
            courseLine || (isPending ? 'Paused oral defence awaiting lecturer guidance' : 'Resolved review')
          )
        ),
        chip(isPending ? 'Waiting for your cue' : 'Reviewed', isPending ? 'amber' : 'emerald')
      ),
      buildSummaryCardForReview(rev),
      disclosure('lec-coaching', 'Coaching guidance', h(
        'div',
        { class: 'stack', style: { gap: '10px', paddingTop: '2px' } },
        buildCoachingCues(isPending),
        h(
          'div',
          { class: 'field lec-guidance-field' },
          h('label', { class: 'field-label', for: 'hitl-guidance-input' }, 'Guidance for the examiner'),
          h('textarea', {
            id: 'hitl-guidance-input',
            class: 'textarea lec-guidance-input',
            disabled: !isPending || state.busy,
            value: state.guidanceText,
            placeholder: 'Write a brief Socratic nudge or pick one of the coaching cues above…',
            onInput: (e) => {
              state.guidanceText = e.target.value;
            },
          })
        ),
        h(
          'div',
          { class: 'lec-action-bar' },
          h(
            'div',
            { class: 'field lec-mode-field' },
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
              h('option', { value: 'supportive_scaffold' }, 'Supportive Coach (Recommended)'),
              h('option', { value: 'devils_advocate' }, "Devil's Advocate (Challenge)"),
              h('option', { value: 'socratic_deep_dive' }, 'Socratic Deep-Dive'),
              h('option', { value: 'warmup_ownership' }, 'Ownership Warm-Up')
            )
          ),
          h(
            'div',
            { class: 'row lec-action-btns' },
            h(
              'button',
              {
                id: 'btn-resume-viva',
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
                id: 'btn-approve-finalize',
                type: 'button',
                class: 'btn btn--emerald',
                disabled: !isPending || state.busy,
                onClick: () => submitDecision('finalize'),
              },
              'Approve & Finalize'
            )
          )
        )
      ), { id: 'lecturer-coaching-disclosure', hint: isPending ? 'Waiting for your cue' : 'Reviewed' }),
      disclosure('lec-submission', 'Submission snapshot',
        submission
          ? h(
              'pre',
              {
                class: 'code-block lec-submission-box',
                tabIndex: 0,
                'aria-label': 'Student submission snapshot',
              },
              submission
            )
          : h('p', { class: 'muted', style: { margin: '0' } }, 'No submission snapshot attached to this review.'),
        { id: 'lecturer-submission-disclosure' }),
      disclosure('lec-answers', 'Recent student answers',
        evidence.length > 0
          ? h('div', { class: 'stack', style: { gap: '6px' } },
              evidence.map((ev) => h('blockquote', { class: 'lec-quote' }, String((ev && (ev.quote || ev.text)) || ev || ''))))
          : h('p', { class: 'muted', style: { margin: '0' } }, 'No recent answers recorded.'),
        { id: 'lecturer-answers-disclosure', hint: evidence.length ? `${evidence.length}` : null }),
      technicalDetails(rev),
      h(
        'p',
        { class: 'lec-meta-footer' },
        `Review ID ${rev.id} · Optimistic Lock v${rev.version ?? 1}`
      )
    );
  }

  function buildAuthoringDetails() {
    return h(
      'details',
      {
        class: 'card tech-drawer lec-details',
        open: state.authorOpen,
        onToggle: (e) => {
          state.authorOpen = e.target.open;
        },
      },
      h('summary', { class: 'card-title lec-drawer-title' }, 'Create an assignment'),
      h(
        'form',
        { class: 'stack', style: { paddingTop: '12px' }, onSubmit: createNewAssignment },
        h(
          'p',
          { class: 'card-subtitle', style: { margin: '0' } },
          'Add a new oral-defence assignment and rubric. Students can pick it in Live Viva straight away.'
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
            h(
              'details',
              {
                class: 'lec-details lec-rubric-details',
                open: state.rubricOpen,
                onToggle: (e) => {
                  state.rubricOpen = e.target.open;
                },
              },
              h('summary', null, 'Quick Rubric Authoring'),
              h(
                'div',
                { class: 'field', style: { paddingTop: '8px' } },
                h('label', { class: 'field-label', for: 'author-rubric' }, 'Rubric Criteria (Name | Weight | Description per line)'),
                h('textarea', {
                  id: 'author-rubric',
                  class: 'textarea',
                  value: state.authorRubricRaw,
                  onInput: (e) => {
                    state.authorRubricRaw = e.target.value;
                  },
                })
              )
            )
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
      )
    );
  }

  // Keyboard focus survives re-renders: only if focus was inside this view (or is waiting on a
  // control that is temporarily disabled), never stolen from elsewhere.
  let pendingFocusId = null;

  function render() {
    const active = document.activeElement;
    if (active && active !== document.body && root.contains(active) && active.id) {
      pendingFocusId = active.id;
    }
    // Counts, pending reviews and recent assessments remain visible. Secondary tools collapse.
    clear(root);
    append(
      root,
      h(
        'div',
        { class: 'stack page-stack' },
        buildOverview(),
        state.errorMsg
          ? h('div', { class: 'banner banner--rose', role: 'alert' }, h('p', { class: 'banner-body' }, state.errorMsg))
          : null,
        state.infoMsg
          ? h(
              'div',
              { class: 'banner banner--emerald', role: 'status' },
              h('div', null, h('p', { class: 'banner-title' }, 'Done'), h('p', { class: 'banner-body' }, state.infoMsg)),
              state.resumedVivaId
                ? h(
                    'button',
                    {
                      id: 'btn-return-viva',
                      type: 'button',
                      class: 'btn btn--primary',
                      onClick: () => ctx.navigateTo('viva', { vivaId: state.resumedVivaId }),
                    },
                    'Return to Live Viva →'
                  )
                : null
            )
          : null,
        disclosure('lec-review', 'Student review', buildDetailCard(),
          { id: 'lecturer-review-disclosure', hint: state.selectedDetail ? (state.selectedDetail.student_name || 'Student') : null }),
        disclosure('lec-insights', 'Class insights', buildHeatmapCard(), { id: 'lecturer-analytics-disclosure', hint: state.analytics ? `${(state.analytics.criteria || []).length} topics · ${state.analytics.cohort_size || 0} ${state.analytics.cohort_size === 1 ? 'session' : 'sessions'}` : 'Loading topic scores' }),
        buildAuthoringDetails()
      )
    );
    if (pendingFocusId) {
      const el = document.getElementById(pendingFocusId);
      const focusFree = !document.activeElement || document.activeElement === document.body;
      if (el && !el.disabled && focusFree) {
        el.focus();
        pendingFocusId = null;
      } else if (!el || !focusFree || !(state.busy || state.analyticsLoading || state.authorBusy)) {
        pendingFocusId = null;
      }
    }
  }

  return {
    init: (reviewId = null) => {
      loadAnalytics();
      loadVivas();
      return loadReviews(reviewId);
    },
    refresh: (reviewId = null) => {
      loadAnalytics();
      loadVivas();
      return loadReviews(reviewId);
    },
  };
}
