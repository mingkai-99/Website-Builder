#!/usr/bin/env bash
# Complete only the Nginx stage after the app and database are running.
set -Eeuo pipefail

if [[ $EUID -ne 0 ]]; then
  echo 'Run this script with sudo.' >&2
  exit 1
fi

assets=/home/mingkai/sitegenie-staging-deploy
nginx_file=/etc/nginx/sites-available/sitegenie-staging
enabled_file=/etc/nginx/sites-enabled/sitegenie-staging

if [[ ! -f /etc/sitegenie-staging.env || ! -f /etc/systemd/system/sitegenie-staging.service ]] ||
   [[ -e $nginx_file || -e $enabled_file || -L $enabled_file ]] ||
   [[ ! -f $assets/nginx-sitegenie-staging.conf ]]; then
  echo 'The server is not in the expected app-ready, Nginx-pending state.' >&2
  exit 1
fi
systemctl is-active --quiet sitegenie-staging
curl -fsS http://127.0.0.1:8001/login -o /dev/null

install -m 0644 "$assets/nginx-sitegenie-staging.conf" "$nginx_file"
ln -s "$nginx_file" "$enabled_file"
nginx -t
systemctl reload nginx
curl -fsS -H 'Host: sitegenie-staging.citadelgroup.com.my' http://127.0.0.1/login -o /dev/null

echo 'SiteGenie Nginx route is active on HTTP. DNS and HTTPS remain.'
