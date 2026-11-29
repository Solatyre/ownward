/**
 * Safe DOM builders (zero innerHTML with untrusted data).
 * Safely skips null, undefined, false, and boolean children.
 */

export function append(parent, ...children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false || child === true) {
      continue;
    }
    if (Array.isArray(child)) {
      append(parent, ...child);
    } else if (child instanceof Node) {
      parent.appendChild(child);
    } else {
      parent.appendChild(document.createTextNode(String(child)));
    }
  }
  return parent;
}

export function h(tag, attrs = null, ...children) {
  const el = document.createElement(tag);
  let deferredValue = undefined;
  if (attrs && typeof attrs === 'object') {
    for (const [key, val] of Object.entries(attrs)) {
      if (val === null || val === undefined || val === false) {
        continue;
      }
      if (key === 'class' || key === 'className') {
        el.className = String(val);
      } else if (key === 'style' && typeof val === 'object') {
        Object.assign(el.style, val);
      } else if (key === 'dataset' && typeof val === 'object') {
        for (const [dk, dv] of Object.entries(val)) {
          if (dv !== null && dv !== undefined) {
            el.dataset[dk] = String(dv);
          }
        }
      } else if (key.startsWith('on') && typeof val === 'function') {
        el.addEventListener(key.slice(2).toLowerCase(), val);
      } else if (key === 'value' && 'value' in el) {
        deferredValue = val;
      } else if (key in el && (key === 'checked' || key === 'disabled' || key === 'selected' || key === 'open' || key === 'hidden' || key === 'tabIndex')) {
        el[key] = val;
      } else if (val === true) {
        el.setAttribute(key, '');
      } else {
        el.setAttribute(key, String(val));
      }
    }
  }
  append(el, ...children);
  if (deferredValue !== undefined) {
    el.value = deferredValue;
  }
  return el;
}

const disclosureState = new Map();

/**
 * Native <details class="page-disclosure"> whose open state survives re-renders.
 * `autoOpen` forces it open (required interventions, errors) and records that.
 */
export function disclosure(key, summary, children, { open = false, autoOpen = false, id = null, hint = null, class: cls = '' } = {}) {
  if (autoOpen) disclosureState.set(key, true);
  const isOpen = disclosureState.has(key) ? disclosureState.get(key) : open;
  const descriptions = {
    'lec-summary': 'A snapshot of practice sessions and progress.',
    'lec-assessments': 'Find a student, check their progress and open their work.',
    'lec-queue': 'Support students who need a lecturer to step in.',
    'lec-review': 'Read the evidence and give the student guidance.',
    'lec-insights': 'See which topics your class needs help with.',
    'bb-setup': 'Choose the university you want to connect.',
    'bb-source': 'Choose a course or upload an exported submission.',
    'evals-run': 'Check the examiner against eight safety scenarios.',
    'evals-about': 'Understand what is tested and why.',
    'evals-telemetry': 'Inspect model responses and timing.'
  };
  const description = descriptions[key];
  const el = h('details', { class: `page-disclosure ${cls}`.trim(), id, open: isOpen, dataset: { disclosure: key } },
    h('summary', null, h('span', { class: 'disclosure-label' }, h('span', { class: 'disclosure-title' }, summary), description ? h('span', { class: 'disclosure-description' }, description) : null), hint ? h('span', { class: 'page-disclosure-hint' }, hint) : null),
    h('div', { class: 'page-disclosure-body' }, children)
  );
  // Ignore toggles from detached/replaced elements (queued by construction) so a stale
  // render can never overwrite the saved open state; only live user toggles persist.
  el.addEventListener('toggle', () => {
    if (el.isConnected) disclosureState.set(key, el.open);
  });
  return el;
}

export function setDisclosureOpen(key, open = true) {
  disclosureState.set(key, Boolean(open));
  const el = document.querySelector(`details[data-disclosure="${key}"]`);
  if (el) el.open = Boolean(open);
}

export function clear(node) {
  if (!node) return;
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

/** A deliberately small inline formatter: text, code and strong nodes only. */
export function inlineText(value) {
  const fragment = document.createDocumentFragment();
  const text = String(value ?? '');
  const tokens = /`([^`]+)`|\*\*([^*]+)\*\*/g;
  const plain = (part) => document.createTextNode(part.replace(/`|\*\*/g, ''));
  let cursor = 0;
  for (const match of text.matchAll(tokens)) {
    fragment.appendChild(plain(text.slice(cursor, match.index)));
    fragment.appendChild(match[1] !== undefined
      ? h('code', null, match[1].replace(/\*\*/g, ''))
      : h('strong', null, inlineText(match[2])));
    cursor = match.index + match[0].length;
  }
  fragment.appendChild(plain(text.slice(cursor)));
  return fragment;
}

export function chip(label, tone = '') {
  const cls = tone ? `chip chip--${tone}` : 'chip';
  return h('span', { class: cls }, label);
}

/** Consistent page header: bold sans title and a one-line description. First argument is unused (legacy). */
export function pageHead(_legacy, title, description, headingId) {
  return h('header', { class: 'page-head' },
    h('h2', { class: 'page-title', id: headingId || null }, title),
    description ? h('p', { class: 'page-desc' }, description) : null
  );
}

const ICON_PATHS = {
  file: ['M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5z', 'M14 3v5h5', 'M9 13h6', 'M9 17h6'],
  check: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'm8.5 12.3 2.5 2.5 4.5-5'],
  flag: ['M5 21V4', 'M5 4h12l-2 4 2 4H5'],
  clock: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'M12 7v5l3 2'],
  search: ['M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z', 'm20 20-4-4'],
};

/** Inline stroke icon built with createElementNS (static path data only). */
export function icon(name, size = 18) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({
    width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
    'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round',
    'aria-hidden': 'true', focusable: 'false', class: 'icon',
  })) svg.setAttribute(k, String(v));
  for (const d of ICON_PATHS[name] || []) {
    const p = document.createElementNS(ns, 'path');
    p.setAttribute('d', d);
    svg.appendChild(p);
  }
  return svg;
}

export function announce(message) {
  const region = document.getElementById('sr-announcer');
  if (!region) return;
  region.textContent = '';
  requestAnimationFrame(() => {
    region.textContent = String(message || '');
  });
}

export function formatMs(ms) {
  const n = Number(ms);
  if (!Number.isFinite(n) || n < 0) return '—';
  if (n < 1000) return `${Math.round(n)} ms`;
  return `${(n / 1000).toFixed(2)} s`;
}

export function clampPct(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(100, Math.round(n)));
}

/** Scores arrive as 0-100 points (or occasionally 0-1 fractions). Returns a rounded 0-100 number. */
export function toPoints(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  return clampPct(n > 0 && n <= 1 ? n * 100 : n);
}

/** "+12 pp", "0 pp", "-5 pp" — percentage POINTS, never a learning-gain claim. */
export function formatPp(delta) {
  const n = Number(delta);
  if (!Number.isFinite(n)) return '— pp';
  const r = Math.round(n * 10) / 10;
  return `${r > 0 ? '+' : ''}${r} pp`;
}

/**
 * Lightweight, safe syntax highlighter using pure DOM spans (no innerHTML).
 */
const PY_JS_KEYWORDS = new Set([
  'def', 'return', 'if', 'elif', 'else', 'for', 'while', 'in', 'not', 'and', 'or',
  'import', 'from', 'as', 'class', 'try', 'except', 'finally', 'with', 'raise',
  'None', 'True', 'False', 'yield', 'lambda', 'pass', 'break', 'continue', 'async', 'await',
  'function', 'const', 'let', 'var', 'new', 'throw', 'catch', 'switch', 'case', 'default',
  'public', 'private', 'static', 'void', 'int', 'boolean', 'null', 'true', 'false'
]);

export function tokenizeCodeLine(lineText) {
  const frag = document.createDocumentFragment();
  if (!lineText) {
    frag.appendChild(document.createTextNode(' '));
    return frag;
  }

  // Handle single-line comments (# or //)
  let codePart = lineText;
  let commentPart = '';
  const pyCommentIdx = findCommentIndex(lineText, '#');
  const jsCommentIdx = findCommentIndex(lineText, '//');
  let splitIdx = -1;
  if (pyCommentIdx >= 0 && jsCommentIdx >= 0) {
    splitIdx = Math.min(pyCommentIdx, jsCommentIdx);
  } else if (pyCommentIdx >= 0) {
    splitIdx = pyCommentIdx;
  } else if (jsCommentIdx >= 0) {
    splitIdx = jsCommentIdx;
  }
  if (splitIdx >= 0) {
    codePart = lineText.slice(0, splitIdx);
    commentPart = lineText.slice(splitIdx);
  }

  const tokenRe = /("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/g;
  let lastIndex = 0;
  let match;
  while ((match = tokenRe.exec(codePart)) !== null) {
    if (match.index > lastIndex) {
      frag.appendChild(document.createTextNode(codePart.slice(lastIndex, match.index)));
    }
    const tok = match[0];
    if ((tok.startsWith('"') && tok.endsWith('"')) || (tok.startsWith("'") && tok.endsWith("'"))) {
      frag.appendChild(h('span', { class: 'tok-str' }, tok));
    } else if (/^\d/.test(tok)) {
      frag.appendChild(h('span', { class: 'tok-num' }, tok));
    } else if (PY_JS_KEYWORDS.has(tok)) {
      frag.appendChild(h('span', { class: 'tok-kw' }, tok));
    } else if (codePart[match.index + tok.length] === '(') {
      frag.appendChild(h('span', { class: 'tok-fn' }, tok));
    } else {
      frag.appendChild(document.createTextNode(tok));
    }
    lastIndex = tokenRe.lastIndex;
  }
  if (lastIndex < codePart.length) {
    frag.appendChild(document.createTextNode(codePart.slice(lastIndex)));
  }
  if (commentPart) {
    frag.appendChild(h('span', { class: 'tok-com' }, commentPart));
  }
  return frag;
}

function findCommentIndex(line, marker) {
  let quote = null;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quote) {
      if (ch === '\\') {
        i++;
      } else if (ch === quote) {
        quote = null;
      }
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
    } else if (line.startsWith(marker, i)) {
      return i;
    }
  }
  return -1;
}

export function createGaugeSvg(percent) {
  const pct = clampPct(percent);
  const svgNS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('width', '68');
  svg.setAttribute('height', '68');
  svg.setAttribute('viewBox', '0 0 68 68');
  svg.setAttribute('aria-hidden', 'true');

  const r = 27;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - pct / 100);

  const track = document.createElementNS(svgNS, 'circle');
  track.setAttribute('cx', '34');
  track.setAttribute('cy', '34');
  track.setAttribute('r', String(r));
  track.setAttribute('fill', 'none');
  track.setAttribute('stroke', 'var(--bg-subtle)');
  track.setAttribute('stroke-width', '6');

  const fill = document.createElementNS(svgNS, 'circle');
  fill.setAttribute('cx', '34');
  fill.setAttribute('cy', '34');
  fill.setAttribute('r', String(r));
  fill.setAttribute('fill', 'none');
  fill.setAttribute('stroke', pct < 40 ? 'var(--accent-rose)' : pct < 65 ? 'var(--accent-amber)' : 'var(--accent-emerald)');
  fill.setAttribute('stroke-width', '6');
  fill.setAttribute('stroke-linecap', 'round');
  fill.setAttribute('stroke-dasharray', circ.toFixed(2));
  fill.setAttribute('stroke-dashoffset', offset.toFixed(2));
  fill.style.transition = 'stroke-dashoffset 400ms ease, stroke 250ms ease';

  svg.appendChild(track);
  svg.appendChild(fill);
  return svg;
}
