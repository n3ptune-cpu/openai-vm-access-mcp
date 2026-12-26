# Who can use this VM?

The source is public. Each deployment belongs to the operator who creates it. There is no shared ChatGPT installation, OAuth service, relay, telemetry endpoint or automatic update from this repository. A fork or clone by itself grants no access to another installation.

## Verify the access list

- In [ChatGPT Plugins](https://chatgpt.com/plugins), open your plugin's menu and inspect **Share plugin → Who has access**. Where available, choose **Only those invited** and remove all other users and groups. Exclude workspace link access and directory publication. For a legacy custom app, inspect the draft/published state and user assignments in workspace settings. A missing menu or directory search result does not prove privacy.
- In [Platform tunnel settings](https://platform.openai.com/settings/organization/tunnels), inspect associated organizations and workspaces, including any previous test workspace. Remove unnecessary associations after confirming the organization you need. Check who can use or manage tunnels in each relevant organization. Do not rely on an unlisted plugin or secrecy of a tunnel ID.
- Verify with an independent, non-authorized account if available. It should have no access. Never share a working connection just to test it.
- On the guest run `ss -ltn | grep ':3001'`. Expect only 127.0.0.1. Check for additional proxies, port forwards, VPN sharing and old tunnels. A loopback listener still accepts local guest clients.

See [plugin sharing](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt) and [tunnel permissions](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/).

## Shared desktop access

Sharing a desktop grants both controllers access to the same visible data and input focus, regardless of their separate chat histories. Use it only with trusted operators and an isolated guest. The worker uses the same local account and the existing Open Terminal display authority. It does not transfer an X cookie to the model. Screenshots can include any visible information. An idle MCP worker does not revoke access. To end sharing, run `bash desktop-mode standalone` from the trusted checkout and verify display :97.

## Trust boundary

This is a single-operator example. Anyone able to invoke the desktop tools can type shell commands. Command review applies only to request_command. The browser can reach whatever the VM can reach. Files, terminal text and screenshots may contain sensitive information or malicious instructions. Check the target window before typing. Never enter real credentials in the agent desktop.

Use an isolated guest with a dedicated firewall segment. Block management networks, other private systems and cloud metadata from the guest on IPv4 and IPv6. Allow only the DNS, updates, HTTPS and other destinations needed. Do not attach privileged containers, Docker sockets, SSH agents, shared folders or production data. Protect the hypervisor independently.

This example does not implement per-user authorization, a hardened filesystem sandbox or protection against hostile local processes. File checks reject basic traversal and symlinks but concurrent filesystem changes can race checks. Approved jobs and XFCE run as llm-user. The separate nsx-mcp account writes requests. A root worker launches restricted transient jobs and records results. Never grant llm-user, nsx-mcp or nsx-relay sudo. Automatic script and build execution implies guest shell access. Keep secrets in the separate relay service. Limit CPU, memory and disk on the VM. Snapshot before a session and reset afterwards.

## Emergency disconnect

From an independent VM administrator console, stop the relay first.

```bash
systemctl stop dev-vm-tunnel.service
systemctl disable --now dev-vm-stack.target nsx-view.socket
systemctl stop dev-vm-command-policy.service dev-vm-mcp.service nsx-view.service
```

Revoke the runtime key in Platform, remove the tunnel and remove or disable the ChatGPT connection. Removing a local plugin alone does not revoke a tunnel. If access was unexpected, preserve logs, review sessions, rotate any exposed credentials and rebuild from a trusted snapshot. For permanent removal, destroy the dedicated VM after exporting only the work you need.

Do not post secrets, unredacted logs, screenshots or tunnel configuration in public issues.
