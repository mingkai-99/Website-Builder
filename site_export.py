"""Render a published PageArc site into a self-contained static release."""

import re
import shutil
from pathlib import Path


PAGE_LINK_RE = re.compile(r'href="\?page=([a-z]+)"')
STATIC_RE = re.compile(r"/static/([A-Za-z0-9_][A-Za-z0-9_./-]*)")
UPLOAD_RE = re.compile(r"/uploads/([1-9][0-9]*)/([a-f0-9]{32}\.(?:png|jpg|jpeg|webp|mp4|webm))")
REMOTE_IFRAME_RE = re.compile(r'<iframe\b[^>]*\bsrc="https?://[^"]+"[^>]*>\s*</iframe>', re.IGNORECASE)
REMOTE_IMPORT_RE = re.compile(r"@import\s+url\(['\"]https?://[^)]+\);\s*", re.IGNORECASE)


def _static_references(texts) -> set[str]:
    """Return /static/ file names found in the given text or list of texts."""
    if isinstance(texts, str):
        texts = [texts]
    return {name for text in texts for name in STATIC_RE.findall(text) if ".." not in name.split("/")}


def export_site(render_page, out_dir: Path, static_dir: Path, upload_dir: Path, *, site_id: int, pages: list[str]) -> list[str]:
    """Write HTML and local assets; render_page must use published content."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    uploads = set()
    page_html = []
    for page in pages:
        html = render_page(page)
        page_html.append(html)
        html = PAGE_LINK_RE.sub(lambda match: 'href="' + ('/' if match.group(1) == 'home' else '/' + match.group(1) + '/') + '"', html)
        html = REMOTE_IFRAME_RE.sub('<p class="map-offline">Open directions to view this location on a map.</p>', html)
        target = out_dir / ("index.html" if page == "home" else f"{page}/index.html")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
        files.append(target.relative_to(out_dir).as_posix())
        uploads.update((int(owner), name) for owner, name in UPLOAD_RE.findall(html))

    # Ship only the static files the site really uses, so builder and admin scripts stay out of the release.
    static_dir = Path(static_dir)
    wanted = _static_references(page_html)
    copied = set()
    while wanted - copied:
        name = sorted(wanted - copied)[0]
        copied.add(name)
        source = static_dir / name
        if not source.is_file():
            continue
        target = out_dir / "static" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix == ".css":
            text = REMOTE_IMPORT_RE.sub("", source.read_text(encoding="utf-8"))
            target.write_text(text, encoding="utf-8")
            wanted |= _static_references(text)
        else:
            shutil.copy2(source, target)
            if source.suffix == ".js":
                wanted |= _static_references(source.read_text(encoding="utf-8", errors="ignore"))
        files.append(target.relative_to(out_dir).as_posix())
    for owner, name in uploads:
        if owner != site_id:
            raise ValueError("Published site references another site's upload")
        source = Path(upload_dir) / str(owner) / name
        if not source.is_file():
            raise FileNotFoundError(source)
        target = out_dir / "uploads" / str(owner) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        files.append(target.relative_to(out_dir).as_posix())
    return files
