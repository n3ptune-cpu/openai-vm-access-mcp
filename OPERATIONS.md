# Operations and costs

## What could cost money?

| Component | Check |
| --- | --- |
| Local Python MCP and XFCE | This code makes no OpenAI inference requests. Hosting, power, storage and bandwidth remain your costs. |
| ChatGPT | Subscription, shared usage allowance and applicable credits depend on plan and workspace. Check Settings → Usage and billing settings. |
| Secure MCP Tunnel | OpenAI documents permissions, a runtime key and rate limits. The linked guide gives no separate price per screenshot or idle hour. Verify your terms before budgeting for continuous use. |
| Separate API clients | Responses API calls using remote MCP incur model token charges. OpenAI documents no additional per-tool-call fee for the MCP tool. This is separate from ChatGPT billing. |
| Other services | A command or browser session can trigger charges on services you authorize. Keep paid credentials out of the guest. |

Check [Platform usage](https://platform.openai.com/usage) for the right organization, project and period. Compare billing records after a test and allow for reporting delays. A zero model-token count does not establish a contractual tunnel price.

Sources: [ChatGPT and API billing](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform), [shared usage](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits), [MCP API pricing](https://developers.openai.com/api/docs/guides/tools-connectors-mcp/), [tunnel limits](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/).

## Design notes

The repository includes the live approval worker, command runner, policy and graphical service code. See [recovery notes](RESTORE.md) for normalized paths and service changes. A readiness check waits for the local port before launching the relay. The relay and desktop use separate accounts. The relay key stays outside the workspace.

The viewer pairs image content with a tool-specific HTML resource and passes PNG data to the widget. This duplicates image bytes, so a larger display or complex image may hit serialized response limits. The default resolution is 1280 × 800. The desktop socket starts Xvfb on display 97 with Xauthority and TCP disabled. Chromium runs visibly in that session using Playwright and the system Chromium sandbox.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| Tools absent after editing the server | Restart dev-vm-mcp, then open the custom connection on ChatGPT web, select Refresh and start a fresh chat. Check that show_desktop_screenshot appears. |
| Model sees an image but chat shows none | Explicitly request show_desktop_screenshot. Check the resource MIME type with smoke.py. Test on web to distinguish client rendering from capture problems. |
| Tunnel cannot connect after boot | Check dev-vm-mcp first, then the relay environment file, outbound HTTPS and tunnel associations. The local URL must end in /mcp. |
| XFCE fails to start | Check nsx-view.socket and nsx-view.service logs, display 97 availability and installed X11 packages. |
| Browser fails | Check Chromium sandbox support and Playwright compatibility. Keep sandboxing enabled. |
| Command pending | Review the original ID from a separate administrator console. Do not submit the command twice. |
| File inaccessible from XFCE | Inspect getfacl on the workspace and the file. Some uploads intentionally create owner-only files. Grant only the specific access required. |

```bash
systemctl status dev-vm-mcp dev-vm-tunnel nsx-view.socket --no-pager
journalctl -u dev-vm-mcp -u nsx-view -u dev-vm-tunnel -n 50 --no-pager
```

## Updating and rolling back

Snapshot the guest. Inspect changes locally. Preserve account remapping, the policy and unit paths in install.sh. Never copy numeric IDs from the example onto another system. Keep the environment file outside the checkout. Restart affected services, run smoke.py and refresh the ChatGPT connection. If checks fail, stop the relay and restore the snapshot. Rotate any credentials that may have been exposed. There is no automatic updater.

## Test coverage

The unit tests use temporary directories and a simulated screenshot. They check traversal rejection, a binary transfer, command decisions and MCP widget registration. The smoke check exercises the live HTTP server, widget resource and PNG capture. Neither test checks your ChatGPT sharing permissions or UI rendering. Run both before relying on a new deployment.
