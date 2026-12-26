#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $(id -u) == 0 ]] || { echo 'Run as root inside a fresh disposable Debian VM'; exit 1; }
for name in nsx-mcp nsx-relay llm-user dev-mcp; do
    if id "$name" >/dev/null 2>&1; then echo "Existing user $name. Restore to a clean VM."; exit 1; fi
done
for dest in /opt/nsx-dev-vm /etc/dev-vm-{command-runner,tunnel} /var/lib/dev-vm-command-runner /usr/local/sbin/{approve-dev-vm-command,dev-vm-command-policy-worker} /home/llm-user /srv/nsx-workspace /etc/systemd/system/{dev-vm-*,nsx-view.*}; do
    if [[ -e "$dest" || -L "$dest" ]]; then echo "Existing path $dest"; exit 1; fi
done
if getent group claude >/dev/null; then echo 'Existing execution group'; exit 1; fi
apt-get update
apt-get install -y --no-install-recommends python3-venv acl xfce4 xfce4-terminal dbus-x11 xvfb xauth x11-utils xdotool scrot chromium chromium-sandbox fonts-dejavu-core ca-certificates git curl make
groupadd claude
useradd -m -g claude -s /bin/bash llm-user
for name in nsx-mcp nsx-relay; do
    useradd --system --user-group --home-dir "/var/lib/$name" --shell /usr/sbin/nologin "$name"
done
base=/opt/nsx-dev-vm
queue=/var/lib/dev-vm-command-runner
install -d -m 0755 "$base" "$base/tunnel" /srv/nsx-workspace "$queue" /etc/dev-vm-command-runner
install -d -m 0700 /etc/dev-vm-tunnel
install -d -o nsx-mcp -g nsx-mcp -m 0700 "$queue/requests-v2"
install -d -o root -g nsx-mcp -m 0750 "$queue/results-v2"
install -d -m 0770 -o llm-user -g claude /home/llm-user/workspace
setfacl -m u:nsx-mcp:rwx,d:u:nsx-mcp:rwx,d:u:llm-user:rwx,d:o::--- /home/llm-user/workspace
install -m 0644 server.py view.py "$base/"
install -m 0755 wait "$base/"
install -m 0644 policy.json /etc/dev-vm-command-runner/
for file in approve-dev-vm-command dev-vm-command-policy-worker; do
    install -m 0755 "$file" "/usr/local/sbin/$file"
    sed -i -e "s/^REQUEST_UID = .*/REQUEST_UID = $(id -u nsx-mcp)/" \
           -e "s/^RESULT_GID = .*/RESULT_GID = $(id -g nsx-mcp)/" "/usr/local/sbin/$file"
done
python3 -m venv "$base/venv"
python3 -m venv "$base/browser-env"
"$base/venv/bin/pip" install -r requirements.txt
"$base/browser-env/bin/pip" install -r browser-requirements.txt
install -m 0644 units/* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now nsx-view.socket
systemctl start dev-vm-mcp.service dev-vm-command-policy.service
"$base/wait"
echo 'Local services started. Complete README tunnel setup before enabling boot startup.'
