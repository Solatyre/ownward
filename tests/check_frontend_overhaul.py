"""Real browser regression for settings contrast, geometry and dismissal."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from harness import IsolatedServer

CONTRAST = """el => {
  const rgb = value => value.match(/[\\d.]+/g).slice(0, 3).map(Number);
  const luminance = value => rgb(value).map(v => {
    v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
  }).reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
  const style = getComputedStyle(el);
  const fg = luminance(style.color), bg = luminance(style.backgroundColor);
  return (Math.max(fg, bg) + .05) / (Math.min(fg, bg) + .05);
}"""

def main():
    report = []
    with IsolatedServer('frontend-overhaul') as server, sync_playwright() as pw:
        browser = pw.chromium.launch()
        errors = []
        for width in (1280, 320):
            for theme in ('light', 'dark', 'contrast', 'warm'):
                page = browser.new_page(viewport={'width': width, 'height': 900}, reduced_motion='reduce')
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(server.base)
                page.wait_for_load_state('networkidle')
                menu = page.locator('#reading-tools-menu')
                summary = menu.locator('summary')
                before = page.locator('.launch-title').bounding_box()
                summary.click()
                after = page.locator('.launch-title').bounding_box()
                assert abs(before['y'] - after['y']) < 1, 'Opening preferences shifts the page'
                page.locator('#theme-select').select_option(theme)
                for state in (False, True):
                    button = page.locator('#btn-focus-mode')
                    if (button.get_attribute('aria-pressed') == 'true') != state:
                        button.click()
                    expect(button).to_have_text('Focus: On' if state else 'Focus: Off')
                    ratio = button.evaluate(CONTRAST)
                    assert ratio >= 4.5, (theme, state, ratio)
                    assert button.bounding_box()['height'] >= 44
                    report.append({'width': width, 'theme': theme, 'focus': state, 'contrast': round(ratio, 2)})
                for _ in range(3):
                    page.locator('#btn-font-inc').click()
                box = page.locator('#a11y-toolbar').bounding_box()
                assert box['x'] >= 0 and box['x'] + box['width'] <= width + 1
                assert box['y'] + box['height'] <= 901
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.locator('#btn-focus-mode').focus()
                page.keyboard.press('Escape')
                expect(menu).to_have_js_property('open', False)
                expect(summary).to_be_focused()
                summary.click()
                page.locator('#btn-close-reading').click()
                expect(menu).to_have_js_property('open', False)
                expect(summary).to_be_focused()
                summary.click()
                page.locator('.brand-name').click()
                expect(menu).to_have_js_property('open', False)
                summary.click()
                page.locator('#tab-btn-viva').focus()
                expect(menu).to_have_js_property('open', False)
                # Restore normal text and capture both open and resting states.
                summary.click()
                page.locator('#btn-font-reset').click()
                page.screenshot(path=str(server.run_dir / f'settings-{theme}-{width}.png'), animations='disabled')
                page.keyboard.press('Escape')
                for tab in ('viva', 'blackboard', 'lecturer', 'evals'):
                    page.locator('#tab-btn-' + tab).click()
                    page.wait_for_load_state('networkidle')
                    page.screenshot(path=str(server.run_dir / f'{tab}-{theme}-{width}.png'), animations='disabled')
                page.close()
        # The panel has subtle motion, disabled for users who request reduced motion.
        for motion in ('reduce', 'no-preference'):
            page = browser.new_page(reduced_motion=motion)
            page.goto(server.base)
            page.locator('#reading-tools-menu > summary').click()
            animation = page.locator('#a11y-toolbar').evaluate('e => getComputedStyle(e).animationName')
            assert (animation != 'none') == (motion == 'no-preference'), (motion, animation)
            page.close()
        assert not errors, errors
        browser.close()
        (server.run_dir / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(f'PASS: {len(report)} settings states, contrast >= 4.5:1, no layout shift, dismissal, keyboard, 130% text, both motion preferences; 40 screenshots.')

if __name__ == '__main__':
    main()
