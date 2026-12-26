# Restore a fresh Debian 13 VM

This Git repository backs up the MCP application and its command policy. It is not a disk image. The source machine remains unchanged. The earlier minimal implementation is preserved at commit f0d1a8617a608d3f0e8f0d9046b72087eecd4daf.

## What was recovered

| Component | Recovery method |
| --- | --- |
| server.py | Live source with the machine-specific screenshot label removed |
| view.py, wait | Live desktop worker and loopback readiness helper |
| policy.json, approve-dev-vm-command, dev-vm-command-policy-worker | Copied from the deployment. The installer substitutes the actual nsx-mcp UID and GID when installing both scripts. Never deploy the raw numeric IDs by hand. |
| units | Live target, socket and service settings consolidated for a fresh VM. Two protected service overrides were unreadable. MCP and tunnel launch settings were reconstructed, including the loopback target and readiness check. |
| Browser | Separate root-owned virtual environment under /opt/nsx-dev-vm/browser-env instead of a home-directory environment |
| Dependencies | Direct MCP and Playwright version pins. The installer adds development packages and a checksum-pinned tunnel client. The previous installation contained tunnel-client release files labelled v0.0.21. |

## Keep these outside Git

- Store the VM firewall rules, hypervisor configuration, application data and workspace in a separate private backup. A snapshot on the same host alone does not cover disk loss.
- Keep service overrides and tunnel configuration in an encrypted operator-controlled backup. On the original VM the two protected files are /etc/systemd/system/dev-vm-mcp.service.d/99-nsx-protected.conf and /etc/systemd/system/dev-vm-tunnel.service.d/99-nsx-protected.conf. These can contain private identifiers. Do not paste their contents into an issue.
- Preserve other software you rely on separately, including language toolchains and optional CLI tools. The installer prepares the MCP stack. Policy entries do not install the programs they allow.
- Do not restore pending requests, previous results, caches, browser sessions, tunnel credentials from an untrusted backup or old virtual environments. Generate new credentials when appropriate.

## Recovery drill

1. Build an isolated, clean VM. Keep the original relay running only if the replacement uses an independent test tunnel. Never have two machines polling the same tunnel during a restore.
2. Follow README steps 1–3. Check both the unit tests and the local screenshot smoke test before starting a relay. Verify with the following administrator commands.

```bash
systemctl is-active dev-vm-mcp dev-vm-command-policy nsx-view.socket
id nsx-mcp
grep -E '^(REQUEST_UID|RESULT_GID)' /usr/local/sbin/approve-dev-vm-command
getfacl /home/llm-user/workspace
systemctl cat dev-vm-mcp.service
```

3. Restore only reviewed workspace data while the relay is offline. Reapply ACLs as needed. Ensure the MCP user can access intended shared files through the service bind mount and that llm-user has no sudo privileges.
4. Follow README step 4. The tunnel unit accepts the two environment variables from the root-only runtime file and explicitly sets the main HTTP channel. Verify the release supports the flags in the unit. The plaintext hop is restricted to local loopback. Keep the key and tunnel ID out of the checkout. Each independent operator must create their own plugin manually. For recovery in the same account, reuse your private plugin only after verifying the selected tunnel and refreshing tool metadata.
5. Ask for pwd via request_command. Confirm the result. Request printf review-test and reject it via the console. Poll the same ID for rejected. Repeat with a fresh ID and approve it. Confirm the output. Verify the interactive screenshot, then reboot and retest. Check the tunnel is private before restoring sensitive workloads.
6. If the replacement fails, stop its relay before switching back. Restore the previous VM from your private backup and verify credentials and network access.

## Maintenance on a managed VM

Use a separate root console outside the VM desktop. A record at /etc/dev-vm-command-runner/installer.json identifies managed accounts and their numeric IDs. Never fabricate a record to adopt a previous installation. For a legacy installation, use --check to inspect active units and local MCP capture, then migrate to a clean guest using the drill above.

1. Save work and take a VM snapshot. Inspect pending commands with `approve-dev-vm-command list`. Reject unwanted requests. Archive expired requests privately outside the queue while the stack is stopped. Do not replay old commands.
2. Keep the same checkout for repair. For upgrade, review upstream changes before updating the root-owned checkout to the desired revision. The installer never runs git pull automatically.
3. Run the desired mode. Repair and upgrade reapply the code, service definitions, packages and ACLs. The installed policy and runtime environment take precedence. Review policy.json changes manually. A missing runtime file triggers credential entry. A missing policy receives the repository default. If an account ID was reused, stop and resolve the conflict before retrying.
4. Check service logs and rerun --check. Refresh plugin metadata in ChatGPT after tool changes. For an interrupted fresh install with a valid record, use --repair. There is no automatic rollback. If recovery fails, stop the relay and restore the VM snapshot.

### Backup contents and removal

Before maintenance, the manager creates a private timestamped directory under /var/backups/dev-vm-mcp. It contains existing managed units, scripts, application files, relay executable, policy, account record and runtime environment. **These local copies contain secrets.** Never commit them. They omit the VM disk, workspaces, packages, Python environments, custom systemd overrides and external configuration. Keep a separate encrypted off-host backup. No automatic pruning is performed.

Uninstall moves the application directory into the backup, removes managed units and helpers, and deletes the active environment file. It retains accounts, group, ACLs, workspace, queues, policy, installer record and OS packages. Use --repair to redeploy with those identities and fresh credentials. Revoke the old runtime key on Platform and remove the private plugin when retiring the installation. Destroy the isolated guest if you need to remove all local state.

## Scope of verification

The original six source files were checked against VM SHA-256 values before sanitization. Run the automated tests from the checkout with `/opt/nsx-dev-vm/venv/bin/python -m unittest -v`. The lifecycle suite uses real temporary files and simulated system accounts, package commands, services and relay. The smoke check exercises MCP over loopback. A complete privileged restore on fresh Debian with a new tunnel still requires an end-to-end trial.
