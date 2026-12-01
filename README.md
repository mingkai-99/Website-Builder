# Tablefront

A first working version of a multi-client F&B website platform.

## What it includes

- Super admin login and restaurant account creation
- Separate client login and a template builder for theme, header, main, about, promotions, menu, locations, booking, careers, and footer layout
- Basic and Premium plans assigned when an admin creates a restaurant: Basic offers preset themes and the header, main, about, menu, locations, and footer sections; Premium unlocks custom theme, promotions, booking, careers, and custom domains
- Three coordinated visual themes plus a Custom colors option for brand and page background colors, and three hero compositions, with sample food photography in the preview
- Dish menu layouts for lists and categories; uploaded menus can scroll, turn as facing pages, or show one portrait or landscape page at a time with arrows
- Optional promotions with announcement, image banner, and offer card layouts; up to six offers with images, buttons, and optional dates
- Three header layouts, a choice between section links and separate navigation pages, promotion banner, and careers section
- Side-by-side template choices and a live desktop/mobile preview of unsaved edits
- Backend support for menu items, optional dish pictures, restaurant details, logo, hero image, and multiple locations; wording and uploads are deferred from the current template setup screen
- Publishing at /s/<restaurant-slug>
- Optional table booking requests and a client inbox to confirm or decline them; restaurants can set a preferred advance notice in calendar days that warns guests without blocking enquiries
- Custom domain routing when the domain points to the deployment

The client builder stores theme and layout choices, navigation behavior, the menu's small settings, and Yes/No choices for booking and careers. The preview uses sample photography, branches, careers, and a booking form where applicable so those sections can be designed before real content is entered. Branch addresses, job details, wording, and uploads will be handled in a later content step.

## Run locally

Use Python 3.11 or newer and Node.js. On Windows, double-click `start.bat` or run `start-dev.ps1` in PowerShell. The launcher starts the FastAPI backend on port 8000 and a separate local web server on port 5174, each in its own window, then opens `http://127.0.0.1:5174/login`. The web server keeps the builder page and local assets available while the backend reloads or restarts. Preview requests reconnect when the backend returns; unsaved edits stay in the open tab, and Save now can be retried. The backend watches Python files and reloads automatically. To restart only the backend, close its window and run `start-dev.ps1` again; the web window stays open. Close both server windows to stop Tablefront. For local testing, the backend creates admin@gmail.com and client@gmail.com with password Test@1234.

To run manually, start these commands in separate PowerShell windows:

    cd C:\Project4
    python -m pip install -r requirements.txt
    $env:TABLEFRONT_DEMO_ACCOUNTS = "1"
    python -m uvicorn asgi:app --reload --port 8000

    cd C:\Project4
    node web/dev-server.mjs

Open http://127.0.0.1:5174/login. The initial admin account is created only when the database has no admin. Sign in, create a restaurant, then sign out and use its owner account. Data and uploads are stored under data/. The fixed test credentials are only for local development; use separate credentials before exposing the app publicly.

## PostgreSQL

The app requires PostgreSQL through `DATABASE_URL` or a PostgreSQL connection URL in `data/postgres-url.txt`; it will not create a new SQLite database when configuration is missing. The environment variable takes priority. The local connection file is under `data/`, which is excluded from Git. Restart the backend after changing it. An explicit `db_path` passed to `create_app()` continues to use SQLite for isolated tests and migration checks.

For an existing SQLite installation, stop the backend, back up `data/site.db`, create an empty PostgreSQL database, and run `python -m scripts.migrate_sqlite_to_postgres` with `DATABASE_URL` set. The migration preserves site, user, session, and booking IDs and refuses to write into a nonempty destination. Keep `data/uploads/` and `data/session.key` in place. Verify login, published pages, and enquiries before retiring the SQLite backup. To inspect the new database in pgAdmin 4, register the PostgreSQL server and open the Tablefront database.

For HTTPS deployments, set COOKIE_SECURE=1. Back up PostgreSQL with `pg_dump` and also back up `data/uploads/` and `data/session.key`. A custom domain needs DNS pointed at the deployment and TLS configured by the host. The client requests it in the builder; the super admin activates it after checking DNS and TLS.

## Tests

    python -m pytest -q
    node --check static/admin.js
    node --check static/builder.js
    node --check static/site.js
    node --test tests/test_dev_server.mjs

## Current limits

Booking is a request and manual confirmation workflow. It does not check table capacity or send email/SMS. The app is intended as a functional first build; before public production use, add rate limits, password reset, email validation, image processing, audit logs, and managed deployment/backups.
