"""Regression for accessible preferences, including persisted Focus mode.

The Reading & display controls live in details#reading-tools-menu (closed by default, summary 'Reading & display').
Every control is reached the way a user reaches it: the summary is clicked, or activated from the keyboard, to open
the menu. Nothing forces a click and nothing assigns .open programmatically.
"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

URL = 'http://127.0.0.1:8005/'
MENU = '#reading-tools-menu'
MENU_SUMMARY = '#reading-tools-menu > summary'
PREF_IDS = ('theme-select', 'btn-focus-mode', 'btn-font-dec', 'btn-font-reset', 'btn-font-inc')

out = Path(__file__).resolve().parent / 'artifacts/reading-tools'
out.mkdir(parents=True, exist_ok=True)
cases = []


def assert_closed_by_default(page):
    menu = page.locator(MENU)
    expect(menu).to_have_count(1)
    expect(menu).to_have_js_property('open', False)
    assert not menu.evaluate('d => d.hasAttribute("open")'), 'Reading & display rendered open on load/reload'


def open_menu(page):
    """Open Reading & display by clicking its summary (no-op if it is already open)."""
    menu = page.locator(MENU)
    expect(menu).to_have_count(1)
    if not menu.evaluate('d => d.open'):
        page.locator(MENU_SUMMARY).click()
    expect(menu).to_have_js_property('open', True)
    return menu


def keyboard_and_escape_check(page):
    """Keyboard opens the menu, Escape closes it and returns focus to its summary, Space reopens it."""
    menu = page.locator(MENU)
    assert_closed_by_default(page)
    page.locator(MENU_SUMMARY).focus()
    page.keyboard.press('Enter')
    expect(menu).to_have_js_property('open', True)
    page.locator('#btn-font-inc').focus()  # focus inside the open menu
    page.keyboard.press('Escape')
    expect(menu).to_have_js_property('open', False)
    focus_on_summary = page.evaluate(
        "document.activeElement !== null && document.activeElement.matches('#reading-tools-menu > summary')")
    assert focus_on_summary, 'Escape did not restore focus to the Reading & display summary'
    page.keyboard.press('Space')
    expect(menu).to_have_js_property('open', True)
    page.keyboard.press('Escape')
    expect(menu).to_have_js_property('open', False)
    return True


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(reduced_motion='reduce')
    page.goto(URL)
    expect(page.locator(MENU)).to_have_count(1)
    keyboard_and_escape_check(page)

    for width in (1280, 320):
        page.set_viewport_size({'width': width, 'height': 900})
        for theme in ('light', 'dark', 'contrast', 'warm'):
            # Fresh load: the menu must be closed again, prefs must come from storage.
            page.reload()
            page.wait_for_load_state('networkidle')
            assert_closed_by_default(page)
            open_menu(page)
            page.locator('#theme-select').select_option(theme)
            expect(page.locator('html')).to_have_attribute('data-theme', theme)
            expect(page.locator('html')).to_have_attribute('data-dyslexia', 'on' if theme == 'warm' else 'off')
            for _ in range(3):
                page.locator('#btn-font-inc').click()
            expect(page.locator('#btn-font-reset')).to_have_text('130%')
            page.locator('#btn-focus-mode').click()
            expect(page.locator('html')).to_have_attribute('data-focus', 'on')

            # Focus mode persists across reload; the menu is closed after reload and must be reopened by its summary.
            page.reload()
            page.wait_for_load_state('networkidle')
            assert_closed_by_default(page)
            open_menu(page)
            expect(page.locator('html')).to_have_attribute('data-focus', 'on')
            expect(page.locator('#btn-focus-mode')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('#theme-select')).to_have_value(theme)
            expect(page.locator('#btn-font-reset')).to_have_text('130%')

            for tab in ('viva', 'blackboard', 'lecturer', 'evals'):
                page.locator(f'#tab-btn-{tab}').click()
                page.wait_for_load_state('networkidle')
                open_menu(page)
                for id_ in PREF_IDS:
                    expect(page.locator('#' + id_)).to_have_count(1)
                    expect(page.locator('#' + id_)).to_be_visible()
                overflow = page.evaluate('Math.max(0, document.documentElement.scrollWidth-innerWidth)')
                if overflow:
                    print(page.evaluate("Array.from(document.querySelectorAll('body *')).filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>({tag:e.tagName,cls:e.className,id:e.id,text:e.textContent,parent:e.parentElement.className,right:e.getBoundingClientRect().right})).slice(0,30)"))
                assert overflow == 0, (width, theme, tab, overflow)
                cases.append({'width': width, 'theme': theme, 'tab': tab, 'focus': True,
                              'text_size': '130%', 'overflow': overflow})

            # Escape from focus mode: the toggle is still reachable after reload and turning it off persists.
            page.locator('#btn-focus-mode').click()
            expect(page.locator('html')).to_have_attribute('data-focus', 'off')
            page.locator('#btn-font-dec').click()
            expect(page.locator('#btn-font-reset')).to_have_text('120%')
            page.locator('#btn-font-reset').click()
            expect(page.locator('#btn-font-reset')).to_have_text('100%')
            page.reload()
            page.wait_for_load_state('networkidle')
            assert_closed_by_default(page)
            open_menu(page)
            expect(page.locator('html')).to_have_attribute('data-focus', 'off')
            expect(page.locator('#btn-font-reset')).to_have_text('100%')
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=str(out / f'toolbar-{width}.png'), animations='disabled')
    browser.close()

(out / 'report.json').write_text(json.dumps(cases, indent=2), encoding='utf-8')
print(f'PASS: {len(cases)} viewport/theme/tab combinations; Reading & display closed by default, keyboard and Escape '
      f'verified, saved focus recoverable after reload, themes and text size persist, zero overflow at 130%.')
