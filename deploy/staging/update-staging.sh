#!/usr/bin/env bash
# Update the WebCanvas staging app from a source archive. Run with sudo.
# Usage: sudo bash update-staging.sh /home/mingkai/pagearc-staging-<rev>.tar.gz
# Touches only WebCanvas staging paths and the sitegenie-staging service.
set -euo pipefail

archive=${1:?usage: sudo bash update-staging.sh <source-archive.tar.gz>}
app_root=/opt/sitegenie-staging
current=$app_root/current
service=sitegenie-staging

[[ $EUID -eq 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
[[ -f $archive ]] || { echo "Archive not found: $archive" >&2; exit 1; }
tar -tzf "$archive" requirements.txt asgi.py >/dev/null

backup=$app_root/backup-$(date +%Y%m%d-%H%M%S)
echo "Backing up $current to $backup"
cp -a "$current" "$backup"

echo 'Replacing source (uploads, database and env file are outside this directory)'
find "$current" -mindepth 1 -delete
tar -xzf "$archive" -C "$current"
chmod -R a+rX "$current"

echo 'Installing dependencies'
"$app_root/venv/bin/python" -m pip install --no-cache-dir -r "$current/requirements.txt"
runuser -u sitegenie-staging -- "$app_root/venv/bin/python" -c 'import fastapi, psycopg'

echo "Restarting $service"
systemctl restart "$service"
for _ in {1..30}; do
  if curl -fsS http://127.0.0.1:8001/login -o /dev/null; then
    echo "OK: staging is up. Rollback copy: $backup"
    exit 0
  fi
  sleep 1
done
echo "FAILED health check. Roll back: systemctl stop $service; rm -rf $current/*; cp -a $backup/. $current/; systemctl start $service" >&2
journalctl -u "$service" -n 30 --no-pager >&2
exit 1
