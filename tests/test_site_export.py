from pathlib import Path

import pytest

from site_export import export_site


def test_export_writes_page_routes_and_local_assets(tmp_path):
    static_dir = tmp_path / "source-static"
    static_dir.mkdir()
    (static_dir / "style.css").write_text("body{}", encoding="utf-8")
    upload_dir = tmp_path / "uploads"
    (upload_dir / "1").mkdir(parents=True)
    image = "a" * 32 + ".png"
    (upload_dir / "1" / image).write_bytes(b"image")
    rendered = []

    def render(page):
        rendered.append(page)
        return f'<link rel="stylesheet" href="/static/style.css"><a href="?page=menu">Menu</a><img src="/uploads/1/{image}"><p>{page}</p>'

    files = export_site(render, tmp_path / "export", static_dir, upload_dir, site_id=1, pages=["home", "menu"])
    assert "index.html" in files and "menu/index.html" in files
    assert rendered == ["home", "menu"]
    assert 'href="/menu/"' in (tmp_path / "export" / "index.html").read_text(encoding="utf-8")
    assert (tmp_path / "export" / "static" / "style.css").read_text(encoding="utf-8") == "body{}"
    assert (tmp_path / "export" / "uploads" / "1" / image).read_bytes() == b"image"


@pytest.mark.parametrize("page", ["home", "locations"])
def test_export_preserves_embedded_map_and_directions_but_removes_external_font(tmp_path, page):
    static_dir = tmp_path / "source-static"
    static_dir.mkdir()
    (static_dir / "style.css").write_text("@import url('https://fonts.googleapis.com/css2?family=DM+Sans');\nbody{font-family:Arial}", encoding="utf-8")
    iframe = '<iframe title="Map of Demo Cafe" src="https://maps.google.com/maps?q=Petaling%20Jaya&amp;output=embed" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>'
    html = f'<link href="/static/style.css"><div class="location-map-panel">{iframe}<a href="https://maps.google.com/">Directions</a></div>'
    export_site(lambda page: html, tmp_path / "export", static_dir, tmp_path / "uploads", site_id=1, pages=[page])
    target = "index.html" if page == "home" else "locations/index.html"
    exported = (tmp_path / "export" / target).read_text(encoding="utf-8")
    assert iframe in exported
    assert "map-offline" not in exported
    assert 'href="https://maps.google.com/"' in exported
    assert "fonts.googleapis.com" not in (tmp_path / "export" / "static" / "style.css").read_text(encoding="utf-8")


def test_export_includes_menu_reader_assets(tmp_path):
    static_dir = Path(__file__).resolve().parents[1] / "static"
    html = '<link rel="stylesheet" href="/static/menu-reader.css?v=20261210-1"><script src="/static/menu-reader.js?v=20261210-1"></script>'
    files = export_site(lambda page: html, tmp_path / "export", static_dir, tmp_path / "uploads", site_id=1, pages=["menu"])
    for name in ("menu-reader.css", "menu-reader.js"):
        assert f"static/{name}" in files
        assert (tmp_path / "export" / "static" / name).read_text(encoding="utf-8") == (static_dir / name).read_text(encoding="utf-8")


def test_export_ships_only_referenced_static_files(tmp_path):
    static_dir = tmp_path / "source-static"
    static_dir.mkdir()
    (static_dir / "style.css").write_text("a{background:url('/static/food-placeholder.svg')}", encoding="utf-8")
    (static_dir / "site.js").write_text("console.log(1)", encoding="utf-8")
    (static_dir / "food-placeholder.svg").write_text("<svg/>", encoding="utf-8")
    (static_dir / "builder.js").write_text("secret builder", encoding="utf-8")
    (static_dir / "admin.js").write_text("secret admin", encoding="utf-8")
    html = '<link href="/static/style.css?v=1"><script src="/static/site.js"></script><img src="/static/../app.py">'
    files = export_site(lambda page: html, tmp_path / "export", static_dir, tmp_path / "uploads", site_id=1, pages=["home"])
    assert sorted(f for f in files if f.startswith("static/")) == ["static/food-placeholder.svg", "static/site.js", "static/style.css"]
    assert not (tmp_path / "export" / "static" / "builder.js").exists()
    assert not (tmp_path / "export" / "static" / "admin.js").exists()
