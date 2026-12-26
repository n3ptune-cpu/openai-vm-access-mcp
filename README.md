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

Run the following from the VM administrator console. On Debian without sudo, use a root shell. Review the files before running them.

```bash
apt-get update
apt-get install -y git
git clone https://github.com/n3ptune-cpu/openai-vm-access-mcp.git
cd openai-vm-access-mcp
cat install.sh
bash install.sh
```

The one-time installer creates separate local accounts for MCP, the desktop and the relay. It installs root-owned code under /opt/nsx-dev-vm, creates /home/llm-user/workspace and starts the local server and desktop socket. It leaves the tunnel disabled. It cannot register a ChatGPT plugin. Existing service accounts cause the installer to stop. Use a fresh snapshot for another installation.

## 2. Verify locally before connecting ChatGPT

From the checkout, run these as an ordinary user with read access to the checkout. The smoke check starts a graphical session and discards the PNG after checking its header.

```bash
/opt/nsx-dev-vm/venv/bin/python -m unittest -v
/opt/nsx-dev-vm/venv/bin/python smoke.py
ss -ltn | grep ':3001'
```

Expect seven local tests, a PNG size of (1280, 800) and a listener on 127.0.0.1 only. The first screen may show XFCE starting. If prompted, select its default panel. The desktop starts on demand and exits after 15 minutes without socket requests. Save work to the workspace before that timeout.

## 3. Create a tunnel you own

1. Open [OpenAI Secure MCP Tunnel instructions](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/) and follow the Platform tunnel settings link while signed into **your own organization**. Create a dedicated tunnel and associate it only with your intended ChatGPT workspace.
2. Issue a dedicated runtime key with the minimum tunnel permissions required by your organization. Keep administrative credentials off the VM. Never put the key in chat, in Git or in the graphical session.
3. Download the matching Linux release from [openai/tunnel-client](https://github.com/openai/tunnel-client/releases/latest). Verify the release using the publisher's verification instructions. Extract the standard tunnel-client executable. The example uses its environment configuration and an HTTP MCP target.
4. From a separate administrator console, install the verified binary and create a private environment file. Replace the source path below with the path to the executable.

```bash
install -o root -g root -m 0755 /path/to/tunnel-client /opt/nsx-dev-vm/tunnel/tunnel-client
/opt/nsx-dev-vm/tunnel/tunnel-client run --help
touch /etc/dev-vm-tunnel/runtime.env
chown root:root /etc/dev-vm-tunnel/runtime.env
chmod 0600 /etc/dev-vm-tunnel/runtime.env
editor /etc/dev-vm-tunnel/runtime.env
```

Enter these two lines in the editor. Replace both placeholders locally. The service reads the file using systemd. Do not copy it into the repository.

```ini
CONTROL_PLANE_API_KEY=REPLACE_WITH_YOUR_RUNTIME_KEY
CONTROL_PLANE_TUNNEL_ID=REPLACE_WITH_YOUR_TUNNEL_ID
```

Start the relay and check for successful polling. Inspect logs locally and redact identifiers before sharing.

```bash
systemctl enable --now dev-vm-stack.target
systemctl status dev-vm-tunnel.service --no-pager
journalctl -u dev-vm-tunnel.service -n 25 --no-pager
```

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
