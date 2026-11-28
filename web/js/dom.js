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
