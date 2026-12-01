# F&B Site Platform — First Build

## Intent
One application lets a super admin create restaurant clients, lets each client configure and publish a website, and lets customers view menus, locations, and optional booking requests.

## Scope
- Super admin account bootstrapped from environment variables; creates and reviews clients.
- Client account has an isolated dashboard, menu builder, business details, locations, booking requests, and publishing controls.
- Menu setup retains three primary styles: list, flipbook, categories. Each has small settings for photos and layout.
- Clients choose a left, centered, or sidebar header and may add promotion and careers sections.
- Public site uses client content at `/s/{slug}`. A saved custom domain can route by host when DNS points to the deployment.
- Uploaded logo and dish photos. Unpublished sites are private.
- Optional booking request form; client can confirm or decline requests. This is a request flow, not a capacity or availability engine.

## Calls made for the first build
- Python FastAPI, SQLite, server-rendered HTML, and local image storage.
- One restaurant per client account; one location may be entered initially, with support for multiple.
- Super admin sets an initial client password and shares it outside the app.
- Custom domain DNS and TLS setup are deployment operations; the app stores and routes the hostname.

## Deferred
Online payment, real-time table inventory, email/SMS notifications, self-service password reset, analytics, multi-user client teams, and production hosting.

## Approaches
- **Single multi-tenant app (chosen):** one deployment and database; simplest client onboarding and central maintenance.
- Separate deployment per restaurant: stronger physical separation but much higher operational cost.
- Integrate an external website builder: faster templating but awkward control over the guided menu setup and tenant workflow.
