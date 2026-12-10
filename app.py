import hashlib
from copy import deepcopy
import hmac
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import tempfile
import shutil
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
import psycopg
import httpx
from postgres_db import PostgresConnection, initialize_postgres, resolve_database_url


ROOT = Path(__file__).parent
from hosting import CloudflarePagesHosting, DemoHosting, DeployResult, UnconfiguredHosting, external_providers_from_env, provider_from_env
from cloudflare_projects import CloudflareProjectStore, initialize_cloudflare_projects
from site_export import export_site
from domain_setup import normalize_domain, dns_record, dns_answers, cname_matches
from template_packs import DEFAULT_TEMPLATE_KEY, FNB_DEFAULTS, TEMPLATE_STEPS, get_template_pack, public_template_list

TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
UPLOAD_URL_RE = re.compile(r"^/uploads/[1-9][0-9]*/[a-f0-9]{32}\.(?:png|jpg|jpeg|webp)$")
VIDEO_URL_RE = re.compile(r"^/uploads/[1-9][0-9]*/[a-f0-9]{32}\.(?:mp4|webm)$")
VIDEO_MAX_BYTES = 20_000_000
PICTURE_TINT_COLOR = "#ffffff"
SOCIAL_PLATFORMS = (
    ("facebook", "Facebook", "https://facebook.com/yourpage"),
    ("instagram", "Instagram", "https://instagram.com/yourprofile"),
    ("tiktok", "TikTok", "https://tiktok.com/@yourprofile"),
    ("x", "X (Twitter)", "https://x.com/yourprofile"),
    ("youtube", "YouTube", "https://youtube.com/@yourchannel"),
    ("threads", "Threads", "https://threads.net/@yourprofile"),
    ("linkedin", "LinkedIn", "https://linkedin.com/company/yourpage"),
    ("pinterest", "Pinterest", "https://pinterest.com/yourprofile"),
    ("snapchat", "Snapchat", "https://snapchat.com/add/yourprofile"),
    ("whatsapp", "WhatsApp", "https://wa.me/60123456789"),
    ("telegram", "Telegram", "https://t.me/yourprofile"),
)
SOCIAL_LABELS = {key: label for key, label, _ in SOCIAL_PLATFORMS}


def custom_palette(brand, background):
    def rgb(color):
        return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))

    def color(channels):
        return "#" + "".join(f"{round(channel):02x}" for channel in channels)

    def mix(first, second, amount):
        return tuple(a * (1 - amount) + b * amount for a, b in zip(first, second))

    def luminance(channels):
        values = [value / 255 for value in channels]
        values = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in values]
        return .2126 * values[0] + .7152 * values[1] + .0722 * values[2]

    def contrast(first, second):
        high, low = sorted((luminance(first), luminance(second)), reverse=True)
        return (high + .05) / (low + .05)

    bg, accent = rgb(background), rgb(brand)
    original_brand = accent
    dark_ink = (37, 35, 31)
    light = contrast(bg, dark_ink) >= contrast(bg, (255, 255, 255))
    ink = dark_ink if light and contrast(bg, dark_ink) >= 4.5 else (0, 0, 0) if light else (255, 255, 255)
    if contrast(accent, bg) < 4.5:
        target = (0, 0, 0) if light else (255, 255, 255)
        for step in range(1, 101):
            candidate = mix(accent, target, step / 100)
            if contrast(candidate, bg) >= 4.5:
                accent = candidate
                break
    hero = accent
    if contrast(hero, (255, 255, 255)) < 4.5:
        for step in range(1, 101):
            candidate = mix(accent, (0, 0, 0), step / 100)
            if contrast(candidate, (255, 255, 255)) >= 4.5:
                hero = candidate
                break
    return {
        "bg": background.lower(), "bg_rgb": ",".join(str(value) for value in bg), "accent": color(accent), "ink": color(ink),
        "muted": color(mix(bg, ink, .65 if light else .7)),
        "surface": color(mix(bg, (255, 255, 255) if light else ink, .45 if light else .07)),
        "card": color(mix(bg, ink, .06 if light else .12)),
        "border": color(mix(bg, ink, .16 if light else .25)),
        "dark": color(mix(hero, (0, 0, 0), .48)), "hero": color(hero),
        "hero_background": brand.lower(),
        "hero_ink": "#000000" if contrast(original_brand, (0, 0, 0)) >= contrast(original_brand, (255, 255, 255)) else "#ffffff",
        "hero_light": contrast(original_brand, (0, 0, 0)) >= contrast(original_brand, (255, 255, 255)),
        "accent_ink": "#ffffff" if contrast(accent, (255, 255, 255)) >= 4.5 else "#000000",
    }
DEFAULT_SITE = FNB_DEFAULTS

PROMOTION_FIELDS = ("title", "description", "image_url", "button_label", "button_url", "starts_on", "ends_on")


def legacy_promotion_items(promotion):
    if not isinstance(promotion, dict) or not promotion.get("title"):
        return []
    return [{"title": promotion["title"], "description": promotion.get("description", ""),
             "image_url": "", "button_label": "", "button_url": "", "starts_on": "", "ends_on": ""}]


def upgrade_promotions(stored):
    if "promotions" not in stored:
        stored["promotions"] = legacy_promotion_items(stored.get("promotion"))
    if "promotion_enabled" not in stored:
        stored["promotion_enabled"] = bool(stored["promotions"])
    return stored


def upgrade_career_poster(stored):
    if "career_poster_url" not in stored:
        stored["career_poster_url"] = next((job.get("image_url", "") for job in stored.get("careers", []) if isinstance(job, dict) and job.get("image_url")), "")
    return stored


def valid_social_url(value):
    if not isinstance(value, str) or not value or len(value) > 500 or any(char.isspace() or char in '<>"\'' for char in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme == "https" and bool(parsed.hostname and DOMAIN_RE.fullmatch(parsed.hostname)) and not parsed.username and not parsed.password
    except ValueError:
        return False


def validate_social_links(site, require_checked_url=False):
    links = site["social_links"]
    if not isinstance(links, dict) or set(links) - set(SOCIAL_LABELS):
        raise HTTPException(400, "Invalid social links")
    for entry in links.values():
        if not isinstance(entry, dict) or set(entry) != {"enabled", "url"} or not isinstance(entry["enabled"], bool) or not isinstance(entry["url"], str):
            raise HTTPException(400, "Invalid social link")
        if require_checked_url and entry["enabled"] and not entry["url"]:
            raise HTTPException(400, "Add a URL for each checked social platform")
        if entry["url"] and not valid_social_url(entry["url"]):
            raise HTTPException(400, "Enter a valid HTTPS social media URL")


def validate_promotions(site, site_id):
    if not isinstance(site["promotion_enabled"], bool) or site["promotion_style"] not in ("announcement", "banner", "cards"):
        raise HTTPException(400, "Invalid promotion settings")
    offers = site["promotions"]
    if not isinstance(offers, list) or len(offers) > 6:
        raise HTTPException(400, "Invalid promotions")
    for offer in offers:
        if not isinstance(offer, dict) or set(offer) - set(PROMOTION_FIELDS) or any(not isinstance(offer.get(key), str) for key in PROMOTION_FIELDS):
            raise HTTPException(400, "Invalid promotion")
        if len(offer["title"]) > 120 or len(offer["description"]) > 500 or len(offer["button_label"]) > 40 or len(offer["button_url"]) > 500:
            raise HTTPException(400, "Invalid promotion text")
        image_url = offer["image_url"]
        if image_url and (not UPLOAD_URL_RE.fullmatch(image_url) or not image_url.startswith(f"/uploads/{site_id}/")):
            raise HTTPException(400, "Invalid promotion image")
        button_url = offer["button_url"]
        if button_url and button_url not in ("#menu", "#locations", "#book", "#about", "#careers"):
            try:
                parsed = urlsplit(button_url)
            except ValueError:
                raise HTTPException(400, "Invalid promotion button URL")
            if parsed.scheme != "https" or not parsed.netloc or any(ord(char) < 33 or char in '<>"\'' for char in button_url):
                raise HTTPException(400, "Invalid promotion button URL")
        try:
            if any(value and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) for value in (offer["starts_on"], offer["ends_on"])):
                raise ValueError()
            start = date.fromisoformat(offer["starts_on"]) if offer["starts_on"] else None
            end = date.fromisoformat(offer["ends_on"]) if offer["ends_on"] else None
        except ValueError:
            raise HTTPException(400, "Invalid promotion date")
        if start and end and start > end:
            raise HTTPException(400, "Invalid promotion date range")


def promotion_date_label(offer):
    def display(value):
        day = date.fromisoformat(value)
        return f"{day.day} {day.strftime('%b %Y')}"

    start, end = offer["starts_on"], offer["ends_on"]
    if start and end:
        return f"{display(start)} \u2013 {display(end)}" if start != end else display(start)
    if start:
        return f"From {display(start)}"
    if end:
        return f"Until {display(end)}"
    return ""


def validate_careers(site, site_id):
    careers = site["careers"]
    if not isinstance(careers, list) or len(careers) > 30:
        raise HTTPException(400, "Invalid careers")
    for job in careers:
        if not isinstance(job, dict) or any(not isinstance(job.get(key), str) or len(job[key]) > 500 for key in ("title", "description", "contact")):
            raise HTTPException(400, "Invalid career")
        image_url = job.get("image_url", "")
        if not isinstance(image_url, str) or (image_url and (not UPLOAD_URL_RE.fullmatch(image_url) or not image_url.startswith(f"/uploads/{site_id}/"))):
            raise HTTPException(400, "Invalid career poster")


def validate_video_content(site, site_id):
    def valid_video_url(url):
        return isinstance(url, str) and (not url or (VIDEO_URL_RE.fullmatch(url) and url.startswith(f"/uploads/{site_id}/")))

    if site["hero_media"] not in ("photo", "video") or not valid_video_url(site["hero_video_url"]):
        raise HTTPException(400, "Invalid main video")
    if site["about_count"] not in ("one", "multiple"):
        raise HTTPException(400, "Invalid About sections")
    about = site["about"]
    if not isinstance(about, dict) or about.get("media", "photo") not in ("photo", "video") or not valid_video_url(about.get("video_url", "")):
        raise HTTPException(400, "Invalid About video")
    if about.get("image_position", "right") not in ("left", "right"):
        raise HTTPException(400, "Invalid About media position")
    sections = site["about_sections"]
    if not isinstance(sections, list) or len(sections) > 5:
        raise HTTPException(400, "Invalid About sections")
    for section in sections:
        if not isinstance(section, dict) or section.get("layout") not in ("split", "centered") or section.get("media") not in ("photo", "video"):
            raise HTTPException(400, "Invalid About section")
        if any(not isinstance(section.get(key), str) or len(section[key]) > 2000 for key in ("title", "description")):
            raise HTTPException(400, "Invalid About section")
        if section.get("image_position", "right") not in ("left", "right"):
            raise HTTPException(400, "Invalid About media position")
        image_url, video_url = section.get("image_url", ""), section.get("video_url", "")
        if not isinstance(image_url, str) or (image_url and (not UPLOAD_URL_RE.fullmatch(image_url) or not image_url.startswith(f"/uploads/{site_id}/"))):
            raise HTTPException(400, "Invalid About photo")
        if not valid_video_url(video_url):
            raise HTTPException(400, "Invalid About video")


class LoginIn(BaseModel):
    email: str
    password: str


class ClientIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str
    template: str = DEFAULT_TEMPLATE_KEY
    plan: str = "premium"
    hosting_provider: str = "sitegenie"
    email: str
    password: str = Field(min_length=10)


class ClientEditIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str
    password: str = ""
    plan: str = ""


class BookingIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str
    phone: str = Field(min_length=4, max_length=40)
    date: str
    time: str
    guests: int = Field(default=1, ge=1, le=30)
    service: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=500)


class BookingStatus(BaseModel):
    status: str


def hash_password(password):
    salt = secrets.token_bytes(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 250_000)
    return f"{salt.hex()}:{value.hex()}"


def check_password(password, stored):
    try:
        salt, digest = stored.split(":")
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 250_000)
        return hmac.compare_digest(actual, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


def create_app(db_path=None, upload_dir=None, database_url=None):
    local_demo = os.getenv("SITEGENIE_LOCAL_DEMO") == "1"
    database_url = database_url or (resolve_database_url() if db_path is None else None)
    db_path = Path(db_path or os.getenv("DB_PATH", ROOT / "data" / "site.db"))
    upload_dir = Path(upload_dir or os.getenv("UPLOAD_DIR", ROOT / "data" / "uploads"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    upload_dir.mkdir(parents=True, exist_ok=True)
    release_dir = Path(os.getenv("RELEASE_DIR", upload_dir.parent / "releases"))
    secret_path = db_path.parent / "session.key"
    if not secret_path.exists():
        secret_path.write_bytes(secrets.token_bytes(32))
    secret = secret_path.read_bytes()

    def connect():
        if database_url:
            return PostgresConnection(database_url)
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    with connect() as con:
        if database_url:
            initialize_postgres(con)
        else:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS sites (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE,
                published INTEGER NOT NULL DEFAULT 0, custom_domain TEXT UNIQUE,
                content TEXT NOT NULL, domain_active INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin','client')),
                site_id INTEGER REFERENCES sites(id)
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                expires_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY, site_id INTEGER NOT NULL REFERENCES sites(id),
                name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL,
                date TEXT NOT NULL, time TEXT NOT NULL, guests INTEGER NOT NULL,
                note TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS deploy_targets (
                site_id INTEGER PRIMARY KEY REFERENCES sites(id), host TEXT NOT NULL,
                ssh_user TEXT NOT NULL DEFAULT 'sitegenie', host_key TEXT NOT NULL DEFAULT '', configured_domain TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'untested', last_release TEXT NOT NULL DEFAULT '',
                last_error TEXT NOT NULL DEFAULT '', last_deployed_at TEXT
            );
            """)
            columns = {row["name"] for row in con.execute("PRAGMA table_info(sites)")}
            if "domain_active" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN domain_active INTEGER NOT NULL DEFAULT 0")
            if "template" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN template TEXT NOT NULL DEFAULT 'fnb'")
            if "plan" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN plan TEXT NOT NULL DEFAULT 'premium'")
            if "hosting_provider" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN hosting_provider TEXT NOT NULL DEFAULT 'sitegenie'")
            if "published_content" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN published_content TEXT")
                con.execute("UPDATE sites SET published_content=content WHERE published=1")
            deploy_columns = {row["name"] for row in con.execute("PRAGMA table_info(deploy_targets)")}
            if "configured_domain" not in deploy_columns:
                con.execute("ALTER TABLE deploy_targets ADD COLUMN configured_domain TEXT NOT NULL DEFAULT ''")
        initialize_cloudflare_projects(con)
        demo_mode = os.getenv("TABLEFRONT_DEMO_ACCOUNTS") == "1"
        admin_email = os.getenv("ADMIN_EMAIL", "admin@local.test").strip().lower()
        admin_password = os.getenv("ADMIN_PASSWORD")
        if not con.execute("SELECT id FROM users WHERE role='admin'").fetchone():
            if demo_mode:
                con.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'admin')",
                            ("admin@gmail.com", hash_password("Test@1234")))
            elif admin_password:
                con.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'admin')",
                            (admin_email, hash_password(admin_password)))
        if demo_mode and not con.execute("SELECT id FROM users WHERE role='client'").fetchone():
            site_id = con.execute("INSERT INTO sites(name,slug,content) VALUES(?,?,?) RETURNING id",
                                  ("Your Restaurant", "your-restaurant", json.dumps(DEFAULT_SITE))).fetchone()["id"]
            con.execute("INSERT INTO users(email,password_hash,role,site_id) VALUES(?,?,'client',?)",
                        ("client@gmail.com", hash_password("Test@1234"), site_id))

    app = FastAPI(title="webaas")
    app.state.hosting = provider_from_env()
    app.state.external_hosting = external_providers_from_env()
    cloudflare_projects = CloudflareProjectStore(connect)

    def hosting_for_site(site):
        if local_demo:
            return DemoHosting()
        choice = site["hosting_provider"]
        if choice == "sitegenie":
            return app.state.hosting
        provider = app.state.external_hosting.get(choice) or UnconfiguredHosting(choice, {"cloudflare": "Cloudflare", "hostinger": "Hostinger"}[choice])
        if isinstance(provider, CloudflarePagesHosting):
            return cloudflare_projects.provider_for(site, provider)
        return provider
    app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")

    def current_user(request):
        token = request.cookies.get("session")
        if not token:
            return None
        with connect() as con:
            row = con.execute("""SELECT u.id,u.email,u.role,u.site_id FROM sessions s
                JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>datetime('now')""",
                (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        return dict(row) if row else None

    def require(request, role):
        user = current_user(request)
        if not user or user["role"] != role:
            raise HTTPException(403, "Access denied")
        return user

    def get_site(site_id):
        with connect() as con:
            row = con.execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
        return dict(row) if row else None

    deploy_locks = {}
    deploy_locks_guard = threading.Lock()

    @contextmanager
    def deployment_lock(site_id):
        """Serialize site publish operations, including the remote release swap."""
        if database_url:
            with connect() as lock_con:
                lock_con.execute("SELECT pg_advisory_lock(?,?)", (83497, site_id))
                try:
                    yield
                finally:
                    lock_con.execute("SELECT pg_advisory_unlock(?,?)", (83497, site_id))
        else:
            with deploy_locks_guard:
                lock = deploy_locks.setdefault(site_id, threading.Lock())
            with lock:
                yield

    def template_steps_done(progress, plan):
        return all(progress.get(step) for step in TEMPLATE_STEPS if plan == "premium" or step not in ("promotion", "booking", "career"))

    def apply_completion_flags(content, stored, row, requested_info_saved=False):
        """template_complete and info_saved only ever move from False to True."""
        done = template_steps_done(complete_disabled_template_sections(content)["template_progress"], row["plan"])
        if "template_complete" in stored:
            content["template_complete"] = bool(stored["template_complete"]) or done
            content["info_saved"] = bool(stored.get("info_saved")) or (requested_info_saved is True and content["template_complete"])
        else:
            content["template_complete"] = done
            content["info_saved"] = bool(row["published"]) or (requested_info_saved is True and done)
        return content

    def complete_disabled_template_sections(content):
        progress = dict(content["template_progress"])
        for step in ("about", "promotion", "booking", "career"):
            if not content.get(f"{step}_enabled", False):
                progress[step] = True
        content["template_progress"] = progress
        return content

    def site_payload(row, live=False):
        stored = upgrade_career_poster(upgrade_promotions(json.loads(row["published_content"] if live and row["published_content"] else row["content"])))
        if "career_enabled" not in stored:
            stored["career_enabled"] = bool(stored.get("careers"))
        if "hero_layout" not in stored:
            stored["hero_layout"] = "full" if stored.get("hero_url") else "type"
        if "template_progress" not in stored:
            stored["template_progress"] = {step: True for step in TEMPLATE_STEPS}
            stored.setdefault("template_complete", True)
            stored.setdefault("info_saved", True)
        pack = get_template_pack(row["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY)
        payload = complete_disabled_template_sections({"id": row["id"], "name": stored.get("business_name") or row["name"], "slug": row["slug"], "plan": row["plan"], "template": pack["key"], "hosting_provider": row["hosting_provider"],
                "published": bool(row["published"]), "domain_active": bool(row["domain_active"] and stored.get("custom_domain", "") == (row["custom_domain"] or "")),
                **pack["defaults"], **stored, "menu_flip_effect": "page", "category_view": "tabs"})
        payload = apply_completion_flags(payload, stored, row)
        if local_demo:
            payload["hosting_provider"] = "cloudflare"
        return payload

    def uses_video(content):
        about = content.get("about") if isinstance(content.get("about"), dict) else {}
        sections = content.get("about_sections") if isinstance(content.get("about_sections"), list) else []
        return bool(content.get("hero_media") == "video" or content.get("hero_video_url") or about.get("media") == "video" or about.get("video_url")
                    or any(isinstance(item, dict) and (item.get("media") == "video" or item.get("video_url")) for item in sections))

    def validate_plan_content(row, content):
        if row["plan"] == "basic" and (content.get("about_count", "one") != "one" or content.get("about_sections")):
            raise HTTPException(403, "Several About sections require Premium")
        if row["plan"] == "basic" and uses_video(content):
            raise HTTPException(403, "Video requires Premium")
        if row["plan"] == "basic" and (content["theme"] == "custom" or content["promotion_enabled"]
                or content["promotions"] or (isinstance(content["promotion"], dict) and content["promotion"].get("title")) or content["booking_enabled"] or content["booking_notice_days"]
                or content["booking_whatsapp"] or content["career_enabled"] or content["careers"] or content["career_poster_url"]):
            raise HTTPException(403, "This setting requires Premium")

    def downgrade_to_basic(content):
        """Clear every Premium-only setting so a downgraded site still saves and publishes."""
        content["theme"] = "warm" if content.get("theme") == "custom" else content.get("theme", "warm")
        content["promotion_enabled"] = False
        content["promotions"] = []
        content["promotion"] = {"title": "", "description": ""}
        content["booking_enabled"] = False
        content["booking_notice_days"] = 0
        content["booking_whatsapp"] = ""
        content["career_enabled"] = False
        content["careers"] = []
        content["career_poster_url"] = ""
        content["hero_media"] = "photo"
        content["hero_video_url"] = ""
        about = content.get("about") if isinstance(content.get("about"), dict) else {}
        content["about"] = {**about, "media": "photo", "video_url": ""}
        content["about_count"] = "one"
        content["about_sections"] = []
        return content

    def validate_template_progress(progress):
        if (not isinstance(progress, dict) or set(progress) != set(TEMPLATE_STEPS)
                or any(type(value) is not bool for value in progress.values())):
            raise HTTPException(400, "Invalid template choices")

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        return TEMPLATES.TemplateResponse(request, "login.html")

    @app.post("/api/login")
    def login(data: LoginIn, response: Response):
        with connect() as con:
            row = con.execute("SELECT * FROM users WHERE email=?", (data.email.strip().lower(),)).fetchone()
            if not row or not check_password(data.password, row["password_hash"]):
                raise HTTPException(401, "Incorrect email or password")
            token = secrets.token_urlsafe(32)
            con.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,datetime('now','+7 days'))",
                        (hashlib.sha256(token.encode()).hexdigest(), row["id"]))
        response.set_cookie("session", token, httponly=True, samesite="strict", secure=os.getenv("COOKIE_SECURE") == "1", max_age=604800)
        return {"role": row["role"]}

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        token = request.cookies.get("session")
        if token:
            with connect() as con:
                con.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
        response.delete_cookie("session")
        return {"ok": True}

    @app.get("/admin", response_class=HTMLResponse)
    def admin_page(request: Request):
        require(request, "admin")
        return TEMPLATES.TemplateResponse(request, "admin.html")

    @app.get("/api/admin/clients")
    def list_clients(request: Request):
        require(request, "admin")
        with connect() as con:
            rows = con.execute(("SELECT s.id,s.name,s.slug,s.template,s.plan,s.hosting_provider,s.published,s.custom_domain,s.domain_active,u.email AS owner_email "
                "FROM sites s LEFT JOIN users u ON u.site_id=s.id AND u.role='client' ORDER BY s.id DESC")).fetchall()
        clients = [dict(row) for row in rows]
        for client in clients:
            client["release_built_at"] = release_built_at(latest_release(client["id"]))
            client["publish_state"] = read_publish_status(client["id"]).get("state", "idle")
            client["hosting_url"] = hosting_for_site(client).preview_url(client["slug"])
        return clients

    def activation_directory():
        configured = os.getenv("SITEGENIE_DOMAIN_ACTIVATION_DIR", "").strip()
        if not configured:
            raise HTTPException(503, "Domain automation is not configured on this server")
        return Path(configured)

    def activation_site(site_id):
        with connect() as con:
            row = con.execute("SELECT id,slug,plan,hosting_provider,published,custom_domain,domain_active FROM sites WHERE id=?", (site_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Restaurant not found")
        return dict(row)

    def activation_file(directory, site_id):
        return directory / "status" / f"{site_id}.json"

    def read_activation_status(directory, site_id):
        path = activation_file(directory, site_id)
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise HTTPException(503, "Could not read domain setup status")

    def write_activation_json(path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temp.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    @app.post("/api/admin/clients/{site_id}/domain/activate", status_code=202)
    def activate_domain(site_id: int, request: Request):
        require(request, "admin")
        site = activation_site(site_id)
        if local_demo:
            progress = domain_setup_state(site_id)
            if not progress["domain"] or progress["upload_state"] != "live" or progress["published_domain"] != progress["domain"]:
                raise HTTPException(409, "Save an address and finish the demo upload first.")
            progress["connection"] = {"state": "connected", "message": "Demo: admin connection completed. No hosting service was contacted.", "checked_at": now_text()}
            save_domain_setup(site_id, progress)
            return {"state": "queued", "domain": progress["domain"]}
        if site["hosting_provider"] == "cloudflare":
            if not site["published"] or not site["custom_domain"] or not DOMAIN_RE.fullmatch(site["custom_domain"]):
                raise HTTPException(409, "Save a valid custom domain and publish before activation")
            if read_publish_status(site_id).get("state") != "live":
                raise HTTPException(409, "Publish the website to Cloudflare before activating its domain")
            if json.loads(get_site(site_id)["content"]).get("custom_domain", "") != site["custom_domain"]:
                raise HTTPException(409, "The saved address changed. Publish it before connecting the domain.")
            hosting = hosting_for_site(site)
            if not isinstance(hosting, CloudflarePagesHosting):
                raise HTTPException(503, "Cloudflare publishing is not configured")
            result = hosting.attach_domain(site["slug"], site["custom_domain"])
            progress = domain_setup_state(site_id)
            progress["connection"] = {"state": "connected" if result.ok else "failed", "message": "Domain registered. The client can now add DNS and check HTTPS." if result.ok else result.error, "checked_at": now_text()}
            save_domain_setup(site_id, progress)
            if not result.ok:
                raise HTTPException(503, result.error)
            return {"state": "queued", "domain": site["custom_domain"]}
        if site["hosting_provider"] != "sitegenie":
            raise HTTPException(409, "Domain activation is not available for this host")
        directory = activation_directory()
        with connect() as con:
            if not database_url:
                con.execute("BEGIN IMMEDIATE")
            query = "SELECT id,slug,plan,hosting_provider,published,custom_domain,domain_active FROM sites WHERE id=?"
            row = con.execute(query + (" FOR UPDATE" if database_url else ""), (site_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Restaurant not found")
            site = dict(row)
            if site["hosting_provider"] != "sitegenie":
                raise HTTPException(409, "External hosting domain activation is not configured yet")
            if not site["published"] or not site["custom_domain"]:
                raise HTTPException(409, "The restaurant must save its domain and publish before activation")
            if not DOMAIN_RE.fullmatch(site["custom_domain"]):
                raise HTTPException(409, "The published domain is not valid for activation")
            try:
                ipaddress.IPv4Address(os.getenv("SITEGENIE_PUBLIC_IPV4", ""))
            except ipaddress.AddressValueError:
                raise HTTPException(503, "This server's public IPv4 is not configured")
            if site["domain_active"]:
                return {"state": "active", "domain": site["custom_domain"]}
            previous = read_activation_status(directory, site_id)
            if previous and previous.get("domain") == site["custom_domain"] and previous.get("slug") == site["slug"] and previous.get("state") in ("queued", "checking_dns", "configuring_https", "testing"):
                return {"state": previous["state"], "request_id": previous["request_id"], "domain": site["custom_domain"]}
            request_data = {"request_id": uuid.uuid4().hex, "site_id": site_id, "slug": site["slug"], "domain": site["custom_domain"]}
            status_path = activation_file(directory, site_id)
            try:
                write_activation_json(status_path, {**request_data, "state": "queued", "message": "Waiting for domain setup"})
                write_activation_json(directory / "requests" / f"{request_data['request_id']}.json", request_data)
            except OSError as error:
                try:
                    if previous is None:
                        status_path.unlink(missing_ok=True)
                    else:
                        write_activation_json(status_path, previous)
                except OSError:
                    pass
                raise HTTPException(503, "Could not queue domain setup on this server") from error
            return {"state": "queued", "request_id": request_data["request_id"], "domain": site["custom_domain"]}

    @app.get("/api/admin/clients/{site_id}/domain/status")
    def domain_activation_status(site_id: int, request: Request):
        require(request, "admin")
        site = activation_site(site_id)
        if local_demo:
            progress = domain_setup_state(site_id)
            return {"state": "active" if progress["https"]["state"] == "ready" else "checking_dns" if progress["connection"]["state"] == "connected" else "not_started", "domain": progress["domain"], "demo": True}
        if site["hosting_provider"] == "cloudflare":
            hosting = hosting_for_site(site)
            if not isinstance(hosting, CloudflarePagesHosting):
                raise HTTPException(503, "Cloudflare publishing is not configured")
            if not site["published"] or not site["custom_domain"]:
                return {"state": "not_started"}
            raw_state = hosting.domain_status(site["slug"], site["custom_domain"])
            state = {"active": "active", "initializing": "configuring_https", "pending": "checking_dns", "not_started": "not_started"}.get(raw_state, "failed")
            with connect() as con:
                con.execute("UPDATE sites SET domain_active=? WHERE id=? AND custom_domain=? AND published=1",
                            (int(state == "active"), site_id, site["custom_domain"]))
            return {"state": state, "domain": site["custom_domain"]}
        if site["hosting_provider"] != "sitegenie":
            return {"state": "not_started"}
        if site["domain_active"]:
            return {"state": "active", "domain": site["custom_domain"]}
        directory = activation_directory()
        status = read_activation_status(directory, site_id)
        if not status:
            return {"state": "not_started"}
        if not site["published"] or status.get("domain") != site["custom_domain"] or status.get("slug") != site["slug"]:
            return {"state": "stale", "message": "The published domain changed. Start setup again."}
        if status.get("state") == "active":
            return {"state": "stale", "message": "The domain is no longer active. Start setup again."}
        return {"state": status.get("state", "failed"), "message": status.get("message", "")}

    @app.get("/api/admin/templates")
    def list_templates(request: Request):
        require(request, "admin")
        return public_template_list()

    @app.post("/api/admin/clients", status_code=201)
    def create_client(data: ClientIn, request: Request):
        require(request, "admin")
        slug = data.slug.strip().lower()
        email = data.email.strip().lower()
        if not SLUG_RE.fullmatch(slug) or len(slug) > 60 or "@" not in email:
            raise HTTPException(400, "Invalid slug or email")
        pack = get_template_pack(data.template)
        if not pack:
            raise HTTPException(400, "Unknown template")
        if data.plan not in ("basic", "premium"):
            raise HTTPException(400, "Unknown plan")
        if data.hosting_provider not in ("sitegenie", "cloudflare", "hostinger"):
            raise HTTPException(400, "Unknown hosting provider")
        content = deepcopy(pack["defaults"])
        try:
            with connect() as con:
                site_id = con.execute("INSERT INTO sites(name,slug,template,plan,hosting_provider,content) VALUES(?,?,?,?,?,?) RETURNING id",
                                      (data.name.strip(), slug, pack["key"], data.plan, data.hosting_provider, json.dumps(content))).fetchone()["id"]
                con.execute("INSERT INTO users(email,password_hash,role,site_id) VALUES(?,?,'client',?)",
                            (email, hash_password(data.password), site_id))
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            raise HTTPException(400, "Slug or email already in use")
        return {"id": site_id, "name": data.name.strip(), "slug": slug, "email": email, "template": pack["key"], "plan": data.plan, "hosting_provider": data.hosting_provider}

    @app.patch("/api/admin/clients/{site_id}")
    def edit_client(site_id: int, data: ClientEditIn, request: Request):
        require(request, "admin")
        name = data.name.strip()
        email = data.email.strip().lower()
        password = data.password
        plan = data.plan.strip().lower()
        if len(name) < 2 or "@" not in email or any(char.isspace() for char in email):
            raise HTTPException(400, "Enter a restaurant name and valid owner email")
        if password and len(password) < 10:
            raise HTTPException(400, "New password must have at least 10 characters")
        if plan and plan not in ("basic", "premium"):
            raise HTTPException(400, "Unknown plan")
        try:
            with connect() as con:
                site = con.execute("SELECT id,plan,content FROM sites WHERE id=?", (site_id,)).fetchone()
                user = con.execute("SELECT id FROM users WHERE site_id=? AND role='client'", (site_id,)).fetchone()
                if not site or not user:
                    raise HTTPException(404, "Restaurant not found")
                con.execute("UPDATE sites SET name=? WHERE id=?", (name, site_id))
                if password:
                    con.execute("UPDATE users SET email=?,password_hash=? WHERE id=?", (email, hash_password(password), user["id"]))
                else:
                    con.execute("UPDATE users SET email=? WHERE id=?", (email, user["id"]))
                if plan and plan != site["plan"]:
                    if plan == "basic":
                        content = downgrade_to_basic(json.loads(site["content"]))
                        con.execute("UPDATE sites SET plan=?,content=? WHERE id=?", (plan, json.dumps(content), site_id))
                    else:
                        con.execute("UPDATE sites SET plan=? WHERE id=?", (plan, site_id))
        except (sqlite3.IntegrityError, psycopg.IntegrityError) as error:
            raise HTTPException(409, "Owner email already in use") from error
        return {"id": site_id, "name": name, "email": email, "plan": plan or site["plan"]}

    @app.get("/builder", response_class=HTMLResponse)
    def builder_page(request: Request):
        user = require(request, "client")
        pack = get_template_pack(get_site(user["site_id"])["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY)
        dns_ipv4 = os.getenv("SITEGENIE_PUBLIC_IPV4", "").strip()
        try:
            dns_ipv4 = str(ipaddress.IPv4Address(dns_ipv4))
        except ipaddress.AddressValueError:
            dns_ipv4 = ""
        site = get_site(user["site_id"])
        if site["hosting_provider"] != "sitegenie":
            dns_ipv4 = ""
        hosting = hosting_for_site(site)
        cname_target = hosting.dns_target()
        if site["hosting_provider"] == "cloudflare":
            cname_target = hosting.preview_url(site["slug"]).removeprefix("https://")
        if not DOMAIN_RE.fullmatch(cname_target):
            cname_target = ""
        response = TEMPLATES.TemplateResponse(request, pack["builder_template"], {"social_platforms": SOCIAL_PLATFORMS, "plan": site["plan"], "hosting_provider": "cloudflare" if local_demo else site["hosting_provider"], "local_demo": local_demo, "dns_ipv4": dns_ipv4, "cname_target": cname_target, "industry": pack})
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/client/site")
    def client_site(request: Request):
        user = require(request, "client")
        return site_payload(get_site(user["site_id"]))

    @app.post("/api/client/site/reset")
    def reset_site(request: Request):
        user = require(request, "client")
        row = get_site(user["site_id"])
        pack = get_template_pack(row["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY)
        with connect() as con:
            con.execute("UPDATE sites SET content=? WHERE id=?", (json.dumps(pack["defaults"]), user["site_id"]))
        return site_payload(get_site(user["site_id"]))

    @app.get("/api/client/site/defaults")
    def site_defaults(request: Request):
        """Blank template for the builder. Saves nothing."""
        user = require(request, "client")
        row = get_site(user["site_id"])
        pack = get_template_pack(row["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY)
        stored = json.loads(row["content"])
        payload = site_payload({**dict(row), "content": json.dumps(pack["defaults"]), "published_content": None})
        for flag in ("template_complete", "info_saved"):
            payload[flag] = bool(stored.get(flag, payload.get(flag)))
        return payload

    @app.put("/api/client/site")
    async def save_site(request: Request):
        user = require(request, "client")
        data = await request.json()
        if not isinstance(data, dict):
            raise HTTPException(400, "Invalid content")
        row = get_site(user["site_id"])
        stored = json.loads(row["content"])
        if "career_enabled" not in stored:
            stored["career_enabled"] = bool(stored.get("careers"))
        if "hero_layout" not in stored:
            stored["hero_layout"] = "full" if stored.get("hero_url") else "type"
        if "template_progress" not in stored:
            stored["template_progress"] = {step: True for step in TEMPLATE_STEPS}
            stored.setdefault("template_complete", True)
            stored.setdefault("info_saved", True)
        pack = get_template_pack(row["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY)
        content = {**pack["defaults"], **upgrade_career_poster(upgrade_promotions(stored)), "menu_flip_effect": "page"}
        allowed = set(DEFAULT_SITE)
        if set(data) - allowed:
            raise HTTPException(400, "Unknown field")
        content.update(data)
        validate_template_progress(content["template_progress"])
        complete_disabled_template_sections(content)
        apply_completion_flags(content, stored, row, data.get("info_saved"))
        content["category_view"] = "tabs"
        if "promotion" in data and "promotions" not in data and not stored.get("promotions"):
            content["promotions"] = legacy_promotion_items(content["promotion"])
            if "promotion_enabled" not in data:
                content["promotion_enabled"] = bool(content["promotions"])
        validate_plan_content(row, content)
        if row["template"] == "products" and content["booking_enabled"]:
            raise HTTPException(400, "Booking is not available for product sites")
        if row["template"] == "services" and content["booking_enabled"] and content["menu_source"] != "items":
            raise HTTPException(400, "Appointments require listed services")
        if content["menu_style"] not in ("list", "flip", "category", "single") or content["grid_columns"] not in (1, 2, 3) or (content["menu_style"] == "single" and content["menu_source"] != "upload"):
            raise HTTPException(400, "Invalid menu settings")
        if content["menu_hover_effect"] not in ("none", "lift", "zoom", "highlight"):
            raise HTTPException(400, "Invalid menu hover effect")
        if content["menu_flip_effect"] != "page":
            raise HTTPException(400, "Invalid menu flip effect")
        if content["menu_source"] not in ("items", "upload") or not isinstance(content["menu_pages"], list) or len(content["menu_pages"]) > 40 or any(not isinstance(url, str) or not UPLOAD_URL_RE.fullmatch(url) or not url.startswith(f"/uploads/{user['site_id']}/") for url in content["menu_pages"]):
            raise HTTPException(400, "Invalid menu pages")
        if not isinstance(content["menu_has_cover"], bool):
            raise HTTPException(400, "Invalid menu cover setting")
        if content["menu_orientation"] not in ("", "portrait", "landscape") or (content["menu_source"] == "upload" and content["menu_orientation"] == "landscape" and content["menu_style"] == "flip"):
            raise HTTPException(400, "Invalid menu orientation")
        if not isinstance(content["menu_source_selected"], bool):
            raise HTTPException(400, "Invalid menu source selection")
        if content["flip_pages"] not in ("category", "item") or content["category_view"] not in ("tabs", "pages"):
            raise HTTPException(400, "Invalid menu settings")
        if content["header_style"] not in ("left", "center", "sidebar"):
            raise HTTPException(400, "Invalid header style")
        if content["navigation_mode"] not in ("single", "pages"):
            raise HTTPException(400, "Invalid navigation mode")
        if content["location_style"] not in ("cards", "list", "map"):
            raise HTTPException(400, "Invalid location style")
        if content["footer_style"] not in ("simple", "information", "visit"):
            raise HTTPException(400, "Invalid footer style")
        if content["booking_style"] not in ("split", "centered"):
            raise HTTPException(400, "Invalid booking style")
        if type(content["booking_notice_days"]) is not int or not 0 <= content["booking_notice_days"] <= 365:
            raise HTTPException(400, "Preferred booking notice must be between 0 and 365 days")
        if content["career_style"] not in ("cards", "list", "poster"):
            raise HTTPException(400, "Invalid career style")
        if not isinstance(content["career_poster_url"], str) or (content["career_poster_url"] and (not UPLOAD_URL_RE.fullmatch(content["career_poster_url"]) or not content["career_poster_url"].startswith(f"/uploads/{user['site_id']}/"))):
            raise HTTPException(400, "Invalid career poster")
        if content["about_style"] not in ("split", "centered"):
            raise HTTPException(400, "Invalid about style")
        if content["theme"] not in ("warm", "modern", "bold", "custom"):
            raise HTTPException(400, "Invalid theme")
        if any(not isinstance(content[key], str) or not COLOR_RE.fullmatch(content[key]) for key in ("brand_color", "background_color")) or any(not isinstance(content[key], str) or (content[key] and not COLOR_RE.fullmatch(content[key])) for key in ("card_color", "nav_color", "sidebar_color", "footer_color", "hero_color", "menu_card_color", "location_card_color", "promotion_card_color", "career_card_color")):
            raise HTTPException(400, "Invalid custom color")
        if any(type(content[key]) is not int or not 0 <= content[key] <= 100 for key in ("card_opacity", "nav_opacity")) or any(content[key] is not None and (type(content[key]) is not int or not 0 <= content[key] <= 100) for key in ("menu_card_opacity", "location_card_opacity", "promotion_card_opacity", "career_card_opacity", "footer_opacity", "sidebar_opacity")):
            raise HTTPException(400, "Invalid transparency")
        if content["hero_layout"] not in ("full", "split", "type"):
            raise HTTPException(400, "Invalid hero layout")
        if content["hero_size"] not in ("", "wide", "card"):
            raise HTTPException(400, "Invalid main section size")
        if content["hero_background_mode"] not in ("solid", "gradient"):
            raise HTTPException(400, "Invalid hero background mode")
        if content["custom_font"] not in ("classic", "modern"):
            raise HTTPException(400, "Invalid custom font")
        if not isinstance(content["accent_matches_hero"], bool):
            raise HTTPException(400, "Invalid accent setting")
        if content["custom_hero_background"] not in ("gradient", "picture") or type(content["hero_overlay"]) is not int or not 20 <= content["hero_overlay"] <= 80:
            raise HTTPException(400, "Invalid custom hero background")
        if content["page_background_mode"] not in ("color", "picture") or type(content["background_overlay"]) is not int or not 0 <= content["background_overlay"] <= 90:
            raise HTTPException(400, "Invalid page background")
        if not isinstance(content["background_image_url"], str) or (content["background_image_url"] and not UPLOAD_URL_RE.fullmatch(content["background_image_url"])):
            raise HTTPException(400, "Invalid background image URL")
        if not all(isinstance(content[key], bool) for key in ("show_photos", "booking_enabled", "career_enabled", "about_enabled")):
            raise HTTPException(400, "Invalid setting")
        for key in ("business_name", "description", "phone", "contact_email", "logo_url", "hero_url"):
            if not isinstance(content[key], str) or len(content[key]) > 2000:
                raise HTTPException(400, "Invalid text")
        if content["contact_email"] and (len(content["contact_email"]) > 254 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}", content["contact_email"])):
            raise HTTPException(400, "Invalid contact email")
        for key in ("logo_url", "hero_url"):
            if content[key] and not content[key].startswith("/uploads/"):
                raise HTTPException(400, "Invalid image URL")
        promotion = content["promotion"]
        if not isinstance(promotion, dict) or any(not isinstance(promotion.get(key), str) or len(promotion[key]) > 500 for key in ("title", "description")):
            raise HTTPException(400, "Invalid promotion")
        validate_promotions(content, user["site_id"])
        validate_social_links(content, require_checked_url=True)
        if not isinstance(content["booking_whatsapp"], str) or (content["booking_whatsapp"] and not re.fullmatch(r"[1-9][0-9]{7,14}", content["booking_whatsapp"])):
            raise HTTPException(400, "Enter a WhatsApp number in international format without + or spaces")
        about = content["about"]
        if not isinstance(about, dict) or any(not isinstance(about.get(key), str) or len(about[key]) > 2000 for key in ("title", "description", "image_url")):
            raise HTTPException(400, "Invalid about section")
        if about["image_url"] and not about["image_url"].startswith("/uploads/"):
            raise HTTPException(400, "Invalid image URL")
        validate_video_content(content, user["site_id"])
        validate_careers(content, user["site_id"])
        for key, required in (("locations", ("name", "address", "hours")), ("menu", ("name", "description", "price", "category"))):
            if not isinstance(content[key], list) or len(content[key]) > 200:
                raise HTTPException(400, "Invalid list")
            for item in content[key]:
                if not isinstance(item, dict) or any(not isinstance(item.get(field), str) or len(item[field]) > 500 for field in required):
                    raise HTTPException(400, "Invalid item")
                if key == "menu" and (not isinstance(item.get("duration", ""), str) or len(item.get("duration", "")) > 100):
                    raise HTTPException(400, "Invalid service duration")
                if key == "menu" and item.get("image_url", "") and not str(item["image_url"]).startswith("/uploads/"):
                    raise HTTPException(400, "Invalid image URL")
                if key == "locations" and (not isinstance(item.get("image_url", ""), str) or (item.get("image_url") and not item["image_url"].startswith("/uploads/"))):
                    raise HTTPException(400, "Invalid image URL")
        try:
            domain = normalize_domain(content["custom_domain"])
        except ValueError as error:
            raise HTTPException(400, str(error))
        content["custom_domain"] = domain
        with connect() as con:
            con.execute("UPDATE sites SET content=? WHERE id=?", (json.dumps(content), user["site_id"]))
        return site_payload(get_site(user["site_id"]))

    def latest_release(site_id):
        """Newest generated website folder for a site, or None."""
        folder = release_dir / str(site_id)
        if not folder.is_dir():
            return None
        releases = sorted(path for path in folder.iterdir() if path.is_dir() and not path.name.startswith("."))
        return releases[-1] if releases else None

    def release_built_at(release):
        """Release folders are named YYYYMMDDTHHMMSSZ-<nanoseconds>, so they sort oldest to newest; return the time as ISO text."""
        if release is None:
            return None
        stamp = release.name.split("-")[0]
        return f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}Z"

    def build_release(request, site_id):
        """Convert the published site to static HTML on the server and keep the last three copies."""
        row = get_site(site_id)
        site = site_payload(row, live=True)
        api_base = os.getenv("SITEGENIE_API_BASE", "").rstrip("/") or None
        pages = ["home"] if site["navigation_mode"] != "pages" else ["home", "about", "promotions", "menu", "locations", "careers", "book"]
        parent = release_dir / str(site_id)
        parent.mkdir(parents=True, exist_ok=True)
        name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + f"{time.time_ns():020d}"
        building = parent / (".building-" + name)
        try:
            export_site(lambda page: render_site(request, row, page=page, api_base=api_base, static_export=True).body.decode("utf-8"),
                        building, ROOT / "static", upload_dir, site_id=site_id, pages=pages)
            building.rename(parent / name)
        except (OSError, ValueError) as error:
            shutil.rmtree(building, ignore_errors=True)
            return {"state": "failed", "error": str(error)[:300]}
        for old in sorted(path for path in parent.iterdir() if path.is_dir() and not path.name.startswith("."))[:-3]:
            shutil.rmtree(old, ignore_errors=True)
        return {"state": "built", "error": "", "built_at": release_built_at(parent / name)}

    @app.get("/api/admin/clients/{site_id}/export.zip")
    def admin_export_website(site_id: int, request: Request):
        require(request, "admin")
        release = latest_release(site_id)
        if release is None:
            raise HTTPException(404, "No website files have been generated yet. Ask the client to publish.")
        slug = get_site(site_id)["slug"]
        with tempfile.TemporaryDirectory(prefix="sitegenie-zip-") as scratch:
            archive = Path(scratch) / "website.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
                for path in sorted(release.rglob("*")):
                    if path.is_file():
                        bundle.write(path, path.relative_to(release).as_posix())
            content = archive.read_bytes()
        filename = re.sub(r"[^a-z0-9-]", "", slug.lower()) or "website"
        return Response(content=content, media_type="application/zip", headers={"Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="{filename}-website.zip"'})

    status_lock = threading.RLock()
    publish_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="publish")
    running_jobs = set()
    rerun_jobs = set()

    def publish_status_path(site_id):
        return release_dir / str(site_id) / "status.json"

    def read_publish_status(site_id):
        try:
            with status_lock:
                data = json.loads(publish_status_path(site_id).read_text(encoding="utf-8"))
            if bool(data.get("demo", False)) != local_demo:
                return {"state": "idle", "error": "Publishing mode changed. Upload again in the current mode."}
            return data
        except (OSError, ValueError):
            return {"state": "idle"}

    def write_publish_status(site_id, **changes):
        with status_lock:
            data = read_publish_status(site_id)
            data.update(changes)
            data["demo"] = local_demo
            path = publish_status_path(site_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f".status-{secrets.token_hex(4)}.tmp")
            temporary.write_text(json.dumps(data), encoding="utf-8")
            temporary.replace(path)
            return data

    def public_publish_status(site_id):
        data = read_publish_status(site_id)
        hosting = hosting_for_site(get_site(site_id))
        return {"state": data.get("state", "idle"), "step": data.get("step", ""), "error": data.get("error", ""),
                "live_at": data.get("live_at"), "host": hosting.label, "uploads": hosting.uploads,
                "hosting_url": hosting.preview_url(get_site(site_id)["slug"]), "demo": local_demo}

    def now_text():
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def publish_job(request, site_id):
        try:
            while True:
                with deployment_lock(site_id):
                    rerun_jobs.discard(site_id)
                row = get_site(site_id)
                if not row["published"]:
                    final = {"state": "offline", "step": "", "error": ""}
                else:
                    write_publish_status(site_id, state="building", step="preparing", error="")
                    built = build_release(request, site_id)
                    if built["state"] != "built":
                        final = {"state": "failed", "step": "preparing", "error": built["error"]}
                    elif not get_site(site_id)["published"]:
                        final = {"state": "offline", "step": "", "error": ""}
                    else:
                        hosting = hosting_for_site(row)
                        result = None
                        if hosting.uploads:
                            write_publish_status(site_id, state="uploading", step="sending", error="")
                            try:
                                if isinstance(hosting, CloudflarePagesHosting):
                                    with deployment_lock(site_id):
                                        hosting = cloudflare_projects.ensure(row, hosting)
                                result = hosting.deploy(row["slug"], latest_release(site_id))
                            except ValueError as error:
                                result = DeployResult(False, str(error)[:300])
                        if result is not None and not result.ok:
                            final = {"state": "failed", "step": "sending", "error": result.error}
                        else:
                            final = {"state": "live", "step": "", "error": "", "live_at": now_text()}
                            if row["custom_domain"] and (local_demo or isinstance(hosting, CloudflarePagesHosting)):
                                write_publish_status(site_id, state="uploading", step="connecting", error="")
                                with deployment_lock(site_id):
                                    current = get_site(site_id)
                                    # Do not connect an address changed or unpublished during the upload.
                                    if (current["published"] and current["custom_domain"] == row["custom_domain"]
                                            and json.loads(current["content"]).get("custom_domain") == row["custom_domain"]):
                                        progress = domain_setup_state(site_id)
                                        if progress["connection"]["state"] != "connected":
                                            connection = DeployResult(True) if local_demo else hosting.attach_domain(row["slug"], row["custom_domain"])
                                            progress["connection"] = {"state": "connected" if connection.ok else "failed",
                                                "message": "Demo: address connected automatically. No hosting service was contacted." if local_demo else "Domain registered with Cloudflare. Continue with DNS and HTTPS." if connection.ok else connection.error,
                                                "checked_at": now_text()}
                                            save_domain_setup(site_id, progress)
                                            if not connection.ok:
                                                final = {"state": "failed", "step": "connecting", "error": connection.error}
                with deployment_lock(site_id):
                    if site_id in rerun_jobs:
                        continue
                    write_publish_status(site_id, **final)
                    running_jobs.discard(site_id)
                    return
        except Exception as error:  # a background job must always leave a final state
            write_publish_status(site_id, state="failed", step="", error=str(error)[:300])
            with deployment_lock(site_id):
                running_jobs.discard(site_id)

    def start_publish_job(request, site_id):
        """Queue a build and upload. If one is already running, run it again afterwards with the newest content."""
        write_publish_status(site_id, state="building", step="preparing", error="")
        if site_id in running_jobs:
            rerun_jobs.add(site_id)
            return
        running_jobs.add(site_id)
        publish_pool.submit(publish_job, request, site_id)

    @app.get("/api/client/publish-status")
    def client_publish_status(request: Request):
        user = require(request, "client")
        return public_publish_status(user["site_id"])

    def domain_setup_path(site_id):
        return release_dir / str(site_id) / "domain-setup.json"

    def domain_setup_state(site_id):
        row = get_site(site_id)
        domain = json.loads(row["content"]).get("custom_domain", "")
        try:
            with status_lock:
                data = json.loads(domain_setup_path(site_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if data.get("domain") != domain or bool(data.get("demo", False)) != local_demo:
            data = {"domain": domain}
        for step in ("connection", "dns", "https"):
            data.setdefault(step, {"state": "not_started", "message": ""})
        provider = hosting_for_site(row)
        cloud = local_demo or row["hosting_provider"] == "cloudflare"
        target = f"demo-{row['slug']}.pages.dev" if local_demo else provider.preview_url(row["slug"]).removeprefix("https://") if cloud else os.getenv("SITEGENIE_PUBLIC_IPV4", "").strip()
        if data.get("target", target) != target:
            data = {"domain": domain, **{step: {"state": "not_started", "message": "Hosting target changed. Check this step again."} for step in ("connection", "dns", "https")}}
        data["provider"] = "cloudflare" if local_demo else row["hosting_provider"]
        data["demo"] = local_demo
        data["target"] = target
        data["published_domain"] = row["custom_domain"] or ""
        data["published"] = bool(row["published"])
        data["upload_state"] = read_publish_status(site_id).get("state", "idle")
        data.setdefault("record", {"type": "CNAME" if cloud else "A", "name": domain, "host": domain,
                                   "target": target, "ttl": 300, "apex": None,
                                   "note": "For a bare domain, Cloudflare Pages requires Cloudflare nameservers in the same account as the Pages project." if cloud else "Ask your provider to use @ for the root or the subdomain label for a subdomain."})
        if domain and row["custom_domain"] == domain and row["domain_active"]:
            data["connection"] = {"state": "connected", "message": "Your admin has connected this domain."}
        return data

    def save_domain_setup(site_id, data):
        with status_lock:
            write_activation_json(domain_setup_path(site_id), data)
        return data

    @app.get("/api/client/domain")
    def client_domain_status(request: Request):
        user = require(request, "client")
        return domain_setup_state(user["site_id"])

    @app.put("/api/client/domain")
    async def save_client_domain(request: Request):
        user = require(request, "client")
        data = await request.json()
        if not isinstance(data, dict) or set(data) != {"domain"}:
            raise HTTPException(400, "Enter a website address")
        try:
            domain = normalize_domain(data["domain"])
        except ValueError as error:
            raise HTTPException(400, str(error))
        with deployment_lock(user["site_id"]):
            row = get_site(user["site_id"])
            content = json.loads(row["content"])
            content["custom_domain"] = domain
            with connect() as con:
                con.execute("UPDATE sites SET content=? WHERE id=?", (json.dumps(content), user["site_id"]))
            state = domain_setup_state(user["site_id"])
            if local_demo:
                state["record"] = {"type": "CNAME", "name": domain, "host": domain.split('.')[0] if domain.count('.') >= 2 else "@", "target": state["target"], "ttl": 300, "apex": None,
                                   "note": "Demo DNS instructions only. Do not add these records. For a bare domain, the real Cloudflare setup requires its DNS in the Pages account."}
            else:
                state["record"] = dns_record(domain, state["target"], state["provider"] == "cloudflare")
            return save_domain_setup(user["site_id"], state)

    def domain_check_context(request):
        user = require(request, "client")
        state = domain_setup_state(user["site_id"])
        row = get_site(user["site_id"])
        if not state["domain"] or not state["published"] or state["upload_state"] != "live" or state["published_domain"] != state["domain"]:
            raise HTTPException(409, "Save your address and finish publishing before checking the connection.")
        return user, row, state

    @app.post("/api/client/domain/demo-connect")
    def demo_connect_domain(request: Request):
        user = require(request, "client")
        if not local_demo:
            raise HTTPException(404, "Not found")
        user, row, state = domain_check_context(request)
        state["connection"] = {"state": "connected", "message": "Demo: admin connection completed. No Cloudflare request was made.", "checked_at": now_text()}
        return save_domain_setup(user["site_id"], state)

    @app.post("/api/client/domain/check-dns")
    def check_client_dns(request: Request):
        user, row, state = domain_check_context(request)
        if state["provider"] == "cloudflare" and state["connection"]["state"] != "connected":
            raise HTTPException(409, "Upload your website to connect the saved address before checking DNS.")
        if local_demo:
            if state["connection"]["state"] != "connected":
                raise HTTPException(409, "Simulate the admin connection first.")
            state["dns"] = {"state": "verified", "message": "Demo: DNS verification completed. No DNS lookup or change was made.", "checked_at": now_text()}
            return save_domain_setup(user["site_id"], state)
        try:
            provider = hosting_for_site(row)
            if state["provider"] == "cloudflare":
                if not isinstance(provider, CloudflarePagesHosting):
                    raise ValueError("Cloudflare is not configured. Ask your admin to configure this client's Pages project.")
                matched = cname_matches(state["domain"], state["target"])
                # Proxied records and zone-apex flattening hide their CNAME from public DNS.
                if not matched:
                    matched = provider.domain_status(row["slug"], state["domain"]) == "active"
            else:
                matched = any(a.get("type") == 1 and a.get("data") == state["target"] for a in dns_answers(state["domain"], "A").get("Answer", []))
            state["dns"] = {"state": "verified" if matched else "pending", "message": "DNS points to your website." if matched else "DNS does not yet point to the expected website. Check the record below, allow time for DNS changes, then try again."}
        except (httpx.HTTPError, ValueError) as error:
            state["dns"] = {"state": "failed", "message": "DNS check could not finish. " + str(error)[:200]}
        state["dns"]["checked_at"] = now_text()
        return save_domain_setup(user["site_id"], state)

    @app.post("/api/client/domain/check-https")
    def check_client_https(request: Request):
        user, row, state = domain_check_context(request)
        if state["dns"]["state"] != "verified":
            raise HTTPException(409, "Check DNS successfully before checking HTTPS.")
        if local_demo:
            state["https"] = {"state": "ready", "message": "Demo: secure connection is ready. No certificate was requested.", "checked_at": now_text()}
            return save_domain_setup(user["site_id"], state)
        provider = hosting_for_site(row)
        if state["provider"] == "cloudflare":
            if not isinstance(provider, CloudflarePagesHosting):
                raise HTTPException(409, "Cloudflare publishing is not configured.")
            raw = provider.domain_status(row["slug"], state["domain"])
            ready = raw == "active"
            state["https"] = {"state": "ready" if ready else "failed" if raw == "failed" else "pending", "message": "Cloudflare reports your secure domain is active." if ready else "HTTPS is not ready. Confirm DNS points to your website, allow time for Cloudflare to prepare the certificate, then check again."}
            if raw in ("active", "pending", "initializing"):
                state["connection"] = {"state": "connected", "message": "Domain registered with Cloudflare."}
            with connect() as con:
                con.execute("UPDATE sites SET domain_active=? WHERE id=? AND custom_domain=?", (int(ready), user["site_id"], state["domain"]))
        else:
            ready = bool(row["domain_active"])
            state["https"] = {"state": "ready" if ready else "pending", "message": "Your admin has activated HTTPS." if ready else "Waiting for your admin to activate your secure domain."}
        state["https"]["checked_at"] = now_text()
        return save_domain_setup(user["site_id"], state)

    @app.post("/api/client/publish")
    def publish(request: Request):
        user = require(request, "client")
        with deployment_lock(user["site_id"]):
            return publish_locked(request, user["site_id"])

    def publish_locked(request, site_id):
        current = site_payload(get_site(site_id))
        if not current["template_complete"]:
            raise HTTPException(400, "Finish and save your website template before publishing.")
        if not current["info_saved"]:
            raise HTTPException(400, "Add your website info and select Save now before publishing.")
        if current["template"] == "services" and current["booking_enabled"] and not any(item.get("name", "").strip() for item in current["menu"]):
            raise HTTPException(400, "Add a service before publishing appointment requests.")
        if current["hosting_provider"] == "cloudflare" and current["booking_enabled"] and not current["booking_whatsapp"]:
            raise HTTPException(400, "Add a WhatsApp number for enquiries before publishing to Cloudflare.")
        try:
            with connect() as con:
                row = con.execute("SELECT content FROM sites WHERE id=?", (site_id,)).fetchone()
                domain = json.loads(row["content"]).get("custom_domain", "") or None
                con.execute("""UPDATE sites SET published=1,published_content=content,custom_domain=?,
                    domain_active=CASE WHEN COALESCE(custom_domain,'')=COALESCE(?,'') THEN domain_active ELSE 0 END
                    WHERE id=?""", (domain, domain, site_id))
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            raise HTTPException(400, "Domain already in use")
        start_publish_job(request, site_id)
        return {"published": True, "publish": public_publish_status(site_id)}

    @app.post("/api/client/unpublish")
    def unpublish(request: Request):
        user = require(request, "client")
        with deployment_lock(user["site_id"]):
            with connect() as con:
                con.execute("UPDATE sites SET published=0 WHERE id=?", (user["site_id"],))
            site = get_site(user["site_id"])
            removed = hosting_for_site(site).remove(site["slug"])
            shutil.rmtree(release_dir / str(user["site_id"]), ignore_errors=True)
            write_publish_status(user["site_id"], state="offline" if removed.ok else "failed", step="", error=removed.error)
            return {"published": False, "publish": public_publish_status(user["site_id"])}

    @app.post("/api/client/upload")
    async def upload(request: Request, file: UploadFile = File(...)):
        user = require(request, "client")
        data = await file.read(5_000_001)
        if len(data) > 5_000_000:
            raise HTTPException(400, "Image is too large. Upload an image up to 5 MB.")
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
            raise HTTPException(400, "Unsupported file type. Choose a PNG, JPG, or WebP image.")
        # Downloaded images may have a different extension from their actual
        # format. Store them under the detected format so browsers serve them correctly.
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            suffix = ".png"
        elif data.startswith(b"\xff\xd8\xff"):
            suffix = suffix if suffix in (".jpg", ".jpeg") else ".jpg"
        elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            suffix = ".webp"
        else:
            raise HTTPException(400, "File is not a supported image. Choose a PNG, JPG, or WebP image.")
        folder = upload_dir / str(user["site_id"])
        folder.mkdir(exist_ok=True)
        name = f"{uuid.uuid4().hex}{suffix}"
        (folder / name).write_bytes(data)
        return {"url": f"/uploads/{user['site_id']}/{name}"}

    @app.post("/api/client/video")
    async def upload_video(request: Request, file: UploadFile = File(...)):
        user = require(request, "client")
        if get_site(user["site_id"])["plan"] == "basic":
            raise HTTPException(403, "Video requires Premium")
        data = await file.read(VIDEO_MAX_BYTES + 1)
        suffix = Path(file.filename or "").suffix.lower()
        valid_mp4 = suffix == ".mp4" and len(data) >= 12 and data[4:8] == b"ftyp"
        valid_webm = suffix == ".webm" and data.startswith(b"\x1a\x45\xdf\xa3")
        if len(data) > VIDEO_MAX_BYTES or not (valid_mp4 or valid_webm):
            raise HTTPException(400, "Upload an MP4 or WebM video under 20 MB")
        folder = upload_dir / str(user["site_id"])
        folder.mkdir(exist_ok=True)
        name = f"{uuid.uuid4().hex}{suffix}"
        (folder / name).write_bytes(data)
        return {"url": f"/uploads/{user['site_id']}/{name}"}

    @app.post("/api/client/menu-pdf")
    async def upload_menu_pdf(request: Request, file: UploadFile = File(...)):
        user = require(request, "client")
        data = await file.read(15_000_001)
        if Path(file.filename or "").suffix.lower() != ".pdf" or not data.startswith(b"%PDF-") or len(data) > 15_000_000:
            raise HTTPException(400, "Upload a PDF under 15 MB")
        import pymupdf
        try:
            with pymupdf.open(stream=data, filetype="pdf") as document:
                if document.is_encrypted or not 1 <= len(document) <= 40:
                    raise ValueError("Invalid page count or encrypted PDF")
                images = []
                for page in document:
                    scale = min(2, 1600 / max(page.rect.width, page.rect.height))
                    images.append(page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png"))
        except (ValueError, RuntimeError, pymupdf.FileDataError, pymupdf.EmptyFileError):
            raise HTTPException(400, "Upload a readable PDF with 1 to 40 pages")
        folder = upload_dir / str(user["site_id"])
        folder.mkdir(exist_ok=True)
        urls = []
        for image in images:
            name = f"{uuid.uuid4().hex}.png"
            (folder / name).write_bytes(image)
            urls.append(f"/uploads/{user['site_id']}/{name}")
        return {"pages": urls}

    @app.get("/uploads/{site_id}/{filename}")
    def image(site_id: int, filename: str, request: Request):
        if not re.fullmatch(r"[a-f0-9]{32}\.(?:png|jpg|jpeg|webp|mp4|webm)", filename):
            raise HTTPException(404, "Upload not found")
        row = get_site(site_id)
        user = current_user(request)
        def references_asset(value, url):
            if isinstance(value, dict):
                return any(references_asset(v, url) for v in value.values())
            if isinstance(value, list):
                return any(references_asset(v, url) for v in value)
            return value == url
        shared_saved_asset = bool(row and site_payload(row).get("info_saved") and references_asset(json.loads(row["content"]), f"/uploads/{site_id}/{filename}"))
        if not row or (not row["published"] and not shared_saved_asset and (not user or user["site_id"] != site_id)):
            raise HTTPException(404, "Upload not found")
        path = upload_dir / str(site_id) / filename
        if not path.is_file():
            raise HTTPException(404, "Upload not found")
        media_types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                       ".webp": "image/webp", ".mp4": "video/mp4", ".webm": "video/webm"}
        return FileResponse(path, media_type=media_types[path.suffix])

    @app.get("/api/client/bookings")
    def list_bookings(request: Request):
        user = require(request, "client")
        if get_site(user["site_id"])["plan"] == "basic":
            raise HTTPException(403, "Bookings require Premium")
        with connect() as con:
            rows = con.execute("SELECT * FROM bookings WHERE site_id=? ORDER BY id DESC", (user["site_id"],)).fetchall()
        return [dict(row) for row in rows]

    @app.patch("/api/client/bookings/{booking_id}")
    def update_booking(booking_id: int, data: BookingStatus, request: Request):
        user = require(request, "client")
        if get_site(user["site_id"])["plan"] == "basic":
            raise HTTPException(403, "Bookings require Premium")
        if data.status not in ("confirmed", "declined"):
            raise HTTPException(400, "Invalid status")
        with connect() as con:
            result = con.execute("UPDATE bookings SET status=? WHERE id=? AND site_id=?",
                                 (data.status, booking_id, user["site_id"]))
            if result.rowcount == 0:
                raise HTTPException(404, "Booking not found")
        return {"status": data.status}

    @app.post("/api/public/{slug}/bookings", status_code=201)
    def create_booking(slug: str, data: BookingIn):
        with connect() as con:
            row = con.execute("SELECT * FROM sites WHERE slug=? AND published=1", (slug,)).fetchone()
            if not row:
                raise HTTPException(404, "Site not found")
            if row["plan"] == "basic":
                raise HTTPException(403, "Bookings require Premium")
            content = json.loads(row["published_content"] or row["content"])
            if not content["booking_enabled"]:
                raise HTTPException(403, "Bookings are disabled")
            validate_booking_service(row, content, data)
            booking_id = insert_booking(con, row["id"], data, "pending")
        return {"id": booking_id, "status": "pending"}

    def validate_booking_service(row, content, data):
        if row["template"] == "services":
            if not data.service or data.service not in {item.get("name") for item in content.get("menu", [])}:
                raise HTTPException(400, "Choose a listed service")
        elif data.service:
            raise HTTPException(400, "Service is unavailable")

    def insert_booking(con, site_id, data, status):
        try:
            if date.fromisoformat(data.date) < date.today():
                raise ValueError()
        except ValueError:
            raise HTTPException(400, "Invalid date")
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", data.time):
            raise HTTPException(400, "Invalid time")
        note = (f"Service: {data.service.strip()}\n" if data.service else "") + data.note.strip()
        return con.execute("""INSERT INTO bookings(site_id,name,email,phone,date,time,guests,note,status)
            VALUES(?,?,?,?,?,?,?,?,?) RETURNING id""", (site_id, data.name.strip(), data.email.strip(), data.phone.strip(),
            data.date, data.time, data.guests, note, status)).fetchone()["id"]

    def booking_attempt_site(slug, request):
        with connect() as con:
            row = con.execute("SELECT * FROM sites WHERE slug=? AND published=1", (slug,)).fetchone()
        if not row:
            raise HTTPException(404, "Site not found")
        content = json.loads(row["published_content"] or row["content"])
        if row["plan"] != "premium" or not content.get("booking_enabled") or not content.get("booking_whatsapp"):
            raise HTTPException(403, "WhatsApp bookings are disabled")
        origin = request.headers.get("origin", "")
        allowed = {str(request.base_url).rstrip("/")}
        if row["custom_domain"]:
            allowed.add("https://" + row["custom_domain"])
        if origin not in allowed:
            raise HTTPException(403, "Origin is not allowed")
        return row, origin

    @app.options("/api/public/{slug}/booking-attempts")
    def booking_attempt_preflight(slug: str, request: Request):
        _, origin = booking_attempt_site(slug, request)
        return Response(status_code=204, headers={"Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type", "Vary": "Origin"})

    @app.post("/api/public/{slug}/booking-attempts", status_code=201)
    def create_booking_attempt(slug: str, data: BookingIn, request: Request):
        row, origin = booking_attempt_site(slug, request)
        validate_booking_service(row, json.loads(row["published_content"] or row["content"]), data)
        with connect() as con:
            booking_id = insert_booking(con, row["id"], data, "started")
        return Response(content=json.dumps({"id": booking_id, "status": "started"}), status_code=201,
                        media_type="application/json", headers={"Access-Control-Allow-Origin": origin, "Vary": "Origin"})

    def render_site(request, row, site_override=None, is_preview=False, page=None, api_base=None, static_export=False):
        site = site_override or site_payload(row, live=not is_preview)
        industry = get_template_pack(row["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY)
        social_links = [{"key": key, "label": SOCIAL_LABELS[key], "url": entry["url"]} for key, entry in site["social_links"].items()
                        if key in SOCIAL_LABELS and entry["enabled"] and entry["url"]]
        categories = list(dict.fromkeys(item["category"] or "Other" for item in site["menu"]))
        page = page or request.query_params.get("page", "home")
        if page not in ("home", "about", "promotions", "menu", "locations", "careers", "book"):
            page = "home"
        today = date.today().isoformat()
        visible_promotions = [offer for offer in site["promotions"] if offer["title"].strip() and
                              (is_preview or static_export or ((not offer["starts_on"] or offer["starts_on"] <= today) and
                                              (not offer["ends_on"] or today <= offer["ends_on"])))]
        if is_preview and site["promotion_enabled"] and not visible_promotions:
            visible_promotions = [{"title": "Your promotion", "description": "Add your offer in Website Info.",
                                   "image_url": "", "button_label": "", "button_url": "", "starts_on": "", "ends_on": ""}]
        visible_promotions = [{**offer, "date_label": promotion_date_label(offer),
            "active_now": (not offer["starts_on"] or offer["starts_on"] <= today) and (not offer["ends_on"] or today <= offer["ends_on"])} for offer in visible_promotions]
        navigation_links = []
        if site["about_enabled"]:
            navigation_links.append(("about", "About"))
        if site["promotion_enabled"] and visible_promotions:
            navigation_links.append(("promotions", "Promotions"))
        navigation_links.extend((("menu", industry["catalog_title"]), ("locations", "Locations")))
        if site["career_enabled"]:
            navigation_links.append(("careers", "Careers"))
        if site["booking_enabled"]:
            navigation_links.append(("book", "Reservation" if industry["key"] == "fnb" else industry["booking_action"]))
        if site.get("template_building"):
            section_steps = {"about": "about", "promotions": "promotion", "menu": "menu", "locations": "location", "careers": "career", "book": "booking"}
            navigation_links = [(key, label) for key, label in navigation_links if site["template_progress"][section_steps[key]]]
            if not navigation_links:
                navigation_links = [("menu", industry["catalog_title"]), ("locations", "Locations")]
        page_color = PICTURE_TINT_COLOR if site["page_background_mode"] == "picture" else site["background_color"]
        accent_color = (site["hero_color"] or site["brand_color"]) if site["accent_matches_hero"] and site["hero_layout"] == "type" else site["brand_color"]
        palette = custom_palette(accent_color, page_color) if site["theme"] == "custom" else None
        if palette:
            palette["accent_text"] = palette["accent"]
            if site["accent_matches_hero"] and site["hero_layout"] == "type":
                palette["accent"] = accent_color.lower()
                palette["accent_ink"] = custom_palette(accent_color, accent_color)["hero_ink"]
            palette["accent_outline"] = palette["accent_text"] if palette["accent_text"] != palette["accent"] else palette["accent"]
            def rgb_css(value):
                return ",".join(str(int(value[i:i + 2], 16)) for i in (1, 3, 5))
            menu_color = site["menu_card_color"] or site["card_color"] or palette["surface"]
            location_color = site["location_card_color"] or site["card_color"] or palette["card"]
            promotion_color = site["promotion_card_color"] or site["card_color"] or palette["card"]
            career_color = site["career_card_color"] or site["card_color"] or palette["card"]
            section_color = site["card_color"] or palette["bg"]
            palette["card_rgb"] = rgb_css(menu_color)
            palette["location_rgb"] = rgb_css(location_color)
            palette["promotion_rgb"] = rgb_css(promotion_color)
            palette["career_rgb"] = rgb_css(career_color)
            palette["section_rgb"] = rgb_css(site["card_color"] or palette["bg"])
            palette["section_opacity"] = site["card_opacity"] / 100
            menu_palette = custom_palette(accent_color, menu_color)
            location_palette = custom_palette(accent_color, location_color)
            promotion_palette = custom_palette(accent_color, promotion_color)
            career_palette = custom_palette(accent_color, career_color)
            section_palette = custom_palette(accent_color, section_color)
            palette["card_ink"] = section_palette["ink"]
            palette["section_muted"] = section_palette["muted"]
            palette["section_accent"] = section_palette["accent"]
            palette["menu_ink"], palette["menu_muted"], palette["menu_accent"] = menu_palette["ink"], menu_palette["muted"], menu_palette["accent"]
            palette["location_ink"], palette["location_muted"] = location_palette["ink"], location_palette["muted"]
            palette["promotion_ink"], palette["promotion_muted"] = promotion_palette["ink"], promotion_palette["muted"]
            palette["career_ink"], palette["career_muted"] = career_palette["ink"], career_palette["muted"]
            palette["menu_opacity"] = (site["menu_card_opacity"] if site["menu_card_opacity"] is not None else site["card_opacity"]) / 100
            palette["location_opacity"] = (site["location_card_opacity"] if site["location_card_opacity"] is not None else site["card_opacity"]) / 100
            palette["promotion_opacity"] = (site["promotion_card_opacity"] if site["promotion_card_opacity"] is not None else site["card_opacity"]) / 100
            palette["career_opacity"] = (site["career_card_opacity"] if site["career_card_opacity"] is not None else site["card_opacity"]) / 100
            palette["nav_rgb"] = rgb_css(site["nav_color"] or palette["surface"])
            nav_palette = custom_palette(accent_color, site["nav_color"] or palette["surface"])
            palette["nav_ink"] = nav_palette["ink"]
            palette["nav_hover"] = nav_palette["accent"]
            sidebar_color = site["sidebar_color"] or site["nav_color"] or palette["surface"]
            default_footer_color = section_color if site["page_background_mode"] == "picture" else palette["dark"] if site["footer_style"] == "visit" else palette["surface"]
            footer_color = site["footer_color"] or default_footer_color
            palette["sidebar_rgb"] = rgb_css(sidebar_color)
            sidebar_palette = custom_palette(accent_color, sidebar_color)
            palette["sidebar_ink"] = sidebar_palette["ink"]
            palette["sidebar_hover"] = sidebar_palette["accent"]
            palette["sidebar_opacity"] = (site["sidebar_opacity"] if site["sidebar_opacity"] is not None else site["nav_opacity"]) / 100
            palette["footer_rgb"] = rgb_css(footer_color)
            footer_palette = custom_palette(accent_color, footer_color)
            palette["footer_ink"] = footer_palette["ink"]
            palette["footer_muted"] = footer_palette["muted"]
            palette["footer_accent"] = footer_palette["accent"]
            footer_opacity = site["footer_opacity"] if site["footer_opacity"] is not None else (100 if site["footer_color"] or site["page_background_mode"] != "picture" else site["card_opacity"])
            palette["footer_opacity"] = footer_opacity / 100
            hero_color = site["hero_color"] or site["brand_color"]
            hero_palette = custom_palette(hero_color, hero_color)
            palette["hero_background"] = hero_color.lower()
            palette["hero_ink"] = hero_palette["hero_ink"]
            palette["hero_light"] = hero_palette["hero_light"]
            hero_rgb = tuple(int(hero_color[i:i + 2], 16) for i in (1, 3, 5))
            shade = .1 if hero_palette["hero_light"] else .45
            palette["hero_gradient_end"] = "#" + "".join(f"{round(channel * (1 - shade)):02x}" for channel in hero_rgb)
            palette["hero_solid"] = site["hero_background_mode"] == "solid"
        return TEMPLATES.TemplateResponse(request, industry["site_template"], {"site": site, "industry": industry, "categories": categories, "promotions": visible_promotions,
                                                            "navigation_links": navigation_links,
                                                            "social_links": social_links, "is_preview": is_preview, "static_export": static_export, "current_page": page, "palette": palette,
                                                            "api_base": "" if static_export else (api_base if api_base is not None else os.getenv("SITEGENIE_API_BASE", "").rstrip("/") or str(request.base_url).rstrip("/"))})

    @app.get("/preview", response_class=HTMLResponse)
    def preview(request: Request):
        user = require(request, "client")
        return render_site(request, get_site(user["site_id"]), is_preview=True)

    @app.post("/api/client/preview", response_class=HTMLResponse)
    async def live_preview(request: Request):
        user = require(request, "client")
        mode = request.query_params.get("mode", "info")
        if mode not in ("info", "template"):
            raise HTTPException(400, "Invalid preview mode")
        data = await request.json()
        if not isinstance(data, dict) or set(data) - set(DEFAULT_SITE):
            raise HTTPException(400, "Invalid preview content")
        row = get_site(user["site_id"])
        site = {**site_payload(row), **data}
        validate_template_progress(site["template_progress"])
        complete_disabled_template_sections(site)
        site["category_view"] = "tabs"
        if "promotion" in data and "promotions" not in data and not site["promotions"]:
            site["promotions"] = legacy_promotion_items(site["promotion"])
            if "promotion_enabled" not in data:
                site["promotion_enabled"] = bool(site["promotions"])
        validate_plan_content(row, site)
        if row["template"] == "products" and site["booking_enabled"]:
            raise HTTPException(400, "Booking is not available for product sites")
        if row["template"] == "services" and site["booking_enabled"] and site["menu_source"] != "items":
            raise HTTPException(400, "Appointments require listed services")
        validate_promotions(site, user["site_id"])
        validate_careers(site, user["site_id"])
        validate_video_content(site, user["site_id"])
        if site["career_style"] not in ("cards", "list", "poster") or not isinstance(site["career_poster_url"], str) or (site["career_poster_url"] and (not UPLOAD_URL_RE.fullmatch(site["career_poster_url"]) or not site["career_poster_url"].startswith(f"/uploads/{user['site_id']}/"))):
            raise HTTPException(400, "Invalid preview career poster")
        if not isinstance(site["contact_email"], str) or (site["contact_email"] and (len(site["contact_email"]) > 254 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}", site["contact_email"]))):
            raise HTTPException(400, "Invalid preview contact email")
        validate_social_links(site)
        if not isinstance(site["booking_whatsapp"], str) or (site["booking_whatsapp"] and not re.fullmatch(r"[1-9][0-9]{7,14}", site["booking_whatsapp"])):
            raise HTTPException(400, "Enter a WhatsApp number in international format without + or spaces")
        if site["theme"] not in ("warm", "modern", "bold", "custom") or any(
            not isinstance(site[key], str) or not COLOR_RE.fullmatch(site[key])
            for key in ("brand_color", "background_color")
        ):
            raise HTTPException(400, "Invalid preview colors")
        if any(not isinstance(site[key], str) or (site[key] and not COLOR_RE.fullmatch(site[key])) for key in ("card_color", "nav_color", "sidebar_color", "footer_color", "hero_color", "menu_card_color", "location_card_color", "promotion_card_color", "career_card_color")) or any(type(site[key]) is not int or not 0 <= site[key] <= 100 for key in ("card_opacity", "nav_opacity")) or any(site[key] is not None and (type(site[key]) is not int or not 0 <= site[key] <= 100) for key in ("menu_card_opacity", "location_card_opacity", "promotion_card_opacity", "career_card_opacity", "footer_opacity", "sidebar_opacity")):
            raise HTTPException(400, "Invalid preview surfaces")
        if site["hero_background_mode"] not in ("solid", "gradient"):
            raise HTTPException(400, "Invalid preview hero background mode")
        if site["hero_size"] not in ("", "wide", "card"):
            raise HTTPException(400, "Invalid preview main section size")
        if site["custom_font"] not in ("classic", "modern"):
            raise HTTPException(400, "Invalid preview custom font")
        if not isinstance(site["accent_matches_hero"], bool):
            raise HTTPException(400, "Invalid preview accent setting")
        if site["custom_hero_background"] not in ("gradient", "picture") or type(site["hero_overlay"]) is not int or not 20 <= site["hero_overlay"] <= 80:
            raise HTTPException(400, "Invalid preview background")
        if site["page_background_mode"] not in ("color", "picture") or type(site["background_overlay"]) is not int or not 0 <= site["background_overlay"] <= 90 or not isinstance(site["background_image_url"], str) or (site["background_image_url"] and not UPLOAD_URL_RE.fullmatch(site["background_image_url"])):
            raise HTTPException(400, "Invalid preview page background")
        if site["menu_hover_effect"] not in ("none", "lift", "zoom", "highlight"):
            raise HTTPException(400, "Invalid preview menu hover effect")
        if site["menu_flip_effect"] != "page":
            raise HTTPException(400, "Invalid preview menu flip effect")
        if site["menu_source"] not in ("items", "upload") or not isinstance(site["menu_pages"], list) or len(site["menu_pages"]) > 40 or any(not isinstance(url, str) or not UPLOAD_URL_RE.fullmatch(url) or not url.startswith(f"/uploads/{user['site_id']}/") for url in site["menu_pages"]):
            raise HTTPException(400, "Invalid preview menu pages")
        if not isinstance(site["menu_has_cover"], bool):
            raise HTTPException(400, "Invalid preview menu cover setting")
        if site["menu_orientation"] not in ("", "portrait", "landscape") or (site["menu_source"] == "upload" and site["menu_orientation"] == "landscape" and site["menu_style"] == "flip"):
            raise HTTPException(400, "Invalid preview menu orientation")
        if site["menu_style"] not in ("list", "flip", "category", "single") or (site["menu_style"] == "single" and site["menu_source"] != "upload"):
            raise HTTPException(400, "Invalid preview menu style")
        if not isinstance(site["menu_source_selected"], bool):
            raise HTTPException(400, "Invalid preview menu source selection")
        if mode == "template":
            site["template_building"] = True
            site.update({
                "name": "Example Business" if row["template"] != "fnb" else "Example Restaurant", "business_name": "", "description": "",
                "phone": "", "contact_email": "", "logo_url": "", "hero_url": "", "hero_media": "photo", "hero_video_url": "",
                "about": {"title": "", "description": "", "image_url": "", "media": "photo", "video_url": ""}, "about_count": "one", "about_sections": [],
                "promotions": [], "menu": [], "menu_pages": [], "locations": [], "careers": [],
                "career_poster_url": "", "social_links": {}, "booking_notice_days": 0,
            })
            site["preview_kind"] = "Preview template"
        else:
            site["name"] = site.get("business_name") or row["name"]
            site["preview_kind"] = "Website preview"
        return render_site(request, row, site_override=site, is_preview=True)

    @app.get("/review/{slug}", response_class=HTMLResponse)
    def saved_review(slug: str, request: Request):
        with connect() as con:
            row = con.execute("SELECT * FROM sites WHERE slug=?", (slug,)).fetchone()
        if not row or not site_payload(row).get("info_saved"):
            raise HTTPException(404, "Save your website info to prepare the preview link")
        response = render_site(request, row, site_override=site_payload(row), is_preview=True)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    @app.get("/s/{slug}", response_class=HTMLResponse)
    def public_site(slug: str, request: Request):
        with connect() as con:
            row = con.execute("SELECT * FROM sites WHERE slug=? AND published=1", (slug,)).fetchone()
        if not row:
            raise HTTPException(404, "Site not found")
        return render_site(request, row)

    @app.get("/", response_class=HTMLResponse)
    def root(request: Request):
        host = request.headers.get("host", "").split(":")[0].lower()
        with connect() as con:
            row = con.execute("SELECT * FROM sites WHERE custom_domain=? AND published=1 AND domain_active=1", (host,)).fetchone()
        if row:
            return render_site(request, row)
        if host not in ("localhost", "127.0.0.1", "testserver"):
            raise HTTPException(404, "Site not found")
        user = current_user(request)
        return RedirectResponse("/admin" if user and user["role"] == "admin" else "/builder" if user else "/login")

    return app
