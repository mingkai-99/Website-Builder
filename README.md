# webaas

webaas is the customer-facing name. Existing `sitegenie` hosting values and `SITEGENIE_*` environment settings remain supported for compatibility.

## Industry templates

When creating a client, the admin chooses both an industry template and a Basic or Premium plan. The F&B, Products, and Services templates share the builder and public page layouts. F&B keeps its menu and table reservations. Products starts with a three-column product catalog and has no booking form. Services starts with a list of services; Premium clients can enable appointment enquiries. Service entries may include a duration. Booking and appointment forms prepare a WhatsApp message for the visitor to send; the business confirms requests in WhatsApp.

A first working version of a multi-client website platform for F&B, product catalogs, and service businesses.

## What it includes

- Super admin login and client account creation with an industry template and plan
- Separate client login and a shared template builder for theme, header, main, about, promotions, catalog, locations, booking or appointments, careers, and footer layout
- Basic and Premium plans assigned when an admin creates a restaurant: Basic offers preset themes and the header, main, about, menu, locations, and footer sections; Premium unlocks custom theme, promotions, booking, careers, video, and several About sections. Both plans can enter a custom domain and publish
- Three coordinated visual themes plus a Custom colors option for brand and page background colors, and three hero compositions, with sample food photography in the preview
- Dish menu layouts for lists and categories; uploaded menus can scroll, turn as facing pages, or show one portrait or landscape page at a time with arrows
- Uploaded menus include an Enlarge menu reader with whole-page screen fit, side navigation arrows, compact floating controls, and 1–4× zoom, pinch zoom and dragging. Left/right arrows change pages, Shift + arrow keys pan, and Escape closes the reader at the original browsing position.
- Optional promotions with announcement, image banner, and offer card layouts; up to six offers with images, buttons, and optional dates
- Three header layouts, a choice between section links and separate navigation pages, promotion banner, and careers section
- Side-by-side template choices and a live desktop/mobile preview of unsaved edits
- Backend support for menu items, optional dish pictures, restaurant details, logo, hero image, and multiple locations; wording and uploads are deferred from the current template setup screen
- Publishing at /s/<restaurant-slug>
- Optional table booking enquiries through WhatsApp; restaurants can set a preferred advance notice in calendar days that warns guests without blocking enquiries
- Custom domain routing when the domain points to the deployment

The client builder stores theme and layout choices, navigation behavior, the menu's small settings, and Yes/No choices for booking and careers. The preview uses sample photography, branches, careers, and a booking form where applicable so those sections can be designed before real content is entered. Branch addresses, job details, wording, and uploads will be handled in a later content step.

## Run locally

Use Python 3.11 or newer and Node.js. On Windows, double-click `start.bat` or run `start-dev.ps1` in PowerShell. The launcher starts the FastAPI backend on port 8000 and a separate local web server on port 5174 in separate visible terminal tabs or windows, then opens `http://127.0.0.1:5174/login`. Keep those terminals open while using the app. Close the backend terminal to stop the backend, or close both server terminals to stop the whole app. Server output and errors remain visible in their terminals. The web server keeps the builder page and local assets available while the backend reloads or restarts. Preview requests reconnect when the backend returns; unsaved edits stay in the open tab, and Save now can be retried. The backend watches application Python files and reloads automatically using a bounded worker restart on Windows. Virtual environments, uploaded files, temporary files, and tests are excluded. Run `./start-dev.ps1 -Restart` to restart the backend while keeping the web server running. A running webaas backend is recognized by its current name or the legacy SiteGenie name. An unresponsive backend is restarted only after its process identity is verified as belonging to this project. For a foreground backend that you can stop with Ctrl+C, run `./start-dev.ps1 -Backend -NoBrowser`. For local testing, the backend creates admin@gmail.com and client@gmail.com with password Test@1234.

To run manually, start these commands in separate PowerShell windows:

    cd C:\Project4
    python -m pip install -r requirements.txt
    $env:TABLEFRONT_DEMO_ACCOUNTS = "1"
    python -m uvicorn asgi:app --reload --port 8000

    cd C:\Project4
    node web/dev-server.mjs

Open http://127.0.0.1:5174/login. The initial admin account is created only when the database has no admin. Sign in, create a restaurant, then sign out and use its owner account. Data and uploads are stored under data/. The fixed test credentials are only for local development; use separate credentials before exposing the app publicly.

The local launcher reads the staging DNS destination from `deploy/staging/sitegenie-staging.env.example` unless `SITEGENIE_PUBLIC_IPV4` is already set. Restart the backend after changing this value. The builder's URL / DNS record step on both plans always displays the A record type, destination IPv4, and 300-second TTL. Entering a custom domain completes the Name field and enables the copy button. For a manual backend launch, set `SITEGENIE_PUBLIC_IPV4` to the deployment's confirmed public IPv4 before starting Python (for example, `$env:SITEGENIE_PUBLIC_IPV4 = "165.22.99.184"` in PowerShell). If the value is missing or invalid, the builder asks the customer to contact the admin rather than showing a destination. This local display does not change DNS or configure HTTPS.

## PostgreSQL

The app requires PostgreSQL through `DATABASE_URL` or a PostgreSQL connection URL in `data/postgres-url.txt`; it will not create a new SQLite database when configuration is missing. The environment variable takes priority. The local connection file is under `data/`, which is excluded from Git. Restart the backend after changing it. An explicit `db_path` passed to `create_app()` continues to use SQLite for isolated tests and migration checks.

For an existing SQLite installation, stop the backend, back up `data/site.db`, create an empty PostgreSQL database, and run `python -m scripts.migrate_sqlite_to_postgres` with `DATABASE_URL` set. The migration preserves site, user, session, and booking IDs and refuses to write into a nonempty destination. Keep `data/uploads/` and `data/session.key` in place. Verify login, published pages, and enquiries before retiring the SQLite backup. To inspect the new database in pgAdmin 4, register the PostgreSQL server and open the configured database.

For HTTPS deployments, set COOKIE_SECURE=1. Back up PostgreSQL with `pg_dump` and also back up `data/uploads/` and `data/session.key`. A custom domain needs DNS pointed at the deployment. The client publishes a public webaas review link at `/s/<restaurant-slug>`; the admin opens that link, then selects **Approve & activate**. A separately installed host worker checks DNS, provisions Nginx and HTTPS, tests the published site, and only then activates the domain. Later client publishes on the same approved domain need no new approval; changing the domain requires activation again. Without the worker, activation reports that automation is unavailable; see `deploy/staging/README.md` for installation and a real-domain test.

## Tests

The publishing flow has five steps: preview, save address, upload and connect, DNS, and HTTPS. For Cloudflare hosting, a successful upload automatically registers the saved custom domain with the assigned Pages project. A connection failure appears within the upload step with a retry action; no separate admin handoff is required. DNS and HTTPS checks follow registration. Websites without a custom domain can use their Pages address directly.

The local launcher enables `SITEGENIE_LOCAL_DEMO=1` for this flow. Upload automatically simulates domain connection, and DNS/HTTPS checks are simulated without external requests. Website buttons open local copies. Demo progress survives refresh and is invalidated outside demo mode. Production does not enable this flag. To test real local integrations, set `SITEGENIE_LOCAL_DEMO=0` before starting the local launcher.

    python -m pytest -q
    node --check static/admin.js
    node --check static/builder.js
    node --check static/site.js
    node --test tests/test_dev_server.mjs

## Current limits

Booking is a request and manual confirmation workflow. It does not check table capacity or send email/SMS. The app is intended as a functional first build; before public production use, add rate limits, password reset, email validation, image processing, audit logs, and managed deployment/backups.

## Publishing and hosting

Publish runs in the background and the builder shows its progress: *Preparing your website files* → *Sending your website to the web* → *Live*. The previous version stays online until the new one is fully sent, and a failed update reports the error and keeps the old version. Each publish builds a static copy of the published site (kept as the last three releases in `data/releases/<site id>/`, or `RELEASE_DIR`), then hands it to the configured hosting provider. Admins can download the latest copy from the client table (**Download files**).

The admin chooses one **Hosting provider** per client. Existing clients and API callers that omit the choice remain on webaas. Cloudflare Pages is implemented for the first trial; Hostinger remains a selectable placeholder and reports that publishing is not configured.

### Cloudflare Pages setup

1. The first **Generate & upload website** automatically creates a separate **Direct Upload** Pages project for each Cloudflare client, with production branch `main`. The unique project name and actual Pages hostname are saved in the database and reused after later uploads, failed uploads, and server restarts. A reserved name lets interrupted project creation recover without creating a second destination.
2. Install the Wrangler CLI on the publishing server and make `wrangler` available on `PATH` (or set `WRANGLER_BIN` to its executable path).
3. Set `CLOUDFLARE_ACCOUNT_ID` and a `CLOUDFLARE_API_TOKEN` with Cloudflare Pages Edit permission as server secrets. Do not put the token in the client form or repository. Restart webaas after changing these settings.
4. `CLOUDFLARE_PROJECTS_JSON` is optional. Existing entries such as `{"kopi":"sitegenie-kopi"}` keep using those projects; clients without an entry are provisioned automatically. Database assignments are scoped to the Cloudflare account. Back up the database to preserve them.
5. Publish the client site. The admin list and client publish status show the Pages test URL after a successful upload. Check the actual Pages URL before connecting a client domain.
6. For a client domain on either plan, enter the `www` address in the builder and point its CNAME to the Pages hostname shown there. The admin selects **Approve & activate**; webaas attaches the domain through the Pages API and checks its validation status. Share the custom domain only after the status becomes active.

Cloudflare sites with booking or appointment enquiries must have a WhatsApp number before publishing. The exported form opens a prefilled, unsent WhatsApp message and makes no request to webaas. The visitor must tap **Send**; the business confirms the enquiry in WhatsApp.

If Cloudflare credentials, project permissions, account capacity, or Wrangler are unavailable, publishing builds a downloadable release and a webaas review link, then reports the external deployment as failed. Retry **Generate & upload website** after the admin resolves the problem. An upload error does not overwrite the previous Pages deployment. Automatically created projects use the actual `pages.dev` hostname returned by Cloudflare for website links and DNS instructions. Explicit legacy mappings continue to infer their hostname from the configured project name.

Local demo mode (`SITEGENIE_LOCAL_DEMO=1`) still simulates uploads and creates no Cloudflare projects. Local tests cover real integration behavior with mocked Cloudflare and Wrangler calls. To use the real integration locally, configure credentials and Wrangler and run with `SITEGENIE_LOCAL_DEMO=0`.

For legacy webaas clients, `HOSTING_PROVIDER` continues to choose the server's local publishing path:

- `sitegenie` (default): webaas serves the published site itself, so nothing is uploaded.
- `folder`: copies each release into `HOSTING_FOLDER/<site slug>/` (swapped in only after the copy completes). Point a web server such as nginx at that folder, or sync it to a host.

Hostinger deployment and domain activation are deferred. Its setup option remains for planning, but it cannot publish externally yet.

## Custom domain setup

Customers on both plans enter their website address in the builder's **URL & website status** step. The builder shows plain-language steps: add one DNS record at the domain provider, redirect the bare domain to `www`, then wait for the admin to activate HTTPS. Set `SITEGENIE_CNAME_TARGET` to the hostname customers should point their `www` CNAME at (for example the staging or Cloudflare-fronted hostname). If it is unset, the builder falls back to an A record using `SITEGENIE_PUBLIC_IPV4`. Customer-owned droplet hosting has been removed.

For sites served by webaas itself, `SITEGENIE_API_BASE` can record WhatsApp attempts as `started`, and sites without a WhatsApp number keep the existing webaas booking endpoint. Static exports do not call either endpoint.
