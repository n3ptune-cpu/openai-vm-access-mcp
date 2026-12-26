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
| Dependencies | Direct MCP and Playwright version pins. Reinstall platform packages and verify the installed tunnel client's flags. The previous installation contained tunnel-client release files labelled v0.0.21. |

## Keep these outside Git

- Store the VM firewall rules, hypervisor configuration, application data and workspace in a separate private backup. A snapshot on the same host alone does not cover disk loss.
- Keep service overrides and tunnel configuration in an encrypted operator-controlled backup. On the original VM the two protected files are /etc/systemd/system/dev-vm-mcp.service.d/99-nsx-protected.conf and /etc/systemd/system/dev-vm-tunnel.service.d/99-nsx-protected.conf. These can contain private identifiers. Do not paste their contents into an issue.
- Preserve other software you rely on separately, including language toolchains and optional CLI tools. The installer prepares the MCP stack. Policy entries do not install the programs they allow.
- Do not restore pending requests, previous results, caches, browser sessions, tunnel credentials from an untrusted backup or old virtual environments. Generate new credentials when appropriate.

## Recovery drill

1. Build an isolated, clean VM. Keep the original relay running only if the replacement uses an independent test tunnel. Never have two machines polling the same tunnel during a restore.
2. Follow README steps 1–2. Check both the unit tests and the local screenshot smoke test before starting a relay. Verify with the following administrator commands.

```bash
systemctl is-active dev-vm-mcp dev-vm-command-policy nsx-view.socket
id nsx-mcp
grep -E '^(REQUEST_UID|RESULT_GID)' /usr/local/sbin/approve-dev-vm-command
getfacl /home/llm-user/workspace
systemctl cat dev-vm-mcp.service
```

3. Restore only reviewed workspace data while the relay is offline. Reapply ACLs as needed. Ensure the MCP user can access intended shared files through the service bind mount and that llm-user has no sudo privileges.
4. Follow README steps 3–4. The tunnel unit accepts the two environment variables from the root-only runtime file and explicitly sets the main HTTP channel. Verify the release supports the flags in the unit. The plaintext hop is restricted to local loopback. Keep the key and tunnel ID out of the checkout. Each independent operator must create their own plugin manually. For recovery in the same account, reuse your private plugin only after verifying the selected tunnel and refreshing tool metadata.
5. Ask for pwd via request_command. Confirm the result. Request printf review-test and reject it via the console. Poll the same ID for rejected. Repeat with a fresh ID and approve it. Confirm the output. Verify the interactive screenshot, then reboot and retest. Check the tunnel is private before restoring sensitive workloads.
6. If the replacement fails, stop its relay before switching back. Restore the previous VM from your private backup and verify credentials and network access.

## Scope of verification

The six source files were checked against VM SHA-256 values before sanitization. Tests exercise representative policy decisions, mocked command launch and rejection, tool registration, file transfer and path checks. The production viewer was tested separately. The complete clean-machine installer and relay have not been exercised end to end on a fresh VM.
