"""Provision customer hostnames from SiteGenie's unprivileged request queue."""

import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.request import urlopen


DOMAIN_RE = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MANAGED_MARKER = "# Managed by SiteGenie customer domain provisioner"


class ProvisionError(Exception):
    pass


def run_command(args):
    try:
        result = subprocess.run(args, check=True, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise ProvisionError(f"Command failed: {args[0]}") from error
    return result.stdout + result.stderr


def resolve_ipv4(domain):
    try:
        return {entry[4][0] for entry in socket.getaddrinfo(domain, None, family=socket.AF_INET)}
    except OSError as error:
        raise ProvisionError("DNS A record could not be resolved yet") from error


def resolve_ipv6(domain):
    try:
        return {entry[4][0] for entry in socket.getaddrinfo(domain, None, family=socket.AF_INET6)}
    except OSError:
        return set()


def fetch_status(url):
    try:
        with urlopen(url, timeout=15) as response:
            return response.status
    except OSError as error:
        raise ProvisionError("HTTPS test could not reach the published website") from error


def validate_request(data):
    if not isinstance(data, dict) or not isinstance(data.get("site_id"), int) or data["site_id"] < 1:
        raise ProvisionError("Invalid activation request")
    if not isinstance(data.get("request_id"), str) or not re.fullmatch(r"[a-f0-9]{32}", data["request_id"]):
        raise ProvisionError("Invalid activation request")
    if not isinstance(data.get("slug"), str) or not SLUG_RE.fullmatch(data["slug"]):
        raise ProvisionError("Invalid activation request")
    if not isinstance(data.get("domain"), str) or not DOMAIN_RE.fullmatch(data["domain"]):
        raise ProvisionError("Invalid domain")


def nginx_host_conflict(domain, dump, owned_file):
    current_file = ""
    for line in dump.splitlines():
        if line.startswith("# configuration file "):
            current_file = line.removeprefix("# configuration file ").rstrip(":")
        match = re.match(r"\s*server_name\s+([^;]+);", line)
        if not match or current_file == str(owned_file):
            continue
        for name in match.group(1).split():
            if name == domain or (name.startswith("*.") and domain.endswith(name[1:])) or (name.startswith(".") and (domain == name[1:] or domain.endswith(name))):
                return True
            if name.startswith("~"):
                pattern = name[2:] if name.startswith("~*") else name[1:]
                try:
                    if re.search(pattern, domain, re.IGNORECASE if name.startswith("~*") else 0):
                        return True
                except re.error:
                    return True
    return False


def write_config(path, content, run):
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    if previous is not None and not previous.startswith(MANAGED_MARKER):
        raise ProvisionError("This hostname already belongs to another Nginx site")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(content, encoding="utf-8")
        temporary.chmod(0o644)
        os.replace(temporary, path)
        try:
            run(["nginx", "-t"])
        except ProvisionError as error:
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(previous, encoding="utf-8")
            raise ProvisionError("Nginx configuration check failed; previous configuration restored") from error
        run(["systemctl", "reload", "nginx"])
    finally:
        temporary.unlink(missing_ok=True)


def http_site(domain, upstream, acme_root):
    return f"""{MANAGED_MARKER}
server {{
    listen 80;
    server_name {domain};
    location /.well-known/acme-challenge/ {{ root {acme_root}; }}
    location / {{
        proxy_pass {upstream};
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }}
}}
"""


def https_site(domain, upstream, acme_root, cert_root):
    certificate = cert_root / domain
    return f"""{MANAGED_MARKER}
server {{
    listen 80;
    server_name {domain};
    location /.well-known/acme-challenge/ {{ root {acme_root}; }}
    location / {{ return 301 https://$host$request_uri; }}
}}
server {{
    listen 443 ssl;
    server_name {domain};
    ssl_certificate {certificate / 'fullchain.pem'};
    ssl_certificate_key {certificate / 'privkey.pem'};
    client_max_body_size 25m;
    location / {{
        proxy_pass {upstream};
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }}
}}
"""


def provision_domain(data, settings, run=run_command, resolve=resolve_ipv4, fetch=fetch_status, progress=lambda _: None, resolve_aaaa=resolve_ipv6):
    validate_request(data)
    domain = data["domain"]
    try:
        expected_ip = str(ipaddress.IPv4Address(settings["public_ip"]))
    except (ipaddress.AddressValueError, KeyError) as error:
        raise ProvisionError("SiteGenie's public IPv4 is not configured") from error
    if not settings.get("cert_email") or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", settings["cert_email"]):
        raise ProvisionError("Certificate contact email is not configured")
    upstream = settings.get("upstream", "")
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{2,5}", upstream):
        raise ProvisionError("SiteGenie upstream is not configured")
    site_file = Path(settings["nginx_dir"]) / f"sitegenie-customer-{domain}.conf"
    progress({"state": "checking_dns", "message": "Checking the domain's A record"})
    addresses = set(resolve(domain))
    if addresses != {expected_ip}:
        raise ProvisionError(f"DNS A record must point only to {expected_ip}; found {', '.join(sorted(addresses)) or 'none'}")
    if set(resolve_aaaa(domain)):
        raise ProvisionError("An AAAA (IPv6) record still points elsewhere. Remove it or configure SiteGenie IPv6 before activation")
    if nginx_host_conflict(domain, run(["nginx", "-T"]), site_file):
        raise ProvisionError("This hostname already belongs to another Nginx site")
    acme_root = Path(settings["acme_root"])
    acme_root.mkdir(parents=True, exist_ok=True)
    progress({"state": "configuring_https", "message": "Setting up HTTPS certificate"})
    write_config(site_file, http_site(domain, upstream, acme_root), run)
    try:
        run(["certbot", "certonly", "--webroot", "--webroot-path", str(acme_root), "--cert-name", domain,
             "--keep-until-expiring", "-d", domain, "--non-interactive", "--agree-tos", "-m", settings["cert_email"],
             "--no-eff-email", "--deploy-hook", "systemctl reload nginx"])
    except ProvisionError as error:
        raise ProvisionError("HTTPS certificate setup failed; check DNS and the Certbot log, then retry") from error
    write_config(site_file, https_site(domain, upstream, acme_root, Path(settings["cert_root"])), run)
    progress({"state": "testing", "message": "Testing the published website over HTTPS"})
    if fetch(f"https://{domain}/s/{data['slug']}") != 200:
        raise ProvisionError("HTTPS did not serve the published website; check the site and retry")
    return {"state": "ready", "message": "HTTPS verified"}


def write_status(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(payload), encoding="utf-8")
        temporary.chmod(0o644)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def activate_published_domain(data, settings, fetch=fetch_status):
    import psycopg

    url = settings.get("database_url")
    if not url:
        raise ProvisionError("Database is not configured for domain activation")
    try:
        with psycopg.connect(url) as connection:
            result = connection.execute(
                "UPDATE sites SET domain_active=1 WHERE id=%s AND slug=%s AND published=1 AND custom_domain=%s AND plan='premium' RETURNING id",
                (data["site_id"], data["slug"], data["domain"]),
            ).fetchone()
            if not result:
                raise ProvisionError("The published domain changed during setup. Start again for the new domain")
    except psycopg.Error as error:
        raise ProvisionError("Could not activate the verified domain in the database") from error
    try:
        if fetch(f"https://{data['domain']}/") == 200:
            return
    except ProvisionError:
        pass
    try:
        with psycopg.connect(url) as connection:
            connection.execute(
                "UPDATE sites SET domain_active=0 WHERE id=%s AND slug=%s AND custom_domain=%s",
                (data["site_id"], data["slug"], data["domain"]),
            )
    except psycopg.Error as error:
        raise ProvisionError("The domain homepage check failed and activation could not be rolled back; contact the server administrator") from error
    raise ProvisionError("The domain homepage did not respond over HTTPS; activation was rolled back")


def process_request_file(path, directory, settings, provision=provision_domain, activate=activate_published_domain):
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_request(data)
    if path.name != f"{data.get('request_id')}.json":
        raise ProvisionError("Invalid activation request filename")
    status_path = directory / "status" / f"{data.get('site_id')}.json"

    def progress(update):
        write_status(status_path, {**data, **update})

    try:
        provision(data, settings, progress=progress)
        activate(data, settings)
        result = {"state": "active", "message": "HTTPS verified and domain activated"}
    except ProvisionError as error:
        result = {"state": "failed", "message": str(error)}
    write_status(status_path, {**data, **result})
    path.unlink(missing_ok=True)
    return result


def main():
    import fcntl

    directory = Path(os.environ["SITEGENIE_DOMAIN_ACTIVATION_DIR"])
    settings = {
        "public_ip": os.environ["SITEGENIE_PUBLIC_IPV4"],
        "database_url": os.environ["DATABASE_URL"],
        "cert_email": os.environ["SITEGENIE_CERT_EMAIL"],
        "upstream": os.environ["SITEGENIE_UPSTREAM"],
        "nginx_dir": Path(os.environ.get("SITEGENIE_NGINX_DIR", "/etc/nginx/sites-enabled")),
        "acme_root": Path(os.environ["SITEGENIE_ACME_ROOT"]),
        "cert_root": Path(os.environ.get("SITEGENIE_CERT_ROOT", "/etc/letsencrypt/live")),
    }
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".worker.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        requests = directory / "requests"
        processing = directory / "processing"
        processing.mkdir(parents=True, exist_ok=True)
        for path in sorted((*processing.glob("*.json"), *requests.glob("*.json"))):
            try:
                claimed = processing / path.name
                if path.parent == requests:
                    os.replace(path, claimed)
                result = process_request_file(claimed, directory, settings)
                print(f"{path.name}: {result['state']} - {result['message']}")
            except FileNotFoundError:
                continue
            except (OSError, ValueError, ProvisionError) as error:
                print(f"{path.name}: worker error - {error}", file=sys.stderr)


if __name__ == "__main__":
    main()
