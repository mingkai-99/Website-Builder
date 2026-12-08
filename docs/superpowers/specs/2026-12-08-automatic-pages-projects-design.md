# Automatic Cloudflare Pages projects

The client should be able to generate and upload a website without an admin creating a Pages project for each account. The user approved implementing the previously described first-upload creation and later-upload reuse flow locally.

## Approach

Keep the existing background publisher and Wrangler uploads. Before a Cloudflare upload without an explicit legacy project mapping, reserve a unique project name in the database, create its Direct Upload project through Cloudflare's API, and persist the returned Pages hostname. Reuse this assignment after restarts, failed uploads, and retries. A separate table scopes assignments by site and Cloudflare account. Provisioning uses the existing per-site deployment lock.

Alternatives: editing environment mappings per new client keeps the reported manual setup problem; deriving project names solely from slugs risks collisions and different installations sharing a destination. Persisted random names avoid those problems. Existing explicit environment mappings remain authoritative for compatibility.

## Constraints

Read-only status and preview requests must never create projects. Unpublish must not create a project. Missing credentials, permissions, quota, or local Wrangler must report failures and never report a live upload. Reserve the name before calling Cloudflare so interrupted creation can recover using the same name. Store and use the actual validated Pages hostname for website links and DNS. Basic and Premium use the same infrastructure flow. Local demo continues to make no external calls.

Implementation and mocked integration tests run locally only; no staging deployment or live Cloudflare project creation is authorized by this task. Cloudflare API: https://developers.cloudflare.com/api/resources/pages/subresources/projects/methods/create/
