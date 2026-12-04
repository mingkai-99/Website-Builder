#!/usr/bin/env bash
# One-time installation after deploying the matching SiteGenie revision.
set -Eeuo pipefail

if [[ $EUID -ne 0 ]]; then
  echo 'Run this script with sudo.' >&2
  exit 1
fi

assets=/opt/sitegenie-staging/current/deploy/staging
data_root=/var/lib/sitegenie-staging
env_file=/etc/sitegenie-staging.env
for file in "$env_file" "$assets/sitegenie-domain-provision.service" "$assets/sitegenie-domain-provision.path" "$assets/sitegenie-domain-provision.timer" /opt/sitegenie-staging/current/scripts/provision_custom_domains.py; do
  [[ -f $file ]] || { echo "Missing $file" >&2; exit 1; }
done
for command in nginx certbot systemctl; do
  command -v "$command" >/dev/null || { echo "Missing command: $command" >&2; exit 1; }
done
for key in SITEGENIE_PUBLIC_IPV4 SITEGENIE_DOMAIN_ACTIVATION_DIR SITEGENIE_CERT_EMAIL SITEGENIE_UPSTREAM SITEGENIE_ACME_ROOT; do
  grep -q "^${key}=" "$env_file" || { echo "Add $key to $env_file before installing domain automation." >&2; exit 1; }
done
activation_dir=$(sed -n 's/^SITEGENIE_DOMAIN_ACTIVATION_DIR=//p' "$env_file" | tail -n 1)
acme_root=$(sed -n 's/^SITEGENIE_ACME_ROOT=//p' "$env_file" | tail -n 1)
upstream=$(sed -n 's/^SITEGENIE_UPSTREAM=//p' "$env_file" | tail -n 1)
cert_email=$(sed -n 's/^SITEGENIE_CERT_EMAIL=//p' "$env_file" | tail -n 1)
[[ $activation_dir == "$data_root/domain-activation" ]] || { echo 'SITEGENIE_DOMAIN_ACTIVATION_DIR must match the staging worker path.' >&2; exit 1; }
[[ $acme_root == /var/www/sitegenie-staging-acme ]] || { echo 'SITEGENIE_ACME_ROOT must match the staging ACME webroot.' >&2; exit 1; }
[[ $upstream == http://127.0.0.1:8001 ]] || { echo 'SITEGENIE_UPSTREAM must point to the staging app.' >&2; exit 1; }
[[ -n $cert_email && $cert_email != REPLACE_ME ]] || { echo 'Set a real SITEGENIE_CERT_EMAIL before installing.' >&2; exit 1; }
nginx -t
install -d -o sitegenie-staging -g sitegenie-staging -m 0750 "$activation_dir" "$activation_dir/requests" "$activation_dir/status"
install -d -o root -g root -m 0755 /var/www/sitegenie-staging-acme /var/www/sitegenie-staging-acme/.well-known /var/www/sitegenie-staging-acme/.well-known/acme-challenge
for unit in sitegenie-domain-provision.service sitegenie-domain-provision.path sitegenie-domain-provision.timer; do
  install -m 0644 "$assets/$unit" "/etc/systemd/system/$unit"
done
systemctl daemon-reload
systemctl enable --now sitegenie-domain-provision.path sitegenie-domain-provision.timer
systemctl restart sitegenie-staging
echo 'SiteGenie domain worker installed. Test with a disposable domain before customer use.'
