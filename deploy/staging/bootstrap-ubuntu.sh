#!/usr/bin/env bash
# Run once as root on the droplet after uploading the pinned staging archive.
set -Eeuo pipefail
umask 077

if [[ $EUID -ne 0 ]]; then
  echo 'Run this script with sudo.' >&2
  exit 1
fi

archive=/home/mingkai/sitegenie-staging-source.tar.gz
assets=/home/mingkai/sitegenie-staging-deploy
app_root=/opt/sitegenie-staging
data_root=/var/lib/sitegenie-staging
env_file=/etc/sitegenie-staging.env
service_file=/etc/systemd/system/sitegenie-staging.service
nginx_file=/etc/nginx/sites-available/sitegenie-staging

for file in "$archive" "$assets/sitegenie-staging.service" "$assets/nginx-sitegenie-staging.conf"; do
  [[ -f $file ]] || { echo "Missing $file" >&2; exit 1; }
done
for command in python3 psql runuser openssl nginx curl tar apt-get dpkg-query; do
  command -v "$command" >/dev/null || { echo "Missing command: $command" >&2; exit 1; }
done
if [[ -e $env_file || -e $service_file || -e $nginx_file || -e $app_root ]]; then
  echo 'A SiteGenie staging installation already exists; inspect it before rerunning.' >&2
  exit 1
fi
if runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_roles WHERE rolname='sitegenie_staging'" | grep -q 1; then
  echo 'PostgreSQL role sitegenie_staging already exists.' >&2
  exit 1
fi
if runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_database WHERE datname='sitegenie_staging'" | grep -q 1; then
  echo 'PostgreSQL database sitegenie_staging already exists.' >&2
  exit 1
fi

if ! dpkg-query -W -f='${Status}' python3.12-venv 2>/dev/null | grep -q 'install ok installed'; then
  apt-get update
  apt-get install -y python3.12-venv
fi

read -r -s -p 'Initial SiteGenie admin password: ' admin_password
printf '\n'
[[ -n $admin_password && $admin_password != *$'\n'* ]] || {
  echo 'Admin password cannot be empty or contain a newline.' >&2
  exit 1
}

useradd --system --user-group --home-dir "$data_root" --shell /usr/sbin/nologin sitegenie-staging
install -d -m 0755 "$app_root/current"
install -d -o sitegenie-staging -g sitegenie-staging -m 0750 "$data_root" "$data_root/uploads"
tar -xzf "$archive" -C "$app_root/current"
chmod -R a+rX "$app_root/current"
python3 -m venv "$app_root/venv"
"$app_root/venv/bin/python" -m pip install --no-cache-dir -r "$app_root/current/requirements.txt"
chmod -R a+rX "$app_root/venv"
runuser -u sitegenie-staging -- "$app_root/venv/bin/python" -c 'import fastapi, psycopg'

db_password=$(openssl rand -hex 24)
runuser -u postgres -- psql -v ON_ERROR_STOP=1 -c "CREATE ROLE sitegenie_staging LOGIN PASSWORD '$db_password'"
runuser -u postgres -- createdb --owner=sitegenie_staging sitegenie_staging

cat > "$env_file" <<EOF
DATABASE_URL=postgresql://sitegenie_staging:$db_password@127.0.0.1:5432/sitegenie_staging
DB_PATH=$data_root/site.db
UPLOAD_DIR=$data_root/uploads
COOKIE_SECURE=1
ADMIN_EMAIL=admin@gmail.com
ADMIN_PASSWORD=$admin_password
TABLEFRONT_DEMO_ACCOUNTS=0
EOF
chmod 0600 "$env_file"
unset admin_password db_password

install -m 0644 "$assets/sitegenie-staging.service" "$service_file"
systemctl daemon-reload
systemctl enable --now sitegenie-staging
ready=0
for _ in {1..30}; do
  if curl -fsS http://127.0.0.1:8001/login -o /dev/null 2>/dev/null; then ready=1; break; fi
  sleep 1
done
[[ $ready -eq 1 ]] || { echo 'SiteGenie did not become ready on port 8001.' >&2; exit 1; }

install -m 0644 "$assets/nginx-sitegenie-staging.conf" "$nginx_file"
ln -s "$nginx_file" /etc/nginx/sites-enabled/sitegenie-staging
nginx -t
systemctl reload nginx

echo 'SiteGenie staging is running locally on port 8001.'
echo 'Next: add the explicit DNS A record, then issue the HTTPS certificate with certbot --nginx.'
