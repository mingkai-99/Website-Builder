# SiteGenie staging on an existing Ubuntu droplet

This deployment uses a separate Linux account, systemd service, PostgreSQL database and role, upload directory, session key, and hostname. It shares the droplet's CPU, RAM, OS, and reverse proxy with other applications.

## Values to confirm

- Hostname: `sitegenie-staging.citadelgroup.com.my`
- Droplet IPv4: confirm `165.22.99.184` is still assigned
- PostgreSQL location: local or remote; set `DATABASE_URL` accordingly
- Existing reverse proxy and ports: check before enabling the Nginx example
- Source revision: deploy a committed revision containing the PostgreSQL changes, not an older `dev` checkout

## DNS

At the domain's authoritative DNS provider (currently Exabytes), create an explicit A record with host `sitegenie-staging`, value `165.22.99.184`, and TTL 300 seconds. This hostname currently inherits a wildcard A record pointing to `110.4.45.196`; an explicit record overrides that wildcard without changing other subdomains. Verify the droplet's public IPv4 before adding the record.

## Host setup

The droplet runs Ubuntu 24.04, Nginx, and PostgreSQL 16 locally. The `mingkai` account can connect over SSH but needs a password for `sudo`; the colleague who administers the droplet will run the privileged bootstrap. The source archive must be created from the GitHub `staging` branch, not the uncommitted local checkout. The script refuses to overwrite an existing SiteGenie installation or database.

After uploading the source archive as `/home/mingkai/sitegenie-staging-source.tar.gz` and this directory's service and Nginx files as `/home/mingkai/sitegenie-staging-deploy/`, the colleague can run `sudo bash /home/mingkai/sitegenie-staging-deploy/bootstrap-ubuntu.sh`. It prompts privately for the first admin password and creates a separate role, database, app account, service, and Nginx route. It leaves the existing Waybia site untouched. Inspect the script before running it; it changes system services and creates a database.

The first run stopped while creating the Python virtual environment because `python3.12-venv` was missing. The app account and source directory exist, but the database, environment file, service, and Nginx site do not. For this exact state, use `sudo bash /home/mingkai/sitegenie-staging-deploy/resume-after-venv.sh`. It installs the Ubuntu venv package, recreates only the incomplete SiteGenie virtual environment, and continues. It asks for a new admin password because the first attempt did not save one.

The resumed run created the database, environment file, and service, but stopped before adding the Nginx site. The app now answers on `127.0.0.1:8001`. For this exact state, use `sudo bash /home/mingkai/sitegenie-staging-deploy/finish-nginx.sh`. It adds only the new SiteGenie Nginx file and verifies its HTTP route. Do not rerun either full installer after the app exists.

1. Install Python 3.11 or newer, `python3-venv`, Nginx, PostgreSQL client tools, and Certbot's Nginx plugin.
2. Create system user `sitegenie-staging`, directory `/opt/sitegenie-staging/current` for a checked-out source revision, and writable directory `/var/lib/sitegenie-staging/uploads` owned by that user.
3. Create PostgreSQL role and database `sitegenie_staging`, with a unique password and ownership assigned to that role. Do not reuse another application's database or role. Keep PostgreSQL access restricted to the app host.
4. Create `/opt/sitegenie-staging/venv` and install `requirements.txt` in it. Place the source under `/opt/sitegenie-staging/current`, readable by the service account.
5. Copy `sitegenie-staging.env.example` to `/etc/sitegenie-staging.env`; set a real `DATABASE_URL`, `ADMIN_EMAIL`, and strong `ADMIN_PASSWORD`. Confirm `SITEGENIE_PUBLIC_IPV4` is the droplet's current public IPv4 before showing it in the customer's DNS instructions. Percent-encode special characters in the database password when placing it in the URL. Set root ownership and mode `0600`. Leave `TABLEFRONT_DEMO_ACCOUNTS=0`. The `DB_PATH` directory stores `session.key` even when PostgreSQL holds the database.
6. Install `sitegenie-staging.service` in `/etc/systemd/system/`, then run `sudo systemctl daemon-reload`, `sudo systemctl enable --now sitegenie-staging`, and `sudo systemctl status sitegenie-staging`. Check `journalctl -u sitegenie-staging` for startup errors. Confirm `curl -fsS http://127.0.0.1:8001/login -o /dev/null` succeeds.
7. Install the Nginx file under `/etc/nginx/sites-available/`, enable it under `sites-enabled/`, run `sudo nginx -t`, and reload Nginx. This droplet already uses Nginx for `staging.waybia.com` on port 3000; do not change that server block.
8. Once DNS resolves to the droplet, issue a certificate for the hostname with Certbot and enable HTTPS. Verify automatic renewal. Open only SSH, HTTP, and HTTPS publicly; port 8001 stays bound to localhost. The app sets secure cookies through `COOKIE_SECURE=1`.

## Verify and operate

- Check the HTTPS `/login` page, sign in using the staging admin account, upload an image, and publish a test site. Confirm this does not alter data in any other deployment.
- Before testing a customer domain on staging, confirm the droplet's public IPv4 and the `sitegenie-staging.citadelgroup.com.my` A record both match `SITEGENIE_PUBLIC_IPV4` in the existing `/etc/sitegenie-staging.env`. The example currently uses `165.22.99.184`; update the existing environment file if necessary and restart only `sitegenie-staging`. Check the Premium builder shows that same A-record value and a 300-second TTL. The **Approve & activate** worker will configure the customer's Nginx site and certificate after its DNS points to this IP.
- For the **Approve & activate** automation, first deploy the committed revision containing `scripts/provision_custom_domains.py` and the three `sitegenie-domain-provision` systemd units. Add `SITEGENIE_DOMAIN_ACTIVATION_DIR`, `SITEGENIE_CERT_EMAIL`, `SITEGENIE_UPSTREAM`, and `SITEGENIE_ACME_ROOT` from the environment example to the existing `/etc/sitegenie-staging.env`, using a real certificate contact email. Confirm Certbot and its automatic renewal timer are installed. Then the droplet administrator runs `sudo bash /opt/sitegenie-staging/current/deploy/staging/install-domain-provisioner.sh` once. The installer checks Nginx, creates separate request and ACME directories, installs only SiteGenie's worker units, and restarts only the SiteGenie app. It does not touch Waybia's Nginx file.
- Test automation with a **disposable domain** that points only to the staging IP. Have the client publish the public SiteGenie review link, open **Review site** in the admin table, click **Approve & activate**, and watch DNS check, HTTPS setup, and testing. Confirm `https://<domain>/` shows the site and the certificate is valid. Publish a later client edit and confirm it appears on the domain without another approval. Check `journalctl -u sitegenie-domain-provision.service` and `certbot renew --dry-run`; a failed check must leave the domain pending. Do not use a customer domain until this real staging test passes.
- Back up the `sitegenie_staging` database plus `/var/lib/sitegenie-staging/uploads` and `/var/lib/sitegenie-staging/session.key`. Test restoring them into an isolated database and directory.
- For customer-owned hosting, set `SITEGENIE_API_BASE` to this app's actual public HTTPS origin, back up `/var/lib/sitegenie-staging/deploy_keys/`, and follow `deploy/customer/README.md`. The customer's droplet and DNS are separate from this staging host; do not run the customer setup script here.
- Deploy subsequent updates from a pinned Git revision, install any changed dependencies, then restart only `sitegenie-staging`. Review `systemctl status` and `journalctl` after restart.
- On a 2 GB droplet, check memory and swap usage with the existing services running before adding background workers or larger PostgreSQL settings.
