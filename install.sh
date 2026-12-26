#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $(id -u) == 0 ]] || { echo 'Run as root inside a fresh disposable Debian VM'; exit 1; }
for name in dev-mcp dev-view dev-relay; do
    if id "$name" >/dev/null 2>&1; then echo "Existing user $name. Inspect before installing."; exit 1; fi
done
apt-get update
apt-get install -y --no-install-recommends chromium-sandbox python3-venv acl xfce4 xfce4-terminal dbus-x11 xvfb xauth x11-utils xdotool scrot chromium fonts-dejavu-core ca-certificates
for name in dev-mcp dev-view dev-relay; do
    useradd --system --user-group --create-home --home-dir "/var/lib/$name" --shell /usr/sbin/nologin "$name"
    chmod 0700 "/var/lib/$name"
done
install -d -m 0755 /opt/dev-mcp
install -d -m 0700 -o dev-mcp -g dev-mcp /srv/dev-workspace
setfacl -m u:dev-view:rwx,d:u:dev-view:rwx,d:u:dev-mcp:rwx,d:o::--- /srv/dev-workspace
install -m 0644 server.py commands.py view.py wait.py requirements.txt /opt/dev-mcp/
python3 -m venv /opt/dev-mcp/venv
/opt/dev-mcp/venv/bin/pip install -r /opt/dev-mcp/requirements.txt
install -m 0644 units/* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now dev-view.socket dev-mcp.service
python3 /opt/dev-mcp/wait.py
echo 'Local server ready. Configure the tunnel separately.'
