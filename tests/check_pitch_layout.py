"""Check rendered slide text bounds and overlap at both judging resolutions."""
import functools
import http.server
import json
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tests/artifacts/pitch-layout'

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(ROOT / 'pitch')))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    results, errors = [], []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(reduced_motion='reduce')
            page.on('pageerror', lambda e: errors.append(str(e)))
            for width, height in [(1280, 720), (1440, 900)]:
                page.set_viewport_size({'width': width, 'height': height})
                page.goto(f'http://127.0.0.1:{server.server_port}/slides.html')
                for slide in range(1, 8):
                    if slide > 1:
                        page.locator('#btn-next').click()
                    page.locator(f'.slide.active[data-slide="{slide}"]').wait_for()
                    page.evaluate('async () => { await document.fonts.ready; await Promise.all(document.getAnimations().filter(a => a.effect.getTiming().iterations !== Infinity).map(a => a.finished.catch(() => {}))); }')
                    data = page.locator('.slide.active').evaluate('''root => {
                        const bounds = root.getBoundingClientRect(), nodes = [];
                        const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
                        while (walk.nextNode()) {
                            const n = walk.currentNode;
                            if (!n.textContent.trim() || !n.parentElement.checkVisibility()) continue;
                            const r = document.createRange(); r.selectNodeContents(n);
                            for (const b of r.getClientRects()) if (b.width > 0 && b.height > 0)
                                nodes.push({text:n.textContent.trim().slice(0,90), x:b.left,y:b.top,right:b.right,bottom:b.bottom});
                        }
                        const clipped = nodes.filter(n => n.x < bounds.left-1 || n.right > bounds.right+1 || n.y < bounds.top-1 || n.bottom > bounds.bottom+1);
                        const overlaps = [];
                        for (let i=0;i<nodes.length;i++) for (let j=i+1;j<nodes.length;j++) {
                            const a=nodes[i],b=nodes[j];
                            if (Math.min(a.right,b.right)-Math.max(a.x,b.x)>2 && Math.min(a.bottom,b.bottom)-Math.max(a.y,b.y)>2)
                                overlaps.push([a.text,b.text]);
                        }
                        return {clipped,overlaps};
                    }''')
                    page.screenshot(path=str(OUT / f'{width}-slide-{slide}.png'))
                    results.append({'viewport':f'{width}x{height}','slide':slide,**data})
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    report = {'slides':results,'page_errors':errors}
    (OUT / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    failures = [r for r in results if r['clipped'] or r['overlaps']]
    print(json.dumps({'checked':len(results),'failures':failures,'page_errors':errors}, indent=2))
    return int(bool(failures or errors))

if __name__ == '__main__':
    raise SystemExit(main())
