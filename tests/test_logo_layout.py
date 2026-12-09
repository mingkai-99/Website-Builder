"""Check logo sizing and transparent padding in a real browser."""
import base64
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest


def test_header_logos_trim_padding_and_fit_all_header_layouts(tmp_path):
    browser = shutil.which("google-chrome") or shutil.which("chromium")
    if not browser:
        browser = next((str(path) for path in (
            Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
            Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
        ) if path.exists()), None)
    if not browser:
        pytest.skip("Chrome or Edge is required for the logo layout check")
    root = Path(__file__).resolve().parents[1]
    css = re.sub(r"@import[^;]+;", "", (root / "static/style.css").read_text(encoding="utf-8"))
    script = (root / "static/site.js").read_text(encoding="utf-8")
    frames = []
    fixtures = {
        "padded": (512, 512, '<rect x="148" y="204" width="222" height="210" fill="green"/>'),
        "opaque": (512, 512, '<rect width="512" height="512" fill="green"/>'),
        "wide": (800, 150, '<rect width="800" height="150" fill="green"/>'),
        "blank": (512, 512, ""),
    }
    for width in (390, 1522):
        for header in ("left", "center", "sidebar"):
            for name, (w, h, drawing) in fixtures.items():
                svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">{drawing}</svg>'
                src = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
                inner = f'''<!doctype html><style>{css}</style><body class="site-body theme-warm">
                    <header class="restaurant-nav header-{header}">
                    <a class="restaurant-brand"><img src="{src}" alt="Cafe logo"></a>
                    <nav><a>About</a><a>Menu</a><a>Locations</a></nav></header>
                    <script>{script}</script>'''
                frames.append(f'<iframe data-name="{width}/{header}/{name}" data-original="{src}" '
                              f'style="width:{width}px;height:900px" srcdoc="{html.escape(inner, quote=True)}"></iframe>')
    check = '''<script>setTimeout(()=>{
      const results=[...document.querySelectorAll('iframe')].map(frame=>{
        const doc=frame.contentDocument,img=doc.querySelector('.restaurant-brand img');
        const r=img.getBoundingClientRect(),header=doc.querySelector('header').getBoundingClientRect();
        const nav=doc.querySelector('nav').getBoundingClientRect();
        const padded=frame.dataset.name.endsWith('/padded');
        return {name:frame.dataset.name,loaded:img.complete&&img.naturalWidth>0,
          cropped:!padded||(img.naturalWidth<512&&img.naturalHeight<512),
          heightOK:r.height<=64.1&&(!padded||r.height>=63),
          contained:r.left>=header.left&&r.right<=header.right+.1&&r.top>=header.top&&r.bottom<=header.bottom+.1,
          noOverlap:r.right<=nav.left+.1||r.bottom<=nav.top+.1,
          originalKept:padded||img.src===frame.dataset.original};
      });
      document.body.insertAdjacentHTML('beforeend','<pre id="results">'+JSON.stringify(results)+'</pre>');
    },1200)</script>'''
    page = tmp_path / "logos.html"
    page.write_text("<!doctype html>" + "".join(frames) + check, encoding="utf-8")
    run = subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run",
                          f"--user-data-dir={tmp_path / 'browser'}", "--virtual-time-budget=4000",
                          "--dump-dom", page.as_uri()], capture_output=True, text=True, timeout=40)
    assert run.returncode == 0, run.stderr[-1000:]
    match = re.search(r'<pre id="results">(\[.*?\])</pre>', run.stdout)
    assert match, run.stdout[-1000:]
    results = json.loads(match.group(1))
    assert len(results) == 24
    failed = [row for row in results if not all(value for key, value in row.items() if key != "name")]
    assert not failed, failed
