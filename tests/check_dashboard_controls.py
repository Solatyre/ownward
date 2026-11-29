"""Read-only browser checks for the reference dashboard against the running app.

The Lecturer summary counts and the assessments table/filter are collapsed cards that start closed. Each card is
opened by clicking its own summary (ancestors first, outermost to innermost). Nothing forces a click or assigns .open.
"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ANCESTOR_CHAIN_JS = ("el => { const out = []; let d = el.parentElement && el.parentElement.closest('details');"
                     " while (d) { out.unshift(d); d = d.parentElement && d.parentElement.closest('details'); }"
                     " return out; }")
SUMMARY_CARD = '#lecturer-summary-disclosure'
ASSESSMENTS_CARD = '#lecturer-assessments-disclosure'

out = Path(__file__).resolve().parent / 'artifacts/dashboard-controls'
out.mkdir(parents=True, exist_ok=True)
checks = []


def open_ancestors(target):
    """Click each ancestor <details>' own summary, outermost first, so the target becomes visible."""
    target = target.first
    target.wait_for(state='attached', timeout=15000)
    chain = target.evaluate_handle(ANCESTOR_CHAIN_JS)
    count = chain.evaluate('a => a.length')
    for i in range(count):
        node = chain.evaluate_handle(f'a => a[{i}]').as_element()
        if not node.evaluate('d => d.open'):
            node.evaluate_handle("d => d.querySelector(':scope > summary')").as_element().click()
        assert node.evaluate('d => d.open'), f'ancestor details {i + 1}/{count} did not open'


def open_card(page, selector):
    """Open a collapsed card: its ancestors first, then its own summary."""
    d = page.locator(selector)
    expect(d).to_have_count(1, timeout=15000)
    open_ancestors(d)
    if not d.evaluate('d => d.open'):
        page.locator(f'{selector} > summary').click()
    expect(d).to_have_js_property('open', True, timeout=5000)


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
    page.goto('http://127.0.0.1:8005/')
    sessions = page.request.get('http://127.0.0.1:8005/api/vivas').json()['items']
    page.locator('#tab-btn-lecturer').click()
    # Session summary is always visible; it is not a disclosure.
    expect(page.locator(SUMMARY_CARD)).to_be_visible()
    assert page.locator(SUMMARY_CARD).evaluate('e => e.tagName') == 'SECTION'
    expect(page.locator(SUMMARY_CARD + ' summary')).to_have_count(0)
    expect(page.locator('.stat-value').first).to_have_text(str(len(sessions)))
    # The queue and searchable records are available without opening a dropdown.
    for selector in (ASSESSMENTS_CARD, '#lecturer-queue-disclosure'):
        expect(page.locator(selector)).to_be_visible()
        assert page.locator(selector).evaluate('e => e.tagName') == 'SECTION'
        expect(page.locator(selector + ' summary')).to_have_count(0)
    checks.append('Summary, pending queue and searchable assessments are always visible')
    for i, status in enumerate(('completed', 'paused', 'active'), 1):
        expected = sum((v['status'] == status if status != 'active' else v['status'] not in ('completed', 'paused')) for v in sessions)
        expect(page.locator('.stat-value').nth(i)).to_have_text(str(expected))
        page.select_option('#ov-status', status)
        expect(page.locator('.ov-table tbody tr')).to_have_count(min(expected, 10))
    checks.append('Four summary counts and three status filters match live API')
    page.select_option('#ov-status', 'all')
    if sessions:
        name = sessions[0]['student_name']
        page.locator('#ov-search').fill(name)
        expect(page.locator('#ov-search')).to_be_focused()
        expect(page.locator('.ov-table tbody tr').first).to_contain_text(name)
        page.locator('#ov-search').fill('NO_MATCH_928104')
        expect(page.get_by_text('No assessments match', exact=True)).to_be_visible()
        page.locator('#ov-clear').click()
        expect(page.locator('#ov-search')).to_have_value('')
        checks.append('Search, retained input focus, no-match state and clear filters')
    page.screenshot(path=str(out / 'assessment-overview.png'), full_page=True, animations='disabled')
    active = next((v for v in sessions if v['status'] not in ('completed', 'paused')), None)
    if active:
        page.locator('#ov-search').fill(active['student_name'])
        page.locator('.ov-table tbody button').first.click()
        expect(page.locator('#panel-viva')).to_be_visible()
        checks.append('Open row action navigates to viva')
    page.locator('#tab-btn-viva').focus()
    page.keyboard.press('ArrowDown')
    expect(page.locator('#tab-btn-blackboard')).to_be_focused()
    checks.append('Vertical sidebar ArrowDown keyboard navigation')
    browser.close()
(out / 'report.json').write_text(json.dumps({'passed':checks}, indent=2), encoding='utf-8')
print(json.dumps({'passed':checks}))
