import { api } from './api.js';
import { h, clear, announce } from './dom.js';

const PROVIDERS = [
  { id: 'smart_structural', label: 'Local smart structural examiner', hint: 'No key, no cloud call' },
  { id: 'openai', label: 'OpenAI', hint: 'Cloud — needs a key' },
  { id: 'gemini', label: 'Google Gemini', hint: 'Cloud — needs a key' },
  { id: 'anthropic', label: 'Anthropic Claude', hint: 'Cloud — needs a key' },
];

/** Accessible, memory-only engine switcher. The key lives only in the password input until submit. */
export function initEngineSwitcher(ctx) {
  const trigger = document.getElementById('pill-engine');
  const dialog = document.getElementById('engine-dialog');
  const form = document.getElementById('engine-form');
  const options = document.getElementById('engine-options');
  const keyInput = document.getElementById('engine-key');
  const msg = document.getElementById('engine-msg');
  const current = document.getElementById('engine-current');
  const save = document.getElementById('engine-save');
  const cancel = document.getElementById('engine-cancel');
  if (!trigger || !dialog || !form) return;

  let selected = 'smart_structural';
  let busy = false;
  let dirty = false; // user touched provider/key during this open; never overwrite with server state
  keyInput.addEventListener('input', () => {
    dirty = true;
  });

  function showMsg(text, tone) {
    msg.hidden = !text;
    msg.textContent = text || '';
    msg.dataset.tone = tone || '';
  }

  function syncKeyField() {
    const local = selected === 'smart_structural';
    keyInput.disabled = local || busy;
    if (local) keyInput.value = '';
  }

  function renderOptions() {
    clear(options);
    for (const p of PROVIDERS) {
      const id = `engine-opt-${p.id}`;
      options.appendChild(
        h(
          'label',
          { class: 'engine-option', for: id },
          h('input', {
            id,
            type: 'radio',
            name: 'engine-provider',
            value: p.id,
            checked: selected === p.id,
            disabled: busy,
            onChange: () => {
              selected = p.id;
              dirty = true;
              showMsg('');
              syncKeyField();
            },
          }),
          h('span', null, h('strong', null, p.label), h('span', { class: 'muted engine-opt-hint' }, ` ${p.hint}`))
        )
      );
    }
    syncKeyField();
  }

  function describe(st) {
    if (!st || typeof st !== 'object') return 'Engine status unavailable.';
    const bits = [];
    const selectedP = st.selected_provider || st.configured_provider;
    if (selectedP) bits.push(`Selected: ${selectedP}`);
    if (st.last_provider || st.last_response_provider) bits.push(`Last response from: ${st.last_provider || st.last_response_provider}`);
    if (st.label) bits.push(`Status: ${st.label}`);
    return bits.length ? bits.join(' · ') : 'Engine status unavailable.';
  }

  // Incremented on every open/close so late async results never touch a closed or reopened dialog.
  let session = 0;

  async function open() {
    if (dialog.open) return;
    const mine = ++session;
    busy = false;
    dirty = false;
    save.disabled = false;
    save.textContent = 'Apply engine';
    showMsg('');
    keyInput.value = '';
    current.textContent = 'Checking current engine…';
    renderOptions();
    dialog.showModal();
    try {
      const st = await api.llmStatus();
      if (mine !== session || !dialog.open) return;
      const known = st && (st.selected_provider || st.configured_provider);
      if (!busy && !dirty && PROVIDERS.some((p) => p.id === known)) {
        selected = known;
        renderOptions();
      }
      current.textContent = describe(st);
    } catch {
      if (mine !== session || !dialog.open) return;
      current.textContent = 'Engine status unavailable.';
    }
  }

  function close() {
    keyInput.value = '';
    if (dialog.open) dialog.close();
    else resetAfterClose();
  }

  function resetAfterClose() {
    session++;
    keyInput.value = '';
    busy = false;
    save.disabled = false;
    save.textContent = 'Apply engine';
  }

  trigger.addEventListener('click', open);
  cancel.addEventListener('click', close);

  // Native <dialog> already traps focus and handles Escape; clear the secret and return focus on any close path.
  dialog.addEventListener('close', () => {
    resetAfterClose();
    trigger.focus();
  });
  dialog.addEventListener('click', (e) => {
    if (e.target === dialog) close();
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (busy || !dialog.open) return;
    const mine = session;
    // Read the key before any re-render, then clear the field immediately.
    const payload = { provider: selected };
    const key = keyInput.value.trim();
    if (key && selected !== 'smart_structural') payload.api_key = key;
    keyInput.value = '';
    busy = true;
    save.disabled = true;
    save.textContent = 'Applying…';
    renderOptions();
    showMsg('');
    try {
      const st = await api.configureLlm(payload);
      payload.api_key = '';
      announce('AI engine updated.');
      ctx.emit('telemetry-updated');
      if (mine !== session || !dialog.open) return; // closed meanwhile: no UI changes
      busy = false;
      save.textContent = 'Apply engine';
      current.textContent = describe(st);
      close();
    } catch (err) {
      payload.api_key = '';
      if (mine !== session || !dialog.open) return;
      busy = false;
      save.disabled = false;
      save.textContent = 'Apply engine';
      renderOptions();
      // Server errors are redacted by the API; never echo anything the user typed.
      const text = err && err.status === 422 ? 'The engine request was rejected. Check the provider and key.' : String((err && err.message) || 'Could not apply engine.');
      showMsg(key && text.includes(key) ? 'Could not apply engine.' : text, 'error');
    }
  });
}
