# Split Local Development Ports Implementation Plan

**Goal:** Keep the Tablefront builder available on port 5174 while its Python backend on port 8000 reloads or restarts.

**Architecture:** A dependency free Node server serves local `/static/` files and proxies application requests to the existing FastAPI backend. It caches the generic builder HTML after a successful request so refreshing during a short backend outage still opens the editor. The builder retains edits in memory and retries loading or previewing when the backend returns.

**Tech Stack:** Node 24 HTTP modules, existing FastAPI and PowerShell launchers.

## Tasks

- [x] Add `web/dev-server.mjs` with local static serving, backend proxy, cached builder HTML, and a health route. Test backend outage and recovery with a fake backend.
- [x] Make `static/builder.js` retry loading and previewing after backend 503 responses while preserving current edits. Check JavaScript syntax and API behavior.
- [x] Add a two window launcher and update `start.bat` and README to use ports 8000 and 5174. Verify both ports, preview recovery, and the existing Python suite.
