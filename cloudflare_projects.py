"""Durable client destinations for automatic Cloudflare Pages provisioning."""

import secrets
import shutil


def initialize_cloudflare_projects(con):
    con.execute('''CREATE TABLE IF NOT EXISTS cloudflare_projects (
        site_id INTEGER NOT NULL REFERENCES sites(id),
        account_id TEXT NOT NULL,
        project_name TEXT NOT NULL,
        subdomain TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (site_id, account_id),
        UNIQUE (account_id, project_name)
    )''')


class CloudflareProjectStore:
    def __init__(self, connect):
        self.connect = connect

    def assignment(self, site_id, account_id):
        with self.connect() as con:
            row = con.execute('SELECT project_name,subdomain FROM cloudflare_projects WHERE site_id=? AND account_id=?',
                              (site_id, account_id)).fetchone()
        return dict(row) if row else None

    def provider_for(self, site, provider):
        if site['slug'] in provider.projects:
            return provider  # Explicit legacy mappings remain authoritative.
        assigned = self.assignment(site['id'], provider.account_id)
        if assigned and assigned['subdomain']:
            return provider.for_project(site['slug'], assigned['project_name'], assigned['subdomain'])
        return provider

    def ensure(self, site, provider):
        """Called under the application's per-site deployment lock, only on publish."""
        if site['slug'] in provider.projects:
            return provider
        if not shutil.which(provider.wrangler_bin):
            raise ValueError('Wrangler is not installed on the publishing server')
        assigned = self.assignment(site['id'], provider.account_id)
        if not assigned:
            # Commit the reservation before an external request. A timeout or crash
            # can then recover the same destination rather than creating another.
            project = 'pagearc-' + site['slug'][:30].rstrip('-') + '-' + secrets.token_hex(8)
            with self.connect() as con:
                con.execute('INSERT INTO cloudflare_projects(site_id,account_id,project_name) VALUES(?,?,?) ON CONFLICT(site_id,account_id) DO NOTHING',
                            (site['id'], provider.account_id, project))
            assigned = self.assignment(site['id'], provider.account_id)
        if not assigned['subdomain']:
            subdomain = provider.ensure_project(assigned['project_name'])
            with self.connect() as con:
                con.execute('UPDATE cloudflare_projects SET subdomain=? WHERE site_id=? AND account_id=?',
                            (subdomain, site['id'], provider.account_id))
            assigned['subdomain'] = subdomain
        return provider.for_project(site['slug'], assigned['project_name'], assigned['subdomain'])
