import pytest

from test_app import client, login, make_client, wait_for_publish
from app import create_app
from fastapi.testclient import TestClient


def test_local_demo_completes_every_step_without_external_calls(monkeypatch, tmp_path):
    monkeypatch.setenv('SITEGENIE_LOCAL_DEMO', '1')
    monkeypatch.setenv('ADMIN_EMAIL', 'admin@example.com')
    monkeypatch.setenv('ADMIN_PASSWORD', 'AdminPass123!')
    def forbidden(*args, **kwargs):
        raise AssertionError('Local demo must never call Cloudflare, DNS or Wrangler')
    monkeypatch.setattr('httpx.get', forbidden)
    monkeypatch.setattr('httpx.request', forbidden)
    monkeypatch.setattr('hosting.subprocess.run', forbidden)
    with TestClient(create_app(tmp_path / 'demo.db', tmp_path / 'uploads')) as c:
        make_client(c)
        login(c, 'owner@kopi.test', 'OwnerPass123!')
        state = c.put('/api/client/domain', json={'domain': 'https://testing.domain.com'}).json()
        assert state['demo'] is True
        assert state['record']['type'] == 'CNAME'
        assert state['record']['host'] == 'testing'
        assert c.post('/api/client/domain/demo-connect').status_code == 409
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'live'
        assert c.post('/api/client/domain/demo-connect').json()['connection']['state'] == 'connected'
        assert c.post('/api/client/domain/check-https').status_code == 409
        assert c.post('/api/client/domain/check-dns').json()['dns']['state'] == 'verified'
        assert c.post('/api/client/domain/check-https').json()['https']['state'] == 'ready'
        assert c.get('/api/client/domain').json()['https']['state'] == 'ready'
        changed = c.put('/api/client/domain', json={'domain': 'https://other.domain.com'}).json()
        assert changed['dns']['state'] == changed['https']['state'] == 'not_started'


def test_simulated_admin_connection_unavailable_outside_demo(client):
    make_client(client)
    login(client, 'owner@kopi.test', 'OwnerPass123!')
    assert client.post('/api/client/domain/demo-connect').status_code == 404


def test_simulated_upload_cannot_be_treated_as_live_after_disabling_demo(monkeypatch, tmp_path):
    monkeypatch.setenv('ADMIN_EMAIL', 'admin@example.com')
    monkeypatch.setenv('ADMIN_PASSWORD', 'AdminPass123!')
    monkeypatch.setenv('SITEGENIE_LOCAL_DEMO', '1')
    db = tmp_path / 'demo.db'
    uploads = tmp_path / 'uploads'
    with TestClient(create_app(db, uploads)) as c:
        make_client(c)
        login(c, 'owner@kopi.test', 'OwnerPass123!')
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'live'
    monkeypatch.delenv('SITEGENIE_LOCAL_DEMO')
    with TestClient(create_app(db, uploads)) as c:
        login(c, 'owner@kopi.test', 'OwnerPass123!')
        assert c.get('/api/client/publish-status').json()['state'] != 'live'
        assert c.get('/api/client/domain').json()['upload_state'] != 'live'


def test_shared_saved_preview_serves_saved_media_before_publish(client, tmp_path):
    make_client(client)
    login(client, 'owner@kopi.test', 'OwnerPass123!')
    folder = tmp_path / 'uploads' / '1'
    folder.mkdir(exist_ok=True)
    name = 'a' * 32 + '.png'
    (folder / name).write_bytes(b'example saved image')
    other = 'b' * 32 + '.png'
    (folder / other).write_bytes(b'unsaved image')
    url = '/uploads/1/' + name
    assert client.put('/api/client/site', json={'hero_url': url}).status_code == 200
    client.post('/api/logout')
    assert client.get('/review/kopi').status_code == 200
    assert client.get(url).status_code == 200
    assert client.get('/uploads/1/' + other).status_code == 404


def test_saved_review_updates_without_publishing_or_changing_live_site(client):
    make_client(client)
    login(client, "owner@kopi.test", "OwnerPass123!")
    client.put('/api/client/site', json={'business_name': 'First saved version'})
    assert 'First saved version' in client.get('/review/kopi').text
    assert client.get('/s/kopi').status_code == 404
    client.post('/api/client/publish')
    assert wait_for_publish(client)['state'] == 'live'
    client.put('/api/client/site', json={'business_name': 'Second saved version'})
    assert 'Second saved version' in client.get('/review/kopi').text
    assert 'First saved version' in client.get('/s/kopi').text
    assert 'Second saved version' not in client.get('/s/kopi').text
    assert client.get('/review/kopi').headers['cache-control'] == 'no-store'


def test_address_saves_independently_and_normalizes_https(client):
    make_client(client)
    login(client, 'owner@kopi.test', 'OwnerPass123!')
    result = client.put('/api/client/domain', json={'domain': 'https://Testing.Domain.com/'})
    assert result.status_code == 200
    assert result.json()['domain'] == 'testing.domain.com'
    assert result.json()['connection']['state'] == 'not_started'
    assert client.get('/api/client/site').json()['custom_domain'] == 'testing.domain.com'
    assert client.get('/api/client/site').json()['published'] is False
    assert client.get('/api/client/domain').json()['domain'] == 'testing.domain.com'


@pytest.mark.parametrize('domain', ['https://user:pass@domain.com', 'https://domain.com/path', 'domain.com:443', 'https://127.0.0.1', 'domain.com?x=1', '*.domain.com'])
def test_address_rejects_non_hostname_values(client, domain):
    make_client(client)
    login(client, 'owner@kopi.test', 'OwnerPass123!')
    assert client.put('/api/client/domain', json={'domain': domain}).status_code == 400


def test_domain_checks_require_login(client):
    for path in ('/api/client/domain',):
        assert client.get(path).status_code == 403
    for action in ('check-dns', 'check-https'):
        assert client.post('/api/client/domain/' + action).status_code == 403


def test_domain_checks_do_not_publish_or_attach(client):
    make_client(client)
    login(client, 'owner@kopi.test', 'OwnerPass123!')
    client.put('/api/client/domain', json={'domain': 'testing.domain.com'})
    assert client.post('/api/client/domain/check-dns').status_code == 409
    assert client.post('/api/client/domain/check-https').status_code == 409
    assert client.get('/api/client/site').json()['published'] is False
