# OpenAI VM Access MCP

Connect ChatGPT to a disposable Debian VM through OpenAI Secure MCP Tunnel. Inspect files, run reviewed commands, use Chromium and see a real XFCE screenshot inline in chat.

**Every operator must create their own private plugin manually.** This project provides source code and local service definitions. There is no shared plugin, hosted backend, maintainer account, bundled tunnel ID or central enrolment service. The repository owner has no access to your VM through this project. You choose the OpenAI workspace, control the tunnel and can revoke access independently. Never send anyone your key or a plugin invite to complete setup.

> Treat access to this plugin as shell access to the guest. The desktop can open a terminal and execute commands outside the review queue. Use a disposable VM on a restricted network, with no production credentials, host mounts or personal sessions. Read [Security and teardown](SECURITY.md) before installation.

## Recovery and costs

See [Restore a fresh VM](RESTORE.md) for what Git preserves, the differences from the source deployment and the post-restore checks. For an existing installation, take a private backup before making changes. Never run this installer over a live deployment.

The tunnel forwards tool requests and results. The server makes no model inference calls. In one deployment, ChatGPT desktop control and screenshots worked without a paid API billing plan, with zero API credit and zero reported Platform spend during testing. That observation does not guarantee future pricing. ChatGPT limits and hosting costs still apply. See [costs](OPERATIONS.md).

## How it fits together

```mermaid
flowchart TD
    A["Your private ChatGPT plugin"] --> B["Your OpenAI tunnel"]
    C["nsx-relay · outbound HTTPS"] -->|Polls| B
    C --> D["FastMCP · loopback port 3001"]
    D --> E["Workspace and command queue"]
    D --> F["Private Unix socket"]
    F --> G["XFCE and Chromium on Xvfb"]
```

The relay initiates the connection. No inbound port forwarding, public web server, domain or VNC listener is needed. Tool inputs and results, including screenshots, pass through OpenAI. A private VM does not make these conversations local.

## 1. Prepare a fresh VM

Use Debian 13 with systemd. A starting allocation of 2–4 vCPUs, 4–8 GiB RAM and 20 GiB disk is reasonable for desktop use. Give the guest Internet access for updates and the relay, then isolate it from your management network. Take a snapshot first.

Before installing, check that your ChatGPT workspace offers **Add custom MCP server** and the **Tunnel** connection option. You also need permission to create or manage a tunnel in your own OpenAI Platform organization. Availability depends on plan, workspace policy and region. See [OpenAI prerequisites](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/).

## 2. Create your own tunnel

In [Platform tunnel settings](https://platform.openai.com/settings/organization/tunnels), create a dedicated tunnel and associate only the organization and workspace you intend to use. Generate a runtime key with the minimum permissions specified by the [Secure MCP Tunnel guide](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/). Have the ID and runtime key ready for the local installer. Keep them out of Git, chats and the agent desktop.

## 3. Install from an independent root console

Start on a fresh amd64 or arm64 guest with a trusted, root-controlled checkout. Save a VM snapshot. Review the wrapper, Python manager, units and dependencies before running them. Do not execute root setup from an agent-writable workspace.

```bash
apt-get update
apt-get install -y git ca-certificates
git clone https://github.com/n3ptune-cpu/openai-vm-access-mcp.git
cd openai-vm-access-mcp
bash install.sh
```

Enter your tunnel ID and hidden runtime key when prompted. The installer stores them in /etc/dev-vm-tunnel/runtime.env (root, mode 0600). A successful install starts and enables the stack immediately. It does not create, share or publish a plugin.

- Creates llm-user with the claude group, separate nsx-mcp and nsx-relay service accounts, workspace ACLs and request/result directories. No sudo access or login passwords are granted.
- Installs Python, Git, Go, Node.js/npm, Rust/Cargo, C/C++, Clang, CMake, Ninja, XFCE, Chromium and the two Python environments. Optional tools such as pnpm and Fastfetch are separate.
- Downloads [tunnel-client v0.0.23](https://github.com/openai/tunnel-client/releases/tag/v0.0.23), checks the Linux ZIP against the architecture-specific SHA-256 pinned in manage.py and extracts the standard client and notices. This setup uses the outbound polling client. It does not launch a Cloudflare tunnel.
- Installs the policy, approval helper, systemd units and readiness check. Checks account IDs, file permissions, boot settings, local MCP image capture and relay readiness. A screenshot is taken and discarded during the test.

| Command | Purpose |
| --- | --- |
| `bash install.sh --install` | Default. Refuses existing service identities and conflicting paths. |
| `bash install.sh --check` | Check health without reinstalling. Older deployments get a limited service and local screenshot check. |
| `bash install.sh --repair` | Reapply the current checkout, rebuild missing components and recreate missing managed identities using recorded IDs. |
| `bash install.sh --upgrade` | Apply an operator-reviewed newer checkout to a completed managed installation. Keeps policy and credentials. |
| `bash install.sh --uninstall` | Stop and disable services, retire installed code and remove the active credential file. Keeps user data and private backups. |

**Before maintenance**, save work, finish jobs and resolve outstanding requests. Repair, upgrade and removal ask for typed confirmation and interrupt desktop and tunnel sessions. These modes require the installer record created by this release. They refuse to take ownership of an older or unrelated VM. See [restore and maintenance](RESTORE.md).

```bash
bash install.sh --check
ss -ltn | grep ':3001'
```

Expect a loopback listener and PNG dimensions of 1280 × 800. The desktop starts on demand and exits after 15 minutes without socket requests. If XFCE asks, select its default panel. A successful local check cannot confirm your ChatGPT access list.

## 4. Manually create your private ChatGPT plugin

**Each operator performs this step in their own account or authorized workspace.** Installing the VM does not grant anyone ChatGPT access.

1. Open [ChatGPT Plugins](https://chatgpt.com/plugins) on the web. Use the same workspace you selected for the tunnel. If required, enable developer mode through the workspace's custom app settings.
2. Choose **Add custom MCP server**. In older interfaces look under Settings → Apps → Create. Give it a local name such as Dev VM.
3. Choose **Tunnel** and select your own tunnel. The local FastMCP example has no application-level OAuth. Choose the matching authentication option only for a private, single-operator setup where workspace restrictions and the tunnel control access. Never expose this unauthenticated listener publicly.
4. Review the discovered tools and their permissions. Install privately for yourself. Do not publish a shared plugin or add the repository maintainer. If your workspace requires admin approval, involve your own administrator.
5. Start a new chat, select the plugin and ask it to list the workspace. Then try the screenshot prompt below. For iPhone, finish registration on the web first, then open a fresh chat in the app with the same account and workspace.

[Official connection and refresh instructions](https://developers.openai.com/plugins/deploy/connect-chatgpt/)

## 5. Try it

> Use show_desktop_screenshot to display the Dev VM desktop here.

> Check the desktop, open a terminal, press F11, run uname -a and show me a fresh screenshot.

> Open https://example.com in the VM browser, report the page title and close the browser.

> Use request_command to run pwd. Then use request_command for printf review-test and wait for my local review.

The viewer returns PNG content for the model and registers an MCP Apps HTML resource for inline display. The widget includes actual-size and fullscreen controls. Host support varies. The older desktop_screen tool remains available for vision. No public image host is needed.

## Command review

Automatic review uses [policy.json](policy.json) together with the [worker](dev-vm-command-policy-worker). The root-owned worker checks requests and the approval utility checks auto decisions again. Development operations include selected Git commands, builds, Python scripts, tests and diagnostics. Direct git push, administrative commands and many shell expressions require review. The classifier contains additional rules, including exceptions for some literal diagnostic pipelines. The JSON always_require_approval list describes intent. The Python classifier determines actual behavior.

When request_command returns queued, poll get_command_result with the same ID. For approval_required, inspect the escaped command and directory from an independent root console. Choose one decision and type APPROVE or REJECT when prompted.

```bash
approve-dev-vm-command list
approve-dev-vm-command approve REQUEST_ID
# Or reject the request
approve-dev-vm-command reject REQUEST_ID
```

Requests expire after 30 minutes. Jobs run as llm-user in a transient systemd unit with a 30-minute runtime limit, no new privileges and a 64 KiB returned output cap. The queue directories are under /var/lib/dev-vm-command-runner. The policy worker handles jobs serially. Long jobs can delay subsequent requests. After editing /etc/dev-vm-command-runner/policy.json restart dev-vm-command-policy.service.

**This policy automates decisions for a trusted single operator.** Python scripts, build tools and the desktop can run arbitrary guest-user code. The policy cannot prevent all indirect actions. Read [Security](SECURITY.md) before enabling the relay.
