import { api } from './api.js';
import { announce } from './dom.js';
import { initPrefs } from './prefs.js';
import { createVivaView } from './viva.js';
import { createBlackboardView } from './blackboard.js';
import { createLecturerView } from './lecturer.js';
import { createEvalsView } from './evals.js';
import { initEngineSwitcher } from './engine.js';

// Motion override: ?motion=on|off (not persisted). Default "auto" follows prefers-reduced-motion
// with a gentle fade-only fallback instead of removing all motion.
(() => {
  const q = new URLSearchParams(window.location.search).get('motion');
  document.documentElement.dataset.motion = q === 'on' || q === 'off' ? q : 'auto';
})();

const TAB_ORDER = ['viva', 'blackboard', 'lecturer', 'evals'];

const listeners = new Map();
const eventBus = {
  on(event, fn) {
    if (!listeners.has(event)) listeners.set(event, new Set());
    listeners.get(event).add(fn);
  },
  emit(event, payload) {
    const set = listeners.get(event);
    if (!set) return;
    for (const fn of set) {
      try {
        fn(payload);
      } catch (err) {
        console.error(`Event handler error [${event}]:`, err);
      }
    }
  },
};

function updateHitlBadge(count) {
  const badge = document.getElementById('nav-hitl-count');
  if (!badge) return;
  const n = Number(count) || 0;
  badge.textContent = String(n);
  badge.hidden = n <= 0;
}

async function refreshHealthBanner() {
  const engineEl = document.getElementById('status-engine-text');
  const mcpEl = document.getElementById('status-mcp-text');
  try {
    const h = await api.health();
    if (engineEl) {
      const engine = await api.llmStatus();
      engineEl.textContent =
        (engine.selected_provider || engine.active_provider) === 'smart_structural'
          ? 'Local Engine'
          : (engine.label || h.ai_engine || 'Local Engine');
      const selectedProvider = engine.selected_provider || engine.configured_provider;
      engineEl.title = selectedProvider
        ? `Selected provider: ${selectedProvider}. The label reports the engine that answered last. Click to change.`
        : 'Local structural analysis; no cloud provider configured. Click to change.';
    }
    if (mcpEl) {
      mcpEl.textContent = h.mcp_ready === false ? 'Offline' : 'Ready';
    }
  } catch {
    if (engineEl) engineEl.textContent = 'Offline';
  }
}

function boot() {
  initPrefs();
  const resetButton = document.getElementById('btn-reset-demo');
  resetButton?.addEventListener('click', async () => {
    resetButton.disabled = true;
    resetButton.textContent = 'Resetting…';
    const status = document.getElementById('demo-reset-status');
    try {
      await api.resetDemo();
      window.speechSynthesis?.cancel();
      window.location.reload();
    } catch (err) {
      if (status) {
        status.hidden = false;
        status.textContent = `Demo reset could not finish: ${err.message}`;
      }
      resetButton.disabled = false;
      resetButton.textContent = 'Reset';
    }
  });

  const panels = {
    viva: document.getElementById('panel-viva'),
    blackboard: document.getElementById('panel-blackboard'),
    lecturer: document.getElementById('panel-lecturer'),
    evals: document.getElementById('panel-evals'),
  };

  const tabButtons = Array.from(document.querySelectorAll('.tab-btn[data-tab]'));
  const roleButtons = Array.from(document.querySelectorAll('.role-btn[data-role-pick]'));
  const initialized = new Set();
  const views = {};

  function setRoleUi(tabId) {
    const clean = tabId === 'viva' ? 'student' : tabId === 'lecturer' ? 'lecturer' : null;
    if (clean) document.documentElement.dataset.role = clean;
    for (const rb of roleButtons) {
      const on = rb.dataset.rolePick === clean;
      rb.classList.toggle('is-active', on);
      rb.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
  }

  for (const rb of roleButtons) {
    rb.addEventListener('click', () => {
      const targetRole = rb.dataset.rolePick;
      switchTab(targetRole === 'student' ? 'viva' : 'lecturer', {}, true);
    });
  }

  const ctx = {
    emit: (ev, data) => eventBus.emit(ev, data),
    on: (ev, fn) => eventBus.on(ev, fn),
    updateHitlBadge,
    navigateTo: (tabId, params = {}) => switchTab(tabId, params, true),
  };

  initEngineSwitcher(ctx);
  views.viva = createVivaView(panels.viva, ctx);
  views.blackboard = createBlackboardView(panels.blackboard, ctx);
  views.lecturer = createLecturerView(panels.lecturer, ctx);
  views.evals = createEvalsView(panels.evals, ctx);

  function switchTab(tabId, params = {}, focusDestination = false) {
    if (!TAB_ORDER.includes(tabId)) return;
    setRoleUi(tabId);

    for (const btn of tabButtons) {
      const active = btn.dataset.tab === tabId;
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
      btn.tabIndex = active ? 0 : -1;
    }

    for (const [id, panel] of Object.entries(panels)) {
      if (!panel) continue;
      panel.hidden = id !== tabId;
    }

    if (!initialized.has(tabId)) {
      initialized.add(tabId);
      if (views[tabId] && typeof views[tabId].init === 'function') {
        views[tabId].init(tabId === 'lecturer' ? params.reviewId || null : undefined);
      }
    } else if (tabId === 'lecturer') {
      views.lecturer.refresh(params.reviewId || null);
    } else if (tabId === 'evals') {
      views.evals.refresh();
    }

    if (tabId === 'viva') {
      if (params.vivaId) {
        views.viva.openViva(params.vivaId);
      } else if (params.assignmentId) {
        views.viva.selectAssignment(params.assignmentId);
      }
    }

    // The panel survives asynchronous content renders, so focus cannot be lost
    // when an in-panel action hides its source or replaces destination content.
    if (focusDestination && panels[tabId]) {
      panels[tabId].tabIndex = -1;
      panels[tabId].focus();
    }

    const activeBtn = tabButtons.find((b) => b.dataset.tab === tabId);
    const tabName = activeBtn?.querySelector('.tab-label')?.textContent.trim() || tabId;
    const crumb = document.getElementById('crumb-current');
    if (crumb) crumb.textContent = tabName;
    announce(`Switched to ${tabName} tab`);
  }

  for (const btn of tabButtons) {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    btn.addEventListener('keydown', (e) => {
      const idx = TAB_ORDER.indexOf(btn.dataset.tab);
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
        e.preventDefault();
        const next = TAB_ORDER[(idx + 1) % TAB_ORDER.length];
        switchTab(next);
        document.getElementById(`tab-btn-${next}`)?.focus();
      } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
        e.preventDefault();
        const prev = TAB_ORDER[(idx - 1 + TAB_ORDER.length) % TAB_ORDER.length];
        switchTab(prev);
        document.getElementById(`tab-btn-${prev}`)?.focus();
      } else if (e.key === 'Home') {
        e.preventDefault();
        switchTab(TAB_ORDER[0]);
        document.getElementById(`tab-btn-${TAB_ORDER[0]}`)?.focus();
      } else if (e.key === 'End') {
        e.preventDefault();
        const last = TAB_ORDER[TAB_ORDER.length - 1];
        switchTab(last);
        document.getElementById(`tab-btn-${last}`)?.focus();
      }
    });
  }

  // Cross-tab reactive hooks
  eventBus.on('assignment-synced', ({ assignmentId } = {}) => {
    views.viva.refreshAssignments(assignmentId || null);
  });

  eventBus.on('reviews-updated', async () => {
    try {
      const res = await api.listReviews();
      const items = Array.isArray(res) ? res : res.items || res.reviews || [];
      const pending = items.filter((r) => r.status === 'pending' || !r.status).length;
      updateHitlBadge(pending);
    } catch {
      // Ignore transient refresh errors
    }
  });

  eventBus.on('mcp-status', (st) => {
    const mcpEl = document.getElementById('status-mcp-text');
    if (mcpEl && st) {
      mcpEl.textContent = st.mcp_ready === false || st.ready === false ? 'Offline' : 'Ready';
    }
  });
  eventBus.on('telemetry-updated', refreshHealthBanner);
  eventBus.on('viva-changed', refreshHealthBanner);

  refreshHealthBanner();
  eventBus.emit('reviews-updated');
  switchTab('viva');
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot);
} else {
  boot();
}
