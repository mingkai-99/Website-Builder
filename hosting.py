"""Pluggable hosting targets for generated static websites."""

import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from copy import copy
from dataclasses import dataclass
from pathlib import Path

import httpx

SITE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
PAGES_PROJECT_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
PAGES_SUBDOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.pages\.dev$")
HOSTNAME_RE = re.compile(r"^(?=.{4,253}$)[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")
UNAVAILABLE_PAGE = ("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><title>Temporarily unavailable</title>"
                    "<main><h1>This website is temporarily unavailable</h1><p>Please check again soon.</p></main>")


@dataclass(frozen=True)
class DeployResult:
    ok: bool
    error: str = ""


class HostingProvider:
    """Interface every hosting target implements."""

    name = "base"
    label = "Hosting"
    # False when the provider has nothing to send (the site is served by SiteGenie itself).
    uploads = True

    def dns_target(self) -> str:
        """Hostname the customer's www CNAME should point at, or an empty string."""
        return os.getenv("SITEGENIE_CNAME_TARGET", "").strip().lower().rstrip(".")

    def preview_url(self, site_key: str) -> str:
        return ""

    def deploy(self, site_key: str, release_dir: Path) -> DeployResult:
        """Make release_dir the live version for site_key. The old version must stay live until this succeeds."""
        raise NotImplementedError

    def remove(self, site_key: str) -> DeployResult:
        """Take the site offline."""
        raise NotImplementedError


class SiteGenieHosting(HostingProvider):
    """Default: SiteGenie renders the published site itself, so there is nothing to upload."""

    name = "sitegenie"
    label = "WebCanvas"
    uploads = False

    def deploy(self, site_key: str, release_dir: Path) -> DeployResult:
        return DeployResult(True)

    def remove(self, site_key: str) -> DeployResult:
        return DeployResult(True)


class UnconfiguredHosting(HostingProvider):
    """Keep a selected external host from being mistaken for a live deployment."""

    def __init__(self, name: str, label: str):
        self.name = name
        self.label = label

    def dns_target(self) -> str:
        return ""

    def deploy(self, site_key: str, release_dir: Path) -> DeployResult:
        return DeployResult(False, f"{self.label} publishing is not configured yet")

    def remove(self, site_key: str) -> DeployResult:
        return DeployResult(False, f"{self.label} publishing is not configured yet")


class DemoHosting(HostingProvider):
    """Local flow demonstration: never contacts a hosting service."""

    name = "cloudflare"
    label = "Cloudflare (local demo)"

    def preview_url(self, site_key):
        return f"/s/{site_key}"

    def deploy(self, site_key, release_dir):
        return DeployResult((Path(release_dir) / "index.html").is_file(), "")

    def remove(self, site_key):
        return DeployResult(True)


class CloudflarePagesHosting(HostingProvider):
    """Provision a Cloudflare Pages Direct Upload destination and upload releases."""

    name = "cloudflare"
    label = "Cloudflare"

    def __init__(self, account_id: str, api_token: str, projects: dict[str, str], wrangler_bin: str = "wrangler"):
        self.account_id = account_id
        self.api_token = api_token
        self.projects = projects
        self.wrangler_bin = wrangler_bin
        self.project_urls = {}

    def for_project(self, site_key: str, project: str, subdomain: str):
        """Bind one site's saved destination without changing the shared provider."""
        provider = copy(self)
        provider.projects = {**self.projects, site_key: project}
        provider.project_urls = {**self.project_urls, site_key: 'https://' + subdomain}
        return provider

    def ensure_project(self, project: str) -> str:
        """Recover a reserved project or create it, returning its actual hostname."""
        if not PAGES_PROJECT_RE.fullmatch(project):
            raise ValueError('Invalid Cloudflare Pages project name')
        endpoint = f'https://api.cloudflare.com/client/v4/accounts/{self.account_id}/pages/projects'
        headers = {'Authorization': f'Bearer {self.api_token}'}
        try:
            response = httpx.request('GET', endpoint + '/' + project, headers=headers, timeout=30)
            if response.status_code == 404:
                response = httpx.request('POST', endpoint, headers=headers,
                                         json={'name': project, 'production_branch': 'main'}, timeout=30)
                if response.status_code in (400, 409):
                    # Another process may have created this durable reservation.
                    existing = httpx.request('GET', endpoint + '/' + project, headers=headers, timeout=30)
                    if existing.is_success:
                        response = existing
            if response.status_code in (401, 403):
                raise ValueError('Cloudflare project setup was denied. Ask your admin to check the account and Pages Edit permission.')
            if response.status_code == 429:
                raise ValueError('Cloudflare project setup is rate limited. Try uploading again later.')
            if not response.is_success:
                raise ValueError(f'Cloudflare could not set up the website project (HTTP {response.status_code}). Ask your admin to check account limits and retry.')
            try:
                payload = response.json()
            except ValueError:
                raise ValueError('Cloudflare returned an invalid website project. Try uploading again or contact your admin.') from None
            result = payload.get('result') if isinstance(payload, dict) else None
            if (not isinstance(payload, dict) or not payload.get('success') or not isinstance(result, dict) or result.get('name') != project
                    or not isinstance(result.get('subdomain'), str) or not PAGES_SUBDOMAIN_RE.fullmatch(result['subdomain'])):
                raise ValueError('Cloudflare returned an invalid website project. Try uploading again or contact your admin.')
            return result['subdomain']
        except httpx.HTTPError:
            raise ValueError('Cloudflare project setup could not be reached. Try uploading again; the same project will be reused.') from None

    def _project(self, site_key: str) -> str:
        if not SITE_KEY_RE.fullmatch(site_key):
            raise ValueError("Invalid site name for hosting")
        project = self.projects.get(site_key, "")
        if not PAGES_PROJECT_RE.fullmatch(project):
            raise ValueError("No valid Cloudflare Pages project configured for this site")
        return project

    def dns_target(self) -> str:
        return ""  # The destination depends on the client, not the account.

    def preview_url(self, site_key: str) -> str:
        try:
            project = self._project(site_key)
            return self.project_urls.get(site_key, f"https://{project}.pages.dev")
        except ValueError:
            return ""

    def deploy(self, site_key: str, release_dir: Path) -> DeployResult:
        try:
            project = self._project(site_key)
            release_dir = Path(release_dir).resolve()
            if not (release_dir / "index.html").is_file():
                return DeployResult(False, "The generated website package is missing index.html")
            executable = shutil.which(self.wrangler_bin)
            if not executable:
                return DeployResult(False, "Wrangler is not installed on the publishing server")
            environment = {**os.environ, "CLOUDFLARE_ACCOUNT_ID": self.account_id, "CLOUDFLARE_API_TOKEN": self.api_token}
            result = subprocess.run([executable, "pages", "deploy", str(release_dir), "--project-name", project, "--branch", "main"],
                                    cwd=release_dir, env=environment, capture_output=True, text=True, timeout=300, check=False)
            if result.returncode:
                message = (result.stderr or result.stdout or "Cloudflare deployment failed").replace(self.api_token, "[redacted]")
                return DeployResult(False, message.strip()[-300:])
            return DeployResult(True)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            return DeployResult(False, str(error).replace(self.api_token, "[redacted]")[:300])

    def remove(self, site_key: str) -> DeployResult:
        with tempfile.TemporaryDirectory(prefix="sitegenie-offline-") as directory:
            (Path(directory) / "index.html").write_text(UNAVAILABLE_PAGE, encoding="utf-8")
            return self.deploy(site_key, Path(directory))

    def _domain_request(self, method: str, site_key: str, domain: str):
        project = self._project(site_key)
        if not HOSTNAME_RE.fullmatch(domain):
            raise ValueError("Invalid custom domain")
        endpoint = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/pages/projects/{project}/domains"
        if method == "GET":
            endpoint += f"/{domain}"
        response = httpx.request(method, endpoint, headers={"Authorization": f"Bearer {self.api_token}"},
                                 json={"name": domain} if method == "POST" else None, timeout=15)
        return response

    def attach_domain(self, site_key: str, domain: str) -> DeployResult:
        try:
            response = self._domain_request("POST", site_key, domain)
            if response.is_success and response.json().get("success"):
                return DeployResult(True)
            if response.status_code == 409 and self.domain_status(site_key, domain) in ("active", "pending", "initializing"):
                return DeployResult(True)
            return DeployResult(False, f"Cloudflare could not attach this domain (HTTP {response.status_code})")
        except (ValueError, httpx.HTTPError) as error:
            return DeployResult(False, str(error).replace(self.api_token, "[redacted]")[:300])

    def domain_status(self, site_key: str, domain: str) -> str:
        try:
            response = self._domain_request("GET", site_key, domain)
            if response.status_code == 404:
                return "not_started"
            if not response.is_success or not response.json().get("success"):
                return "failed"
            return response.json().get("result", {}).get("status", "failed")
        except (ValueError, httpx.HTTPError):
            return "failed"


def external_providers_from_env() -> dict[str, HostingProvider]:
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    api_token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    raw_projects = os.getenv("CLOUDFLARE_PROJECTS_JSON", "").strip() or '{}'
    if not (account_id and api_token):
        return {}
    try:
        projects = json.loads(raw_projects)
    except json.JSONDecodeError as error:
        raise RuntimeError("CLOUDFLARE_PROJECTS_JSON must be a JSON object") from error
    if not isinstance(projects, dict) or any(not isinstance(key, str) or not isinstance(value, str) for key, value in projects.items()):
        raise RuntimeError("CLOUDFLARE_PROJECTS_JSON must map site slugs to project names")
    return {"cloudflare": CloudflarePagesHosting(account_id, api_token, projects, os.getenv("WRANGLER_BIN", "wrangler"))}


class FolderHosting(HostingProvider):
    """Copy each release into a folder served by a web server (nginx root, a synced Hostinger folder, ...)."""

    name = "folder"
    label = "Web folder"

    def __init__(self, root: Path):
        self.root = Path(root)

    def _target(self, site_key: str) -> Path:
        if not SITE_KEY_RE.fullmatch(site_key):
            raise ValueError("Invalid site name for hosting")
        return self.root / site_key

    def deploy(self, site_key: str, release_dir: Path) -> DeployResult:
        try:
            target = self._target(site_key)
            self.root.mkdir(parents=True, exist_ok=True)
            staging = self.root / f".incoming-{site_key}-{secrets.token_hex(4)}"
            shutil.copytree(release_dir, staging)
            self._swap(staging, target)
            return DeployResult(True)
        except (OSError, ValueError) as error:
            return DeployResult(False, str(error)[:300])

    def remove(self, site_key: str) -> DeployResult:
        try:
            target = self._target(site_key)
            self.root.mkdir(parents=True, exist_ok=True)
            staging = self.root / f".incoming-{site_key}-{secrets.token_hex(4)}"
            staging.mkdir()
            (staging / "index.html").write_text(UNAVAILABLE_PAGE, encoding="utf-8")
            self._swap(staging, target)
            return DeployResult(True)
        except (OSError, ValueError) as error:
            return DeployResult(False, str(error)[:300])

    def _swap(self, staging: Path, target: Path) -> None:
        """Replace target with staging, keeping the old copy until the new one is in place."""
        previous = None
        try:
            if target.exists():
                previous = self.root / f".previous-{target.name}-{secrets.token_hex(4)}"
                target.rename(previous)
            staging.rename(target)
        except OSError:
            if previous is not None and not target.exists():
                previous.rename(target)
            shutil.rmtree(staging, ignore_errors=True)
            raise
        if previous is not None:
            shutil.rmtree(previous, ignore_errors=True)


def provider_from_env() -> HostingProvider:
    name = os.getenv("HOSTING_PROVIDER", "sitegenie").strip().lower() or "sitegenie"
    if name == "sitegenie":
        return SiteGenieHosting()
    if name == "folder":
        root = os.getenv("HOSTING_FOLDER", "").strip()
        if not root:
            raise RuntimeError("HOSTING_FOLDER is required when HOSTING_PROVIDER=folder")
        return FolderHosting(Path(root))
    raise RuntimeError(f"Unknown HOSTING_PROVIDER: {name}")
