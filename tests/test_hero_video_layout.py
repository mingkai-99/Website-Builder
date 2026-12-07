import json
import shutil
import subprocess
from pathlib import Path

import pytest


def test_video_fills_first_screen_and_keeps_footer_below_it(tmp_path):
    edge = shutil.which('msedge') or 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
    if not Path(edge).is_file():
        pytest.skip('Microsoft Edge is required for the hero layout browser check')
    root = Path(__file__).resolve().parents[1]
    style = (root / 'static/style.css').read_text(encoding='utf-8')
    script = (root / 'static/site.js').read_text(encoding='utf-8')
    # Real browser layout catches both CSS aspect ratios and metadata-driven resizing.
    fixture = tmp_path / 'hero.html'
    fixture.write_text('''<!doctype html><style>''' + style + '''</style>
    <body><script>
    const results=[];
    for(const width of [375,1456,1780])for(const size of ['card','wide'])for(const pages of [false,true]){
      const frame=document.createElement('iframe');frame.style.width=width+'px';frame.style.height='900px';document.body.append(frame);
      const doc=frame.contentDocument;
      doc.open();doc.write('<style>'+''' + json.dumps(style) + '''+'</style><body class="site-body '+(pages?'nav-pages home-view':'')+'"><header class="restaurant-nav">Navigation</header><section id="home" class="restaurant-hero hero-full hero-size-'+size+'"><div class="hero-copy"><p class="eyebrow">WELCOME TO</p><h1>Test</h1><p>Hello World!!!</p><a class="primary button">Explore our menu</a></div></section><footer class="restaurant-footer">Footer</footer>');doc.close();
      const hero=doc.querySelector('#home');
      hero.classList.add('concept-video-hero');
      const video=doc.createElement('video');video.className='concept-hero-video';hero.prepend(video);
      Object.defineProperties(video,{videoWidth:{value:1920},videoHeight:{value:1080}});
      const code=doc.createElement('script');code.textContent=''' + json.dumps(script) + ''';doc.body.append(code);
      video.dispatchEvent(new Event('loadedmetadata'));
      results.push({width,size,pages,bottom:hero.getBoundingClientRect().bottom,viewport:frame.contentWindow.innerHeight,footer:doc.querySelector('footer').getBoundingClientRect().top,fit:frame.contentWindow.getComputedStyle(video).objectFit});
      frame.style.height='700px';
      frame.contentWindow.dispatchEvent(new Event('resize'));
      results.push({width,size,pages,bottom:hero.getBoundingClientRect().bottom,viewport:frame.contentWindow.innerHeight,footer:doc.querySelector('footer').getBoundingClientRect().top,fit:frame.contentWindow.getComputedStyle(video).objectFit});
      frame.remove();
    }
    document.body.textContent=JSON.stringify(results);
    </script>''', encoding='utf-8')
    output = tmp_path / 'layout-result.html'
    with output.open('w', encoding='utf-8') as stream:
        run = subprocess.run([edge, '--headless', '--disable-gpu', '--no-first-run',
                          '--no-default-browser-check', '--allow-file-access-from-files',
                          '--user-data-dir=' + str(tmp_path / 'edge-profile'),
                          '--dump-dom', fixture.as_uri()], stdout=stream, stderr=subprocess.DEVNULL,
                         timeout=45, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    assert run.returncode == 0
    body = output.read_text(encoding='utf-8').split('<body>', 1)[1].split('</body>', 1)[0]
    results = json.loads(body)
    assert len(results) == 24
    assert all(abs(r['bottom'] - r['viewport']) < 1 for r in results), results
    assert all(r['footer'] >= r['viewport'] - 1 for r in results), results
    assert all(r['fit'] == 'contain' for r in results), results
