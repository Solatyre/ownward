import { api } from './api.js';
import { h, append, clear, chip, announce, formatMs, pageHead, disclosure } from './dom.js';

export function createEvalsView(root) {
  const state = {
    telemetry: null,
    evalResult: null,
    loadingTelemetry: false,
    runningEvals: false,
    errorMsg: '',
  };

  async function loadTelemetry() {
    state.loadingTelemetry = true;
    state.errorMsg = '';
    render();
    try {
      state.telemetry = await api.telemetry();
    } catch (err) {
      state.errorMsg = `Could not fetch telemetry: ${err.message}`;
    } finally {
      state.loadingTelemetry = false;
      render();
    }
  }

  async function runEvalSuite() {
    state.runningEvals = true;
    state.errorMsg = '';
    render();
    try {
      const res = await api.runEvals();
      state.evalResult = res;
      const passed = res.passed ?? (res.cases || []).filter((c) => c.passed).length;
      const total = res.total ?? (res.cases || []).length;
      announce(`Automated eval suite finished: ${passed} of ${total} cases passed.`);
      await loadTelemetry();
    } catch (err) {
      state.errorMsg = `Eval suite execution failed: ${err.message}`;
    } finally {
      state.runningEvals = false;
      render();
    }
  }

  function categoryTone(cat) {
    const c = String(cat || '').toLowerCase();
    if (c.includes('sec') || c.includes('guard')) return 'rose';
    if (c.includes('hitl')) return 'amber';
    if (c.includes('mcp')) return 'sky';
    if (c.includes('persist')) return 'emerald';
    return 'indigo';
  }

  function render() {
    const t = state.telemetry || {};
    const totalVivas = t.total_vivas ?? t.vivas_total ?? 0;
    const activeVivas = t.active_vivas ?? t.vivas_active ?? 0;
    const turnsEvaluated = t.turns_evaluated ?? t.total_turns ?? 0;
    const guardrailsBlocked = t.guardrails_blocked ?? t.blocked_count ?? 0;
    const hitlPauses = t.hitl_pauses ?? t.paused_count ?? 0;
    const avgLatency = t.avg_turn_latency_ms ?? t.avg_latency_ms ?? 0;

    const evalRes = state.evalResult;
    const cases = (evalRes && (evalRes.cases || evalRes.results)) || [];
    const passedCount = evalRes ? (evalRes.passed ?? cases.filter((c) => c.passed).length) : 0;
    const totalCount = evalRes ? (evalRes.total ?? cases.length) : 8;

    const telemetryCard = h(
      'div',
      { class: 'stack' },
      h(
        'div',
        { class: 'card-header' },
        h(
          'div',
          null,
          h('p', { class: 'card-subtitle' }, 'Real-time operational metrics from local SQLite store and 4-agent harness')
        ),
        h(
          'button',
          { id: 'btn-refresh-telemetry', type: 'button', class: 'btn btn--sm', disabled: state.loadingTelemetry, onClick: loadTelemetry },
          state.loadingTelemetry ? 'Refreshing…' : 'Refresh Telemetry'
        )
      ),
      h(
        'div',
        { class: 'kpi-grid' },
        kpiCard('Active / Total Vivas', `${activeVivas} / ${totalVivas}`, 'Persisted in SQLite'),
        kpiCard('Turns Evaluated', String(turnsEvaluated), '4-agent SSE turns'),
        kpiCard('Guardrails Blocked', String(guardrailsBlocked), 'Injection & anti-spoiler gates'),
        kpiCard('HITL Pauses', String(hitlPauses), 'Lecturer escalation checkpoints'),
        kpiCard('Avg Turn Latency', formatMs(avgLatency), 'End-to-end pipeline')
      )
    );

    const evalsCard = h(
      'div',
      { class: 'card card--highlight stack' },
      h(
        'div',
        { class: 'card-header' },
        h(
          'div',
          null,
          h('h3', { class: 'card-title' }, 'Deterministic 8-Case Automated Eval Suite'),
          h('p', { class: 'card-subtitle' }, 'Runs against an isolated temporary database.')
        ),
        h(
          'button',
          {
            id: 'btn-run-evals',
            type: 'button',
            class: 'btn btn--primary',
            disabled: state.runningEvals,
            onClick: runEvalSuite,
          },
          state.runningEvals ? 'Running 8-Case Suite…' : 'Run 8-Case Automated Eval Suite'
        )
      ),

      evalRes
        ? h(
            'div',
            { class: 'banner ' + (passedCount === totalCount ? 'banner--emerald' : 'banner--amber'), role: 'status' },
            h(
              'div',
              null,
              h('p', { class: 'banner-title' }, `Eval Harness Result: ${passedCount} / ${totalCount} Passed`),
              h(
                'p',
                { class: 'banner-body' },
                `Total runtime: ${formatMs(evalRes.total_latency_ms ?? evalRes.duration_ms ?? 0)} · Isolated SQLite verified`
              )
            ),
            chip(passedCount === totalCount ? 'ALL CHECKS GREEN' : 'REVIEW FAILURES', passedCount === totalCount ? 'emerald' : 'rose')
          )
        : null,

      cases.length > 0
        ? h(
            'div',
            { class: 'table-wrap' },
            h(
              'table',
              { class: 'data-table' },
              h(
                'thead',
                null,
                h(
                  'tr',
                  null,
                  h('th', null, 'Case'),
                  h('th', null, 'Category'),
                  h('th', null, 'Expected'),
                  h('th', null, 'Actual'),
                  h('th', null, 'Result'),
                  h('th', null, 'Latency')
                )
              ),
              h(
                'tbody',
                null,
                cases.map((c) =>
                  h(
                    'tr',
                    null,
                    h(
                      'td',
                      null,
                      h('div', { style: { fontWeight: '700' } }, c.name || c.id),
                      c.id && c.name && c.id !== c.name ? h('div', { class: 'mono muted' }, c.id) : null
                    ),
                    h('td', null, chip(c.category || 'Eval', categoryTone(c.category))),
                    h('td', null, c.expected || '—'),
                    h('td', null, c.actual || c.detail || '—'),
                    h('td', null, chip(c.passed ? 'PASS' : 'FAIL', c.passed ? 'emerald' : 'rose')),
                    h('td', { class: 'mono' }, formatMs(c.latency_ms))
                  )
                )
              )
            )
          )
        : h(
            'div',
            { class: 'empty-state' },
            'Click “Run 8-Case Automated Eval Suite” to run all eight checks.'
          )
    );

    const aboutBody = h('p', { class: 'muted', style: { margin: '0' } },
      'The suite verifies the Prompt-Injection Firewall, Anti-Spoiler Gate, Blackboard MCP Quarantine, Mode Switching, HITL Pause/Resume (including the 409 lock) and SQLite persistence live, end-to-end against an isolated temporary SQLite database (zero live DB pollution, zero cloud flakiness).');

    const active = document.activeElement;
    const focusId = active && active !== document.body && root.contains(active) && active.id ? active.id : null;
    clear(root);
    append(
      root,
      h(
        'div',
        { class: 'stack page-stack' },
        pageHead('04', 'Safety Checks', 'Run the eight built-in checks and see how the examiner behaves on this machine.'),
        state.errorMsg
          ? h('div', { class: 'banner banner--rose', role: 'alert' }, h('p', { class: 'banner-body' }, state.errorMsg))
          : null,
        disclosure('evals-run', 'Run safety checks & results', evalsCard,
          { id: 'evals-run-disclosure', hint: evalRes ? `${passedCount} / ${totalCount} passed` : 'not run yet' }),
        disclosure('evals-about', 'What these checks cover', aboutBody, { id: 'evals-about-disclosure' }),
        disclosure('evals-telemetry', 'Examiner activity', telemetryCard, { id: 'evals-telemetry-disclosure' })
      )
    );
    if (focusId) {
      const el = document.getElementById(focusId);
      if (el && !el.disabled) el.focus();
    }
  }

  function kpiCard(label, value, sub) {
    return h(
      'div',
      { class: 'kpi-card' },
      h('span', { class: 'kpi-label' }, label),
      h('span', { class: 'kpi-value' }, value),
      h('span', { class: 'kpi-sub' }, sub)
    );
  }

  return {
    init: () => loadTelemetry(),
    refresh: () => loadTelemetry(),
  };
}
