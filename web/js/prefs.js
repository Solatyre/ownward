import { announce } from './dom.js';

const STORAGE_KEY = 'vivaprep_prefs_v2';
const VALID_THEMES = new Set(['dark', 'light', 'contrast', 'warm']);

const DEFAULT_PREFS = {
  theme: 'light',
  focus: false,
  fontScale: 1.0,
};

let currentPrefs = { ...DEFAULT_PREFS };
let activeUtterance = null;

function loadPrefs() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_PREFS };
    const parsed = JSON.parse(raw);
    return {
      theme: VALID_THEMES.has(parsed.theme) ? parsed.theme : DEFAULT_PREFS.theme,
      focus: Boolean(parsed.focus),
      fontScale: clampScale(parsed.fontScale),
    };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

function savePrefs() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(currentPrefs));
  } catch {
    // Ignore storage quota errors in restricted browsers.
  }
}

function clampScale(val) {
  const n = Number(val);
  if (!Number.isFinite(n)) return 1.0;
  return Math.max(0.85, Math.min(1.3, Math.round(n * 20) / 20));
}

export function applyPrefs(prefs = currentPrefs) {
  const root = document.documentElement;
  root.setAttribute('data-theme', prefs.theme);
  root.setAttribute('data-dyslexia', prefs.theme === 'warm' ? 'on' : 'off');
  root.setAttribute('data-focus', prefs.focus ? 'on' : 'off');
  root.style.setProperty('--font-scale', String(prefs.fontScale));

  const themeSelect = document.getElementById('theme-select');
  if (themeSelect && themeSelect.value !== prefs.theme) {
    themeSelect.value = prefs.theme;
  }

  const focusBtn = document.getElementById('btn-focus-mode');
  if (focusBtn) {
    focusBtn.setAttribute('aria-pressed', prefs.focus ? 'true' : 'false');
    focusBtn.textContent = prefs.focus ? 'Focus: On' : 'Focus: Off';
  }

  const resetBtn = document.getElementById('btn-font-reset');
  if (resetBtn) {
    resetBtn.textContent = `${Math.round(prefs.fontScale * 100)}%`;
  }
}

export function initPrefs() {
  currentPrefs = loadPrefs();
  applyPrefs(currentPrefs);

  const readingMenu = document.getElementById('reading-tools-menu');
  if (readingMenu) {
    const closeReading = (restoreFocus = false) => {
      readingMenu.open = false;
      if (restoreFocus) readingMenu.querySelector('summary')?.focus();
    };
    document.getElementById('btn-close-reading')?.addEventListener('click', () => closeReading(true));
    document.addEventListener('pointerdown', (event) => {
      if (readingMenu.open && !readingMenu.contains(event.target)) closeReading();
    });
    readingMenu.addEventListener('focusout', (event) => {
      if (event.relatedTarget && !readingMenu.contains(event.relatedTarget)) closeReading();
    });
    readingMenu.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape' || !readingMenu.open) return;
      e.preventDefault();
      readingMenu.open = false;
      readingMenu.querySelector('summary')?.focus();
    });
  }

  const themeSelect = document.getElementById('theme-select');
  if (themeSelect) {
    themeSelect.addEventListener('change', () => {
      const next = themeSelect.value;
      if (!VALID_THEMES.has(next)) return;
      currentPrefs.theme = next;
      applyPrefs();
      savePrefs();
      announce(`Theme switched to ${themeSelect.options[themeSelect.selectedIndex]?.text || next}`);
    });
  }

  const focusBtn = document.getElementById('btn-focus-mode');
  if (focusBtn) {
    focusBtn.addEventListener('click', () => {
      currentPrefs.focus = !currentPrefs.focus;
      applyPrefs();
      savePrefs();
      announce(currentPrefs.focus ? 'Focus mode enabled' : 'Focus mode disabled');
    });
  }

  const decBtn = document.getElementById('btn-font-dec');
  const resetBtn = document.getElementById('btn-font-reset');
  const incBtn = document.getElementById('btn-font-inc');

  if (decBtn) {
    decBtn.addEventListener('click', () => {
      currentPrefs.fontScale = clampScale(currentPrefs.fontScale - 0.1);
      applyPrefs();
      savePrefs();
      announce(`Text size ${Math.round(currentPrefs.fontScale * 100)} percent`);
    });
  }

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      currentPrefs.fontScale = 1.0;
      applyPrefs();
      savePrefs();
      announce('Text size reset to 100 percent');
    });
  }

  if (incBtn) {
    incBtn.addEventListener('click', () => {
      currentPrefs.fontScale = clampScale(currentPrefs.fontScale + 0.1);
      applyPrefs();
      savePrefs();
      announce(`Text size ${Math.round(currentPrefs.fontScale * 100)} percent`);
    });
  }
}

/**
 * Web Speech Synthesis helper for Read Aloud on Examiner turns.
 */
export function speakText(text, onStateChange = null) {
  if (!('speechSynthesis' in window) || !text) {
    if (onStateChange) onStateChange(false, 'Speech synthesis is unavailable in this browser.');
    return false;
  }

  const synth = window.speechSynthesis;
  if (synth.speaking && activeUtterance && activeUtterance._rawText === text) {
    synth.cancel();
    activeUtterance = null;
    if (onStateChange) onStateChange(false);
    return false;
  }

  synth.cancel();
  const utter = new SpeechSynthesisUtterance(String(text));
  utter._rawText = text;
  utter.lang = 'en-GB';
  utter.rate = 0.98;
  utter.onstart = () => onStateChange && onStateChange(true);
  utter.onend = () => {
    if (activeUtterance === utter) activeUtterance = null;
    if (onStateChange) onStateChange(false);
  };
  utter.onerror = () => {
    if (activeUtterance === utter) activeUtterance = null;
    if (onStateChange) onStateChange(false);
  };

  activeUtterance = utter;
  synth.speak(utter);
  return true;
}

export function stopSpeaking() {
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel();
  }
  activeUtterance = null;
}
