import json
from pathlib import Path

from hosting import CloudflarePagesHosting, external_providers_from_env


def test_external_providers_are_selected_from_server_configuration(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")
    monkeypatch.setenv("CLOUDFLARE_PROJECTS_JSON", json.dumps({"cloud": "cloud-test"}))
    providers = external_providers_from_env()
    assert isinstance(providers["cloudflare"], CloudflarePagesHosting)
    assert providers["cloudflare"].preview_url("cloud") == "https://cloud-test.pages.dev"
    assert "hostinger" not in providers


def test_cloudflare_uploads_exact_release_to_assigned_project(monkeypatch, tmp_path):
    calls = []
    def run(command, **kwargs):
        calls.append((command, kwargs))
        return type("Result", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()
    monkeypatch.setattr("hosting.subprocess.run", run)
    monkeypatch.setattr("hosting.shutil.which", lambda _: "wrangler")
    release = tmp_path / "release"
    release.mkdir()
    (release / "index.html").write_text("hello")
    provider = CloudflarePagesHosting("account", "secret", {"cloud": "cloud-test"})
    assert provider.deploy("cloud", release).ok
    assert calls[0][0] == ["wrangler", "pages", "deploy", str(release), "--project-name", "cloud-test", "--branch", "main"]
    assert calls[0][1]["env"]["CLOUDFLARE_API_TOKEN"] == "secret"
    assert calls[0][1]["cwd"] == release.resolve()
    assert not provider.deploy("other", release).ok
    assert not provider.deploy("../cloud", release).ok


def test_cloudflare_deploy_resolves_relative_release_before_changing_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    release = Path("releases/site/first")
    release.mkdir(parents=True)
    (release / "index.html").write_text("hello")
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return type("Result", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()

    monkeypatch.setattr("hosting.subprocess.run", run)
    monkeypatch.setattr("hosting.shutil.which", lambda _: "wrangler")
    provider = CloudflarePagesHosting("account", "secret", {"cloud": "cloud-test"})
    assert provider.deploy("cloud", release).ok
    command, options = calls[0]
    assert Path(command[3]) == release.resolve()
    assert options["cwd"] == release.resolve()


def test_cloudflare_configuration_is_incomplete_without_credentials(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    assert "cloudflare" not in external_providers_from_env()


def test_cloudflare_attaches_domain_and_reads_activation_state(monkeypatch):
    calls = []
    class Response:
        status_code = 200
        is_success = True
        def json(self):
            return {"success": True, "result": {"status": "active"}}
    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return Response()
    monkeypatch.setattr("hosting.httpx.request", request)
    provider = CloudflarePagesHosting("account", "secret", {"cloud": "cloud-test"})
    assert provider.attach_domain("cloud", "www.example.com").ok
    assert provider.domain_status("cloud", "www.example.com") == "active"
    assert calls[0][0] == "POST" and calls[1][0] == "GET"
    assert calls[0][1].endswith("/accounts/account/pages/projects/cloud-test/domains")
    assert calls[0][2]["json"] == {"name": "www.example.com"}
