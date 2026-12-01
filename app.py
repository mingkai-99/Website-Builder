import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
import psycopg
from postgres_db import PostgresConnection, initialize_postgres, resolve_database_url


ROOT = Path(__file__).parent
from template_packs import DEFAULT_TEMPLATE_KEY, FNB_DEFAULTS, get_template_pack, public_template_list

TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
UPLOAD_URL_RE = re.compile(r"^/uploads/[1-9][0-9]*/[a-f0-9]{32}\.(?:png|jpg|jpeg|webp)$")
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


class LoginIn(BaseModel):
    email: str
    password: str


class ClientIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str
    template: str = DEFAULT_TEMPLATE_KEY
    plan: str = "premium"
    email: str
    password: str = Field(min_length=10)


class BookingIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str
    phone: str = Field(min_length=4, max_length=40)
    date: str
    time: str
    guests: int = Field(ge=1, le=30)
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
    database_url = database_url or (resolve_database_url() if db_path is None else None)
    db_path = Path(db_path or os.getenv("DB_PATH", ROOT / "data" / "site.db"))
    upload_dir = Path(upload_dir or os.getenv("UPLOAD_DIR", ROOT / "data" / "uploads"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    upload_dir.mkdir(parents=True, exist_ok=True)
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
            """)
            columns = {row["name"] for row in con.execute("PRAGMA table_info(sites)")}
            if "domain_active" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN domain_active INTEGER NOT NULL DEFAULT 0")
            if "template" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN template TEXT NOT NULL DEFAULT 'fnb'")
            if "plan" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN plan TEXT NOT NULL DEFAULT 'premium'")
            if "published_content" not in columns:
                con.execute("ALTER TABLE sites ADD COLUMN published_content TEXT")
                con.execute("UPDATE sites SET published_content=content WHERE published=1")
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

    app = FastAPI(title="F&B Site Platform")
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

    def site_payload(row, live=False):
        stored = upgrade_career_poster(upgrade_promotions(json.loads(row["published_content"] if live and row["published_content"] else row["content"])))
        if "career_enabled" not in stored:
            stored["career_enabled"] = bool(stored.get("careers"))
        if "hero_layout" not in stored:
            stored["hero_layout"] = "full" if stored.get("hero_url") else "type"
        return {"id": row["id"], "name": stored.get("business_name") or row["name"], "slug": row["slug"], "plan": row["plan"],
                "published": bool(row["published"]), "domain_active": bool(row["domain_active"] and stored.get("custom_domain", "") == (row["custom_domain"] or "")),
                **DEFAULT_SITE, **stored, "menu_flip_effect": "page", "category_view": "tabs"}

    def validate_plan_content(row, content):
        if row["plan"] == "basic" and (content["theme"] == "custom" or content["promotion_enabled"]
                or content["promotions"] or (isinstance(content["promotion"], dict) and content["promotion"].get("title")) or content["booking_enabled"] or content["booking_notice_days"]
                or content["career_enabled"] or content["careers"] or content["career_poster_url"]
                or content["custom_domain"]):
            raise HTTPException(403, "This setting requires Premium")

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
            rows = con.execute(("SELECT s.id,s.name,s.slug,s.template,s.plan,s.published,s.custom_domain,s.domain_active,u.email AS owner_email "
                "FROM sites s LEFT JOIN users u ON u.site_id=s.id AND u.role='client' ORDER BY s.id DESC")).fetchall()
        return [dict(row) for row in rows]

    @app.post("/api/admin/clients/{site_id}/domain/activate")
    def activate_domain(site_id: int, request: Request):
        require(request, "admin")
        with connect() as con:
            row = con.execute("SELECT custom_domain FROM sites WHERE id=?", (site_id,)).fetchone()
            if not row or not row["custom_domain"]:
                raise HTTPException(404, "Domain request not found")
            con.execute("UPDATE sites SET domain_active=1 WHERE id=?", (site_id,))
        return {"domain_active": True}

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
        content = dict(pack["defaults"])
        try:
            with connect() as con:
                site_id = con.execute("INSERT INTO sites(name,slug,template,plan,content) VALUES(?,?,?,?,?) RETURNING id",
                                      (data.name.strip(), slug, pack["key"], data.plan, json.dumps(content))).fetchone()["id"]
                con.execute("INSERT INTO users(email,password_hash,role,site_id) VALUES(?,?,'client',?)",
                            (email, hash_password(data.password), site_id))
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            raise HTTPException(400, "Slug or email already in use")
        return {"id": site_id, "name": data.name.strip(), "slug": slug, "email": email, "template": pack["key"], "plan": data.plan}

    @app.get("/builder", response_class=HTMLResponse)
    def builder_page(request: Request):
        user = require(request, "client")
        pack = get_template_pack(get_site(user["site_id"])["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY)
        response = TEMPLATES.TemplateResponse(request, pack["builder_template"], {"social_platforms": SOCIAL_PLATFORMS, "plan": get_site(user["site_id"])["plan"]})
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
        content = {**DEFAULT_SITE, **upgrade_career_poster(upgrade_promotions(stored)), "menu_flip_effect": "page"}
        allowed = set(DEFAULT_SITE)
        if set(data) - allowed:
            raise HTTPException(400, "Unknown field")
        content.update(data)
        content["category_view"] = "tabs"
        if "promotion" in data and "promotions" not in data and not stored.get("promotions"):
            content["promotions"] = legacy_promotion_items(content["promotion"])
            if "promotion_enabled" not in data:
                content["promotion_enabled"] = bool(content["promotions"])
        validate_plan_content(row, content)
        if content["menu_style"] not in ("list", "flip", "category", "single") or content["grid_columns"] not in (1, 2, 3) or (content["menu_style"] == "single" and content["menu_source"] != "upload"):
            raise HTTPException(400, "Invalid menu settings")
        if content["menu_hover_effect"] not in ("none", "lift", "zoom", "highlight"):
            raise HTTPException(400, "Invalid menu hover effect")
        if content["menu_flip_effect"] != "page":
            raise HTTPException(400, "Invalid menu flip effect")
        if content["menu_source"] not in ("items", "upload") or not isinstance(content["menu_pages"], list) or len(content["menu_pages"]) > 40 or any(not isinstance(url, str) or not UPLOAD_URL_RE.fullmatch(url) or not url.startswith(f"/uploads/{user['site_id']}/") for url in content["menu_pages"]):
            raise HTTPException(400, "Invalid menu pages")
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
        about = content["about"]
        if not isinstance(about, dict) or any(not isinstance(about.get(key), str) or len(about[key]) > 2000 for key in ("title", "description", "image_url")):
            raise HTTPException(400, "Invalid about section")
        if about["image_url"] and not about["image_url"].startswith("/uploads/"):
            raise HTTPException(400, "Invalid image URL")
        validate_careers(content, user["site_id"])
        for key, required in (("locations", ("name", "address", "hours")), ("menu", ("name", "description", "price", "category"))):
            if not isinstance(content[key], list) or len(content[key]) > 200:
                raise HTTPException(400, "Invalid list")
            for item in content[key]:
                if not isinstance(item, dict) or any(not isinstance(item.get(field), str) or len(item[field]) > 500 for field in required):
                    raise HTTPException(400, "Invalid item")
                if key == "menu" and item.get("image_url", "") and not str(item["image_url"]).startswith("/uploads/"):
                    raise HTTPException(400, "Invalid image URL")
                if key == "locations" and (not isinstance(item.get("image_url", ""), str) or (item.get("image_url") and not item["image_url"].startswith("/uploads/"))):
                    raise HTTPException(400, "Invalid image URL")
        domain = str(content["custom_domain"]).strip().lower()
        if domain and not DOMAIN_RE.fullmatch(domain):
            raise HTTPException(400, "Invalid domain")
        content["custom_domain"] = domain
        with connect() as con:
            con.execute("UPDATE sites SET content=? WHERE id=?", (json.dumps(content), user["site_id"]))
        return site_payload(get_site(user["site_id"]))

    @app.post("/api/client/publish")
    def publish(request: Request):
        user = require(request, "client")
        try:
            with connect() as con:
                row = con.execute("SELECT content FROM sites WHERE id=?", (user["site_id"],)).fetchone()
                domain = json.loads(row["content"]).get("custom_domain", "") or None
                con.execute("""UPDATE sites SET published=1,published_content=content,custom_domain=?,
                    domain_active=CASE WHEN COALESCE(custom_domain,'')=COALESCE(?,'') THEN domain_active ELSE 0 END
                    WHERE id=?""", (domain, domain, user["site_id"]))
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            raise HTTPException(400, "Domain already in use")
        return {"published": True}

    @app.post("/api/client/unpublish")
    def unpublish(request: Request):
        user = require(request, "client")
        with connect() as con:
            con.execute("UPDATE sites SET published=0 WHERE id=?", (user["site_id"],))
        return {"published": False}

    @app.post("/api/client/upload")
    async def upload(request: Request, file: UploadFile = File(...)):
        user = require(request, "client")
        data = await file.read(5_000_001)
        signatures = {".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",), ".webp": (b"RIFF",)}
        suffix = Path(file.filename or "").suffix.lower()
        if len(data) > 5_000_000 or suffix not in signatures or not any(data.startswith(s) for s in signatures[suffix]):
            raise HTTPException(400, "Upload a PNG, JPG, or WebP image under 5 MB")
        if suffix == ".webp" and data[8:12] != b"WEBP":
            raise HTTPException(400, "Invalid WebP")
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
        if not re.fullmatch(r"[a-f0-9]{32}\.(?:png|jpg|jpeg|webp)", filename):
            raise HTTPException(404, "Image not found")
        row = get_site(site_id)
        user = current_user(request)
        if not row or (not row["published"] and (not user or user["site_id"] != site_id)):
            raise HTTPException(404, "Image not found")
        path = upload_dir / str(site_id) / filename
        if not path.is_file():
            raise HTTPException(404, "Image not found")
        return FileResponse(path)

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
            try:
                if date.fromisoformat(data.date) < date.today():
                    raise ValueError()
            except ValueError:
                raise HTTPException(400, "Invalid date")
            if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", data.time):
                raise HTTPException(400, "Invalid time")
            booking_id = con.execute("""INSERT INTO bookings(site_id,name,email,phone,date,time,guests,note)
                VALUES(?,?,?,?,?,?,?,?) RETURNING id""", (row["id"], data.name.strip(), data.email.strip(), data.phone.strip(),
                data.date, data.time, data.guests, data.note.strip())).fetchone()["id"]
        return {"id": booking_id, "status": "pending"}

    def render_site(request, row, site_override=None, is_preview=False):
        site = site_override or site_payload(row, live=not is_preview)
        social_links = [{"key": key, "label": SOCIAL_LABELS[key], "url": entry["url"]} for key, entry in site["social_links"].items()
                        if key in SOCIAL_LABELS and entry["enabled"] and entry["url"]]
        categories = list(dict.fromkeys(item["category"] or "Other" for item in site["menu"]))
        page = request.query_params.get("page", "home")
        if page not in ("home", "about", "promotions", "menu", "locations", "careers", "book"):
            page = "home"
        today = date.today().isoformat()
        visible_promotions = [offer for offer in site["promotions"] if offer["title"].strip() and
                              (is_preview or ((not offer["starts_on"] or offer["starts_on"] <= today) and
                                              (not offer["ends_on"] or today <= offer["ends_on"])))]
        if is_preview and site["promotion_enabled"] and not visible_promotions:
            visible_promotions = [{"title": "Your promotion", "description": "Add your offer in Website Info.",
                                   "image_url": "", "button_label": "", "button_url": "", "starts_on": "", "ends_on": ""}]
        visible_promotions = [{**offer, "date_label": promotion_date_label(offer)} for offer in visible_promotions]
        navigation_links = []
        if site["about_enabled"]:
            navigation_links.append(("about", "About"))
        if site["promotion_enabled"] and visible_promotions:
            navigation_links.append(("promotions", "Promotions"))
        navigation_links.extend((("menu", "Menu"), ("locations", "Locations")))
        if site["career_enabled"]:
            navigation_links.append(("careers", "Careers"))
        if site["booking_enabled"]:
            navigation_links.append(("book", "Book a table"))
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
        return TEMPLATES.TemplateResponse(request, (get_template_pack(row["template"]) or get_template_pack(DEFAULT_TEMPLATE_KEY))["site_template"], {"site": site, "categories": categories, "promotions": visible_promotions,
                                                            "navigation_links": navigation_links,
                                                            "social_links": social_links, "is_preview": is_preview, "current_page": page, "palette": palette})

    @app.get("/preview", response_class=HTMLResponse)
    def preview(request: Request):
        user = require(request, "client")
        return render_site(request, get_site(user["site_id"]), is_preview=True)

    @app.post("/api/client/preview", response_class=HTMLResponse)
    async def live_preview(request: Request):
        user = require(request, "client")
        data = await request.json()
        if not isinstance(data, dict) or set(data) - set(DEFAULT_SITE):
            raise HTTPException(400, "Invalid preview content")
        row = get_site(user["site_id"])
        site = {**site_payload(row), **data}
        site["category_view"] = "tabs"
        if "promotion" in data and "promotions" not in data and not site["promotions"]:
            site["promotions"] = legacy_promotion_items(site["promotion"])
            if "promotion_enabled" not in data:
                site["promotion_enabled"] = bool(site["promotions"])
        validate_plan_content(row, site)
        validate_promotions(site, user["site_id"])
        validate_careers(site, user["site_id"])
        if site["career_style"] not in ("cards", "list", "poster") or not isinstance(site["career_poster_url"], str) or (site["career_poster_url"] and (not UPLOAD_URL_RE.fullmatch(site["career_poster_url"]) or not site["career_poster_url"].startswith(f"/uploads/{user['site_id']}/"))):
            raise HTTPException(400, "Invalid preview career poster")
        if not isinstance(site["contact_email"], str) or (site["contact_email"] and (len(site["contact_email"]) > 254 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}", site["contact_email"]))):
            raise HTTPException(400, "Invalid preview contact email")
        validate_social_links(site)
        if site["theme"] not in ("warm", "modern", "bold", "custom") or any(
            not isinstance(site[key], str) or not COLOR_RE.fullmatch(site[key])
            for key in ("brand_color", "background_color")
        ):
            raise HTTPException(400, "Invalid preview colors")
        if any(not isinstance(site[key], str) or (site[key] and not COLOR_RE.fullmatch(site[key])) for key in ("card_color", "nav_color", "sidebar_color", "footer_color", "hero_color", "menu_card_color", "location_card_color", "promotion_card_color", "career_card_color")) or any(type(site[key]) is not int or not 0 <= site[key] <= 100 for key in ("card_opacity", "nav_opacity")) or any(site[key] is not None and (type(site[key]) is not int or not 0 <= site[key] <= 100) for key in ("menu_card_opacity", "location_card_opacity", "promotion_card_opacity", "career_card_opacity", "footer_opacity", "sidebar_opacity")):
            raise HTTPException(400, "Invalid preview surfaces")
        if site["hero_background_mode"] not in ("solid", "gradient"):
            raise HTTPException(400, "Invalid preview hero background mode")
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
        if site["menu_orientation"] not in ("", "portrait", "landscape") or (site["menu_source"] == "upload" and site["menu_orientation"] == "landscape" and site["menu_style"] == "flip"):
            raise HTTPException(400, "Invalid preview menu orientation")
        if site["menu_style"] not in ("list", "flip", "category", "single") or (site["menu_style"] == "single" and site["menu_source"] != "upload"):
            raise HTTPException(400, "Invalid preview menu style")
        if not isinstance(site["menu_source_selected"], bool):
            raise HTTPException(400, "Invalid preview menu source selection")
        site["name"] = site.get("business_name") or row["name"]
        return render_site(request, row, site_override=site, is_preview=True)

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
