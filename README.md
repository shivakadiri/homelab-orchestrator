# homelab-orchestrator

Control plane API and CLI for the homelab stack — **control plane + CLI
only**. It has no in-process agents and no shared `homelab_core` dependency;
everything it needs (event bus, settings, protocol DTOs, a secret-store
seam) is vendored under `src/homelab_control/`.

The control plane talks to three independently running agent services, one
per wire protocol:

| Agent     | Protocol                       | Client                                      | Default URL               |
|-----------|---------------------------------|----------------------------------------------|----------------------------|
| `unifi`   | bespoke JSON-over-HTTP          | `homelab_control.clients.unifi.RemoteAgentClient` | `http://127.0.0.1:8081` |
| `proxmox` | A2A (Agent2Agent) JSON-RPC       | `homelab_control.clients.proxmox.ProxmoxA2AClient` | `http://127.0.0.1:8082` |
| `truenas` | MCP (Model Context Protocol)     | `homelab_control.clients.truenas.TrueNASMcpClient` | `http://127.0.0.1:8083` |

## Run

```bash
uv sync
uv run homelab-control
```

The API listens on **port 8080** by default. Point it at your three running
agent services with env vars (or a `.env` file):

```bash
export CONTROL_PORT=8080
export UNIFI_AGENT_URL=http://192.168.1.10:8081
export PROXMOX_A2A_URL=http://192.168.1.11:8082
export TRUENAS_MCP_URL=http://192.168.1.12:8083
uv run homelab-control
```

## CLI

```bash
uv run homelab --help
uv run homelab status                                  # control-plane + per-agent health
uv run homelab agent list                               # registered agents
uv run homelab agent chat unifi "what VLANs exist?"     # chat with an agent
```

The CLI only ever talks to the orchestrator's HTTP API (default
`http://127.0.0.1:8080`, override with `--base-url`) — it never talks to the
agents directly.

## Tests

```bash
uv sync --extra dev
HOMELAB_SECRETS_BACKEND=memory uv run pytest -q
```

Every test gets an isolated `FakeSecretStore` and a fresh event bus via
autouse fixtures in `tests/conftest.py`. The orchestrator itself holds no
credentials — `HOMELAB_SECRETS_BACKEND=memory` is the only backend
implemented, since the control plane just proxies to already-running agent
services over HTTP/A2A/MCP.

## Layout

```
src/homelab_control/
  settings.py     # CONTROL_PORT, UNIFI_AGENT_URL, PROXMOX_A2A_URL, TRUENAS_MCP_URL
  events.py       # in-process event bus backing GET /events and /ws/events
  protocol.py     # AgentResult, Health, MonitorJob, MonitorResult, AgentClient
  secrets.py      # secret-store seam (memory backend only)
  registry.py     # AgentRegistry: name -> protocol-specific client
  app.py          # FastAPI app: /health, /agents, /agents/{name}/chat, /events
  clients/
    unifi.py      # RemoteAgentClient (bespoke HTTP)
    proxmox.py    # ProxmoxA2AClient (A2A JSON-RPC over HTTP)
    truenas.py    # TrueNASMcpClient (MCP streamable HTTP, HTTP fallback)
src/homelab_cli/
  main.py         # typer CLI: status, agent list, agent chat
```
