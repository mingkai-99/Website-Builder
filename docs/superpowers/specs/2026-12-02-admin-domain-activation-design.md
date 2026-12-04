# Admin domain activation design

## Intent
After a Premium customer enters a domain, publishes the site, and configures DNS, a SiteGenie admin should be able to activate that domain with one action. The customer remains responsible for changing their DNS provider's records. An activation failure must leave the domain pending and explain the next step.

## Current state and constraint
The existing Activate domain endpoint only sets `domain_active=1`. The staging app service runs as `sitegenie-staging` with `NoNewPrivileges=true` and `ProtectSystem=strict`; it cannot edit Nginx or run Certbot. Nginx is shared with Waybia, so automation must only manage SiteGenie customer hostnames. Staging and production must use their own configured public IPv4, app port, paths, and certificate contact.

## Approaches
1. **Recommended: narrow host helper.** The app verifies the request and queues a domain. A separately installed privileged helper checks the domain's A record, writes only a dedicated SiteGenie Nginx site, obtains an HTTPS certificate, tests the route, and reports success or a precise failure. The app marks the domain active only after success. This preserves the current Nginx setup and the app's restricted service permissions, but requires a one-time host installation.
2. **Replace the proxy with an automatic certificate proxy.** This could simplify certificates, but would change the shared proxy serving Waybia and has a larger rollout risk.
3. **Run Certbot from the web app.** This would require broadening the app's privileges and is rejected on the shared droplet.

## Customer and admin flow
1. Customer saves a custom domain and publishes. SiteGenie shows its pending status and DNS instructions.
2. Admin selects **Check & activate**. The server rejects an unpublished site, missing domain, duplicate domain, invalid or reserved hostname, DNS A records that do not point only to this deployment's configured public IPv4, or stale AAAA records when this deployment has no IPv6 route.
3. The app submits a request to the helper. The admin UI shows progress: checking DNS, setting up HTTPS, testing, or active. Repeated clicks do not launch overlapping work; retry is available after failure.
4. The helper creates or updates only that customer's SiteGenie Nginx configuration, validates the Nginx configuration before reload, obtains and installs a certificate using HTTP validation, and checks that HTTPS serves that customer's published `/s/<slug>` page. If a step fails, it records the error and leaves `domain_active=0`; any partially created site remains isolated from Waybia and can be retried.
5. On HTTPS success the helper atomically activates the domain in PostgreSQL only if the site is still published with the same slug and domain. This completes even if the admin closes the page. The staging acceptance test also checks `https://<domain>/` after activation. The admin UI only displays progress and the live outcome.

The first local implementation may leave a previously activated Nginx hostname and certificate installed when a customer changes or unpublishes their domain. The old hostname no longer routes to a published site, but host cleanup is an operational follow-up before large-scale customer onboarding.

## Boundaries and verification
No customer DNS API access is requested. The helper must validate every hostname and reject existing Nginx hostnames it does not own. It must use fixed command arguments, dedicated SiteGenie paths, and root-owned install files; no shell interpolation from a domain value. Tests should cover wrong DNS, unpublished or changed domain, duplicate requests, failed certificate issuance, failed Nginx check, successful activation, and retry. Local tests can exercise the workflow and helper with controlled command runners; the real certificate and routing check must happen on staging with a disposable domain before customer use.
