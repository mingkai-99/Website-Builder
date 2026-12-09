import sqlite3
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient

from app import create_app
from cloudflare_projects import CloudflareProjectStore
from hosting import CloudflarePagesHosting, external_providers_from_env
from test_app import login, wait_for_publish


def test_cloudflare_account_does_not_require_manual_client_mappings(monkeypatch):
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'account')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'secret')
    monkeypatch.delenv('CLOUDFLARE_PROJECTS_JSON', raising=False)
    assert isinstance(external_providers_from_env()['cloudflare'], CloudflarePagesHosting)


def response(status, result=None, success=None):
    return httpx.Response(status, json={'success': status == 200 if success is None else success, 'result': result})


@pytest.mark.parametrize('exists', [False, True])
def test_provider_creates_missing_project_and_recovers_existing_reservation(monkeypatch, exists):
    calls = []
    project = {'name': 'pagearc-cloud-abc123', 'subdomain': 'actual-destination.pages.dev'}

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return response(200, project) if exists or method == 'POST' else response(404)

    monkeypatch.setattr('hosting.httpx.request', request)
    provider = CloudflarePagesHosting('account', 'secret', {})
    assert provider.ensure_project(project['name']) == project['subdomain']
    assert calls[0][1].endswith('/accounts/account/pages/projects/pagearc-cloud-abc123')
    assert [call[0] for call in calls] == (['GET'] if exists else ['GET', 'POST'])
    assert calls[0][2]['headers']['Authorization'] == 'Bearer secret'
    if not exists:
        assert calls[-1][2]['json'] == {'name': project['name'], 'production_branch': 'main'}


@pytest.mark.parametrize('conflict_status', [400, 409])
def test_provider_recovers_when_another_publisher_created_reserved_project(monkeypatch, conflict_status):
    project = {'name': 'pagearc-cloud-abc123', 'subdomain': 'actual-destination.pages.dev'}
    replies = iter([response(404), response(conflict_status), response(200, project)])
    monkeypatch.setattr('hosting.httpx.request', lambda *a, **k: next(replies))
    assert CloudflarePagesHosting('account', 'secret', {}).ensure_project(project['name']) == project['subdomain']


@pytest.mark.parametrize('status', [401, 403, 429, 500])
def test_provider_reports_cloudflare_setup_failure_without_credentials_in_error(monkeypatch, status):
    monkeypatch.setattr('hosting.httpx.request', lambda *a, **k: httpx.Response(status, text='secret'))
    with pytest.raises(ValueError, match='Cloudflare') as error:
        CloudflarePagesHosting('account', 'secret', {}).ensure_project('pagearc-cloud-abc123')
    assert 'secret' not in str(error.value)


@pytest.mark.parametrize('result', [None, {}, {'name': 'wrong', 'subdomain': 'wrong.pages.dev'},
                                        {'name': 'pagearc-cloud-abc123', 'subdomain': 'attacker.example.com'}])
def test_provider_rejects_invalid_project_response(monkeypatch, result):
    monkeypatch.setattr('hosting.httpx.request', lambda *a, **k: response(200, result))
    with pytest.raises(ValueError):
        CloudflarePagesHosting('account', 'secret', {}).ensure_project('pagearc-cloud-abc123')


@pytest.mark.parametrize('body', ['[]', 'null', '<html>secret</html>'])
def test_provider_handles_malformed_cloudflare_response(monkeypatch, body):
    monkeypatch.setattr('hosting.httpx.request', lambda *a, **k: httpx.Response(200, text=body))
    with pytest.raises(ValueError, match='Cloudflare') as error:
        CloudflarePagesHosting('account', 'secret', {}).ensure_project('pagearc-cloud-abc123')
    assert 'secret' not in str(error.value)


@pytest.fixture
def cloudflare(monkeypatch, tmp_path):
    monkeypatch.setenv('ADMIN_EMAIL', 'admin@example.com')
    monkeypatch.setenv('ADMIN_PASSWORD', 'AdminPass123!')
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'account')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'secret')
    monkeypatch.delenv('CLOUDFLARE_PROJECTS_JSON', raising=False)
    monkeypatch.delenv('SITEGENIE_LOCAL_DEMO', raising=False)
    monkeypatch.setenv('RELEASE_DIR', str(tmp_path / 'releases'))
    monkeypatch.setattr('hosting.shutil.which', lambda _: 'wrangler')
    state = {'projects': {}, 'api': [], 'uploads': [], 'deny': False, 'fail_upload': False, 'timeout_create': False}

    def request(method, url, **kwargs):
        state['api'].append((method, url, kwargs))
        if state['deny']:
            return response(403)
        if url.endswith('/domains') or '/domains/' in url:
            if state.get('fail_domain'):
                return response(403)
            return response(200, {'status': 'active'})
        if method == 'GET':
            project = state['projects'].get(url.rsplit('/', 1)[-1])
            return response(200, project) if project else response(404)
        name = kwargs['json']['name']
        project = {'name': name, 'subdomain': name + '-actual.pages.dev'}
        state['projects'][name] = project
        if state['timeout_create']:
            state['timeout_create'] = False
            raise httpx.ReadTimeout('secret')
        return response(200, project)

    def upload(command, **kwargs):
        state['uploads'].append(command)
        return type('Result', (), {'returncode': int(state['fail_upload']), 'stderr': 'secret upload failure', 'stdout': ''})()

    monkeypatch.setattr('hosting.httpx.request', request)
    monkeypatch.setattr('hosting.subprocess.run', upload)
    return state


def new_client(c, slug='cloud', plan='basic'):
    assert login(c, 'admin@example.com', 'AdminPass123!').status_code == 200
    created = c.post('/api/admin/clients', json={'name': slug, 'slug': slug, 'email': slug + '@example.com',
        'password': 'OwnerPass123!', 'plan': plan, 'hosting_provider': 'cloudflare'})
    assert created.status_code == 201
    c.post('/api/logout')
    assert login(c, slug + '@example.com', 'OwnerPass123!').status_code == 200
    progress = {key: True for key in c.get('/api/client/site').json()['template_progress']}
    assert c.put('/api/client/site', json={'template_progress': progress, 'info_saved': True}).status_code == 200
    return created.json()['id']


@pytest.mark.parametrize('plan', ['basic', 'premium'])
def test_first_publish_creates_project_and_reuses_assignment_after_restart(cloudflare, tmp_path, plan):
    db, uploads = tmp_path / 'site.db', tmp_path / 'uploads'
    with TestClient(create_app(db, uploads)) as c:
        site_id = new_client(c, plan=plan)
        assert c.get('/api/client/publish-status').json()['hosting_url'] == ''
        assert c.get('/api/client/domain').status_code == 200
        assert c.get('/builder').status_code == 200
        assert not cloudflare['api']
        assert c.post('/api/client/publish').status_code == 200
        status = wait_for_publish(c)
        assert status['state'] == 'live', status
        assert len(cloudflare['projects']) == 1
        project = next(iter(cloudflare['projects'].values()))
        assert status['hosting_url'] == 'https://' + project['subdomain']
        assert c.get('/api/client/domain').json()['target'] == project['subdomain']
        assert not any('/domains' in url for _, url, _ in cloudflare['api'])
        assert cloudflare['uploads'][0][-3:] == [project['name'], '--branch', 'main']
        with sqlite3.connect(db) as connection:
            assigned = connection.execute('SELECT project_name, subdomain FROM cloudflare_projects WHERE site_id=?', (site_id,)).fetchone()
        assert assigned == (project['name'], project['subdomain'])
    api_count = len(cloudflare['api'])
    with TestClient(create_app(db, uploads)) as c:
        login(c, 'cloud@example.com', 'OwnerPass123!')
        assert c.get('/api/client/publish-status').json()['hosting_url'] == status['hosting_url']
        assert c.post('/api/client/publish').status_code == 200
        assert wait_for_publish(c)['state'] == 'live'
        assert len(cloudflare['api']) == api_count
        assert len(cloudflare['uploads']) == 2


def test_different_clients_get_separate_projects(cloudflare, tmp_path):
    with TestClient(create_app(tmp_path / 'site.db', tmp_path / 'uploads')) as c:
        for slug in ('cloud', 'other'):
            c.post('/api/logout')
            new_client(c, slug)
            c.post('/api/client/publish')
            assert wait_for_publish(c)['state'] == 'live'
        assert len(cloudflare['projects']) == 2
        assert len({command[-3] for command in cloudflare['uploads']}) == 2


@pytest.mark.parametrize('failure', ['deny', 'fail_upload', 'timeout_create'])
def test_failed_first_publish_retains_reservation_for_retry(cloudflare, tmp_path, failure):
    db, uploads = tmp_path / 'site.db', tmp_path / 'uploads'
    with TestClient(create_app(db, uploads)) as c:
        new_client(c)
        cloudflare[failure] = True
        c.post('/api/client/publish')
        status = wait_for_publish(c)
        assert status['state'] == 'failed'
        assert 'secret' not in status['error']
        if failure != 'fail_upload':
            assert not cloudflare['uploads']
        with sqlite3.connect(db) as con:
            reserved = con.execute('SELECT project_name FROM cloudflare_projects').fetchone()[0]
    cloudflare[failure] = False
    with TestClient(create_app(db, uploads)) as c:
        login(c, 'cloud@example.com', 'OwnerPass123!')
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'live'
        assert list(cloudflare['projects']) == [reserved]
        assert cloudflare['uploads'][-1][-3] == reserved


def test_missing_wrangler_does_not_create_project(cloudflare, monkeypatch, tmp_path):
    monkeypatch.setattr('hosting.shutil.which', lambda _: None)
    with TestClient(create_app(tmp_path / 'site.db', tmp_path / 'uploads')) as c:
        new_client(c)
        c.post('/api/client/publish')
        status = wait_for_publish(c)
        assert status['state'] == 'failed'
        assert 'Wrangler' in status['error']
        assert not cloudflare['api']


def test_unpublish_does_not_provision_a_project(cloudflare, tmp_path):
    with TestClient(create_app(tmp_path / 'site.db', tmp_path / 'uploads')) as c:
        new_client(c)
        c.post('/api/client/unpublish')
        assert not cloudflare['api']
        assert not cloudflare['uploads']


def test_changed_cloudflare_account_gets_a_separate_assignment(cloudflare, monkeypatch, tmp_path):
    db, uploads = tmp_path / 'site.db', tmp_path / 'uploads'
    with TestClient(create_app(db, uploads)) as c:
        new_client(c)
        c.post('/api/client/publish')
        first = wait_for_publish(c)
        assert first['state'] == 'live'
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'other-account')
    with TestClient(create_app(db, uploads)) as c:
        login(c, 'cloud@example.com', 'OwnerPass123!')
        assert c.get('/api/client/publish-status').json()['hosting_url'] == ''
        c.post('/api/client/publish')
        second = wait_for_publish(c)
        assert second['state'] == 'live'
        assert second['hosting_url'] != first['hosting_url']
    with sqlite3.connect(db) as con:
        assert con.execute('SELECT count(*) FROM cloudflare_projects').fetchone()[0] == 2


def test_publish_automatically_connects_custom_domain_and_reuses_connection(cloudflare, tmp_path):
    with TestClient(create_app(tmp_path / 'site.db', tmp_path / 'uploads')) as c:
        site_id = new_client(c)
        assert c.put('/api/client/site', json={'custom_domain': 'www.example.com'}).status_code == 200
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'live'
        project = next(iter(cloudflare['projects']))
        setup = c.get('/api/client/domain').json()
        assert setup['connection']['state'] == 'connected'
        assert setup['record']['target'] == setup['target']
        assert any(method == 'POST' and url.endswith('/projects/' + project + '/domains') for method, url, _ in cloudflare['api'])
        count = sum(method == 'POST' and url.endswith('/domains') for method, url, _ in cloudflare['api'])
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'live'
        assert sum(method == 'POST' and url.endswith('/domains') for method, url, _ in cloudflare['api']) == count
        c.post('/api/logout')
        login(c, 'admin@example.com', 'AdminPass123!')
        result = c.post(f'/api/admin/clients/{site_id}/domain/activate')
        assert result.status_code == 202, result.text
        assert any(url.endswith('/projects/' + project + '/domains') for _, url, _ in cloudflare['api'])


def test_domain_connection_failure_is_retryable_without_admin(cloudflare, tmp_path):
    with TestClient(create_app(tmp_path / 'site.db', tmp_path / 'uploads')) as c:
        new_client(c)
        c.put('/api/client/site', json={'custom_domain': 'www.example.com'})
        cloudflare['fail_domain'] = True
        c.post('/api/client/publish')
        status = wait_for_publish(c)
        assert status['state'] == 'failed'
        assert status['step'] == 'connecting'
        assert c.get('/api/client/domain').json()['connection']['state'] == 'failed'
        assert len(cloudflare['uploads']) == 1
        cloudflare['fail_domain'] = False
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'live'
        assert c.get('/api/client/domain').json()['connection']['state'] == 'connected'


def test_failed_upload_never_connects_domain(cloudflare, tmp_path):
    with TestClient(create_app(tmp_path / 'site.db', tmp_path / 'uploads')) as c:
        new_client(c)
        c.put('/api/client/site', json={'custom_domain': 'www.example.com'})
        cloudflare['fail_upload'] = True
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'failed'
        assert not any('/domains' in url for _, url, _ in cloudflare['api'])


def test_address_changed_during_upload_is_not_connected(cloudflare, tmp_path, monkeypatch):
    db = tmp_path / 'site.db'
    with TestClient(create_app(db, tmp_path / 'uploads')) as c:
        site_id = new_client(c)
        c.put('/api/client/site', json={'custom_domain': 'www.example.com'})

        def upload(*args, **kwargs):
            with sqlite3.connect(db) as con:
                content = json.loads(con.execute('SELECT content FROM sites WHERE id=?', (site_id,)).fetchone()[0])
                content['custom_domain'] = 'changed.example.com'
                con.execute('UPDATE sites SET content=? WHERE id=?', (json.dumps(content), site_id))
            return type('Result', (), {'returncode': 0, 'stderr': '', 'stdout': ''})()

        monkeypatch.setattr('hosting.subprocess.run', upload)
        c.post('/api/client/publish')
        assert wait_for_publish(c)['state'] == 'live'
        assert not any('/domains' in url for _, url, _ in cloudflare['api'])
        setup = c.get('/api/client/domain').json()
        assert setup['domain'] == 'changed.example.com'
        assert setup['connection']['state'] == 'not_started'


def test_separate_sqlite_publishers_reuse_the_same_atomic_reservation(cloudflare, tmp_path):
    db = tmp_path / 'site.db'
    with TestClient(create_app(db, tmp_path / 'uploads')) as c:
        site_id = new_client(c)

    def connect():
        connection = sqlite3.connect(db)
        connection.row_factory = sqlite3.Row
        return connection

    barrier = Barrier(2)

    class RacingStore(CloudflareProjectStore):
        checked = False

        def assignment(self, *args):
            result = super().assignment(*args)
            if not self.checked:
                self.checked = True
                barrier.wait(timeout=5)
            return result

    provider = CloudflarePagesHosting('account', 'secret', {})

    def provision(_):
        return RacingStore(connect).ensure({'id': site_id, 'slug': 'cloud'}, provider).preview_url('cloud')

    with ThreadPoolExecutor(max_workers=2) as pool:
        destinations = list(pool.map(provision, range(2)))
    assert destinations[0] == destinations[1]
    with connect() as con:
        assert con.execute('SELECT count(*) FROM cloudflare_projects').fetchone()[0] == 1
