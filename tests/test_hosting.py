import pytest

from hosting import FolderHosting, SiteGenieHosting, provider_from_env


def test_default_provider_is_sitegenie_and_uploads_nothing(monkeypatch):
    monkeypatch.delenv("HOSTING_PROVIDER", raising=False)
    provider = provider_from_env()
    assert isinstance(provider, SiteGenieHosting) and provider.uploads is False


def test_folder_provider_needs_a_folder_and_unknown_names_fail(monkeypatch, tmp_path):
    monkeypatch.setenv("HOSTING_PROVIDER", "folder")
    monkeypatch.delenv("HOSTING_FOLDER", raising=False)
    with pytest.raises(RuntimeError):
        provider_from_env()
    monkeypatch.setenv("HOSTING_FOLDER", str(tmp_path))
    assert isinstance(provider_from_env(), FolderHosting)
    monkeypatch.setenv("HOSTING_PROVIDER", "nowhere")
    with pytest.raises(RuntimeError):
        provider_from_env()


def test_folder_provider_rejects_unsafe_site_names_and_swaps_atomically(tmp_path):
    provider = FolderHosting(tmp_path / "web")
    release = tmp_path / "release"
    release.mkdir()
    (release / "index.html").write_text("new", encoding="utf-8")
    for bad in ("../escape", "a/b", "", "UPPER"):
        assert provider.deploy(bad, release).ok is False
    assert not (tmp_path / "escape").exists()
    assert provider.deploy("kopi", release).ok
    (release / "index.html").write_text("newer", encoding="utf-8")
    assert provider.deploy("kopi", release).ok
    assert (tmp_path / "web" / "kopi" / "index.html").read_text(encoding="utf-8") == "newer"
    assert [path.name for path in (tmp_path / "web").iterdir()] == ["kopi"]


def test_deploy_failure_leaves_previous_copy_live(tmp_path):
    provider = FolderHosting(tmp_path / "web")
    release = tmp_path / "release"
    release.mkdir()
    (release / "index.html").write_text("old", encoding="utf-8")
    assert provider.deploy("kopi", release).ok
    result = provider.deploy("kopi", tmp_path / "missing")
    assert result.ok is False
    assert (tmp_path / "web" / "kopi" / "index.html").read_text(encoding="utf-8") == "old"
