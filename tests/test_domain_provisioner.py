import json
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest

from scripts.provision_custom_domains import ProvisionError, activate_published_domain, process_request_file, provision_domain


@pytest.fixture
def settings(tmp_path):
    return {
        "public_ip": "203.0.113.24",
        "cert_email": "admin@example.com",
        "upstream": "http://127.0.0.1:8001",
        "nginx_dir": tmp_path / "nginx",
        "acme_root": tmp_path / "acme",
        "cert_root": tmp_path / "letsencrypt",
    }


@pytest.fixture
def request_data():
    return {"request_id": "a" * 32, "site_id": 12, "slug": "kopi", "domain": "www.kopi.example"}


def fake_dependencies(dns=("203.0.113.24",), nginx_dump="# configuration file /etc/nginx/sites-enabled/waybia:\nserver_name staging.waybia.com;\n", fail=None):
    calls = []

    def run(args):
        calls.append(args)
        if args == ["nginx", "-T"]:
            return nginx_dump
        if fail and args[: len(fail)] == fail:
            raise ProvisionError("Command failed")
        return ""

    def resolve(_domain):
        return dns

    def fetch(_url):
        return 200

    return run, resolve, fetch, calls


def test_provisions_isolated_https_site_after_dns_matches(settings, request_data):
    run, resolve, fetch, calls = fake_dependencies()
    progress = []
    result = provision_domain(request_data, settings, run, resolve, fetch, progress.append, resolve_aaaa=lambda _: ())
    assert result["state"] == "ready"
    assert [item["state"] for item in progress] == ["checking_dns", "configuring_https", "testing"]
    config = (settings["nginx_dir"] / "sitegenie-customer-www.kopi.example.conf").read_text()
    assert "server_name www.kopi.example;" in config
    assert "ssl_certificate" in config
    assert "proxy_pass http://127.0.0.1:8001;" in config
    assert "location / { return 301 https://$host$request_uri; }\n}\nserver {" in config
    assert any(args[:2] == ["certbot", "certonly"] for args in calls)
    assert ["nginx", "-t"] in calls


def test_wrong_dns_never_touches_nginx(settings, request_data):
    run, resolve, fetch, calls = fake_dependencies(dns=("198.51.100.10",))
    with pytest.raises(ProvisionError, match="DNS A record"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: ())
    assert not settings["nginx_dir"].exists()
    assert calls == []


def test_old_ipv6_record_blocks_activation(settings, request_data):
    run, resolve, fetch, calls = fake_dependencies()
    with pytest.raises(ProvisionError, match="AAAA"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: {"2001:db8::1"})
    assert calls == []


def test_existing_waybia_hostname_cannot_be_taken_over(settings, request_data):
    run, resolve, fetch, _ = fake_dependencies(nginx_dump="server_name staging.waybia.com www.kopi.example;\n")
    with pytest.raises(ProvisionError, match="already belongs"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: ())
    assert not settings["nginx_dir"].exists()


def test_existing_nginx_wildcard_cannot_be_taken_over(settings, request_data):
    run, resolve, fetch, _ = fake_dependencies(nginx_dump="server_name .kopi.example;\n")
    with pytest.raises(ProvisionError, match="already belongs"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: ())
    assert not settings["nginx_dir"].exists()


def test_existing_nginx_regex_cannot_be_taken_over(settings, request_data):
    run, resolve, fetch, _ = fake_dependencies(nginx_dump=r"server_name ~^www\.kopi\.example$;" + "\n")
    with pytest.raises(ProvisionError, match="already belongs"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: ())


def test_failed_nginx_validation_removes_new_site(settings, request_data):
    run, resolve, fetch, _ = fake_dependencies(fail=["nginx", "-t"])
    with pytest.raises(ProvisionError, match="Nginx configuration"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: ())
    assert not (settings["nginx_dir"] / "sitegenie-customer-www.kopi.example.conf").exists()


def test_failed_certificate_leaves_retryable_http_site(settings, request_data):
    run, resolve, fetch, _ = fake_dependencies(fail=["certbot", "certonly"])
    with pytest.raises(ProvisionError, match="certificate"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: ())
    config = (settings["nginx_dir"] / "sitegenie-customer-www.kopi.example.conf").read_text()
    assert "listen 80" in config
    assert "ssl_certificate" not in config


def test_invalid_domain_is_rejected_before_commands(settings, request_data):
    request_data["domain"] = "bad;rm -rf"
    run, resolve, fetch, calls = fake_dependencies()
    with pytest.raises(ProvisionError, match="Invalid domain"):
        provision_domain(request_data, settings, run, resolve, fetch, lambda _: None, resolve_aaaa=lambda _: ())
    assert calls == []


def test_worker_records_failed_setup_and_removes_processed_request(settings, request_data, tmp_path):
    directory = tmp_path / "activation"
    path = directory / "requests" / f"{request_data['request_id']}.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(request_data))

    def fail(_data, _settings, progress):
        progress({"state": "checking_dns", "message": "Checking DNS"})
        raise ProvisionError("DNS A record does not match")

    result = process_request_file(path, directory, settings, provision=fail)
    assert result["state"] == "failed"
    assert not path.exists()
    status = json.loads((directory / "status" / "12.json").read_text())
    assert status["state"] == "failed"
    assert status["request_id"] == request_data["request_id"]


def test_worker_activates_site_before_reporting_success(settings, request_data, tmp_path):
    directory = tmp_path / "activation"
    path = directory / "requests" / f"{request_data['request_id']}.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(request_data))
    activated = []

    def succeed(_data, _settings, progress):
        progress({"state": "testing", "message": "Testing"})
        return {"state": "ready", "message": "HTTPS verified"}

    result = process_request_file(path, directory, settings, provision=succeed, activate=lambda data, _: activated.append(data["domain"]))
    assert result["state"] == "active"
    assert activated == ["www.kopi.example"]
    assert json.loads((directory / "status" / "12.json").read_text())["state"] == "active"
    assert not path.exists()


def test_worker_rejects_invalid_site_id_before_writing_status(settings, request_data, tmp_path):
    directory = tmp_path / "activation"
    path = directory / "requests" / f"{request_data['request_id']}.json"
    path.parent.mkdir(parents=True)
    request_data["site_id"] = "../../outside"
    path.write_text(json.dumps(request_data))

    with pytest.raises(ProvisionError, match="Invalid activation request"):
        process_request_file(path, directory, settings)

    assert not (tmp_path / "outside.json").exists()


def test_homepage_is_checked_after_activation_and_failure_rolls_back(monkeypatch, request_data):
    database = {"active": False}

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, error_type, _error, _traceback):
            if error_type is None:
                database["active"] = self.pending

        def execute(self, query, _values):
            self.pending = query.startswith("UPDATE sites SET domain_active=1")
            return self

        def fetchone(self):
            return (request_data["site_id"],)

    monkeypatch.setitem(sys.modules, "psycopg", SimpleNamespace(connect=lambda _url: Connection(), Error=Exception))
    settings = {"database_url": "postgresql://test"}
    observed = []

    def working_homepage(url):
        observed.append((url, database["active"]))
        return 200

    activate_published_domain(request_data, settings, fetch=working_homepage)
    assert observed == [("https://www.kopi.example/", True)]

    with pytest.raises(ProvisionError, match="rolled back"):
        activate_published_domain(request_data, settings, fetch=lambda _url: 503)
    assert database["active"] is False
