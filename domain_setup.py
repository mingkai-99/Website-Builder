"""Validation and public DNS lookups for explicit domain setup actions."""

import re
from urllib.parse import urlsplit

import httpx

DOMAIN_RE = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def normalize_domain(value):
    if not isinstance(value, str):
        raise ValueError("Enter a website address such as https://testing.yourbusiness.com")
    value = value.strip().lower()
    if not value:
        return ""
    parsed = urlsplit(value if "://" in value else "https://" + value)
    if (parsed.scheme not in ("http", "https") or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or not parsed.hostname or parsed.netloc != parsed.hostname
            or not DOMAIN_RE.fullmatch(parsed.hostname)):
        raise ValueError("Enter only your domain or HTTPS address, without a path, port or login details")
    return parsed.hostname


def dns_answers(domain, record_type):
    # A fixed resolver avoids making HTTP requests to user-selected hosts.
    response = httpx.get("https://cloudflare-dns.com/dns-query",
                         params={"name": domain, "type": record_type},
                         headers={"accept": "application/dns-json"}, timeout=10)
    response.raise_for_status()
    data = response.json()
    if data.get("Status") not in (0, 3):
        raise ValueError("The DNS resolver could not check this address. Try again.")
    return data


def dns_record(domain, target, cloudflare=False):
    record = {"type": "CNAME" if cloudflare else "A", "name": domain,
              "host": domain, "target": target, "ttl": 300, "apex": None,
              "note": "Use the full hostname if your DNS provider accepts it. For a bare domain, Cloudflare Pages requires Cloudflare nameservers in the same account as the Pages project." if cloudflare else "Use @ for the root domain, or the subdomain label relative to your DNS zone."}
    if not domain or not target:
        return record
    try:
        data = dns_answers(domain, "SOA")
        soa = next((a for a in data.get("Answer", []) + data.get("Authority", []) if a.get("type") == 6), None)
        if soa:
            zone = soa["name"].lower().rstrip(".")
            if domain == zone or domain.endswith("." + zone):
                record["apex"] = domain == zone
                record["host"] = "@" if domain == zone else domain[:-(len(zone) + 1)]
                if cloudflare and domain == zone:
                    record["type"] = "Cloudflare DNS setup"
                    record["note"] = "Add this domain to the same Cloudflare account as the Pages project, preserve existing DNS records, and update its nameservers at the registrar. Cloudflare creates the Pages record after domain connection."
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        record["note"] += " DNS zone detection is unavailable; confirm the Host/Name with your domain provider."
    return record


def cname_matches(domain, target):
    current = domain
    seen = set()
    for _ in range(8):
        if current in seen:
            return False
        seen.add(current)
        data = dns_answers(current, "CNAME")
        answers = data.get("Answer", [])
        match = next((a for a in answers if a.get("type") == 5 and a.get("name", "").lower().rstrip(".") == current), None)
        if not match:
            return False
        current = match.get("data", "").lower().rstrip(".")
        if current == target.lower().rstrip("."):
            return True
    return False
