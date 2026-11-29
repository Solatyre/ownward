"""Capture the live UI without changing viva records or the user's browser profile.

Disclosures are opened the way a user opens them: by clicking their summary. Theme selection happens inside the
Reading & display disclosure (details#reading-tools-menu, closed by default). Class insights
(details#lecturer-analytics-disclosure) is opened before the lecturer screenshot and overflow measurement, so the
analytics content is included in the 320px check.
"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

out = Path(__file__).resolve().parent / 'artifacts/minimalist-ui'
out.mkdir(parents=True, exist_ok=True)


def open_disclosure(page, selector):
    """Click the disclosure's own summary until it is open (no-op if already open)."""
    d = page.locator(selector)
    expect(d).to_have_count(1)
    if not d.evaluate('d => d.open'):
        d.locator('summary').first.click()
    expect(d).to_have_js_property('open', True)
    return d


results = []
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(reduced_motion='reduce')
    page.goto('http://127.0.0.1:8005/')
    page.locator('#tab-btn-viva').wait_for()
    for width in (1280, 320):
        page.set_viewport_size({'width': width, 'height': 900})
        for theme in ('light', 'dark', 'contrast', 'warm'):
            open_disclosure(page, '#reading-tools-menu')
            page.locator('#theme-select').select_option(theme)
            page.locator('#reading-tools-menu > summary').click()
            for tab in ('viva', 'blackboard', 'lecturer', 'evals'):
                page.locator(f'#tab-btn-{tab}').click()
                page.locator(f'#panel-{tab}').wait_for(state='visible')
                page.wait_for_load_state('networkidle')
                if tab == 'lecturer':
                    open_disclosure(page, '#lecturer-analytics-disclosure')
                    expanded_width = page.evaluate('document.documentElement.scrollWidth')
                    assert expanded_width <= width, (theme, tab, expanded_width)
                    page.locator('#lecturer-analytics-disclosure > summary').click()
                page.evaluate('window.scrollTo(0, 0)')
                page.screenshot(path=str(out / f'{theme}-{tab}-{width}.png'), animations='disabled')
                overflow = page.evaluate('Math.max(0, document.documentElement.scrollWidth - innerWidth)')
                results.append({'width': width, 'theme': theme, 'tab': tab, 'overflow': overflow})
    browser.close()
(out / 'report.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
failures = [r for r in results if r['overflow']]
print(json.dumps({'screenshots': len(results), 'overflow_failures': failures}))
raise SystemExit(int(bool(failures)))
