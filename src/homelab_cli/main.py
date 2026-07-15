"""CLI for the homelab control plane.

Talks to the orchestrator's HTTP API only — it never talks to the agents
directly, and knows nothing about their individual wire protocols.
"""

from __future__ import annotations

import json
from typing import Optional

import httpx
import typer

app = typer.Typer(help="Homelab orchestrator CLI", no_args_is_help=True)
agent_app = typer.Typer(help="Talk to agents via the control plane")
app.add_typer(agent_app, name="agent")

DEFAULT_BASE = "http://127.0.0.1:8080"


def _client(base: str) -> httpx.Client:
    return httpx.Client(base_url=base, timeout=120.0)


@app.command("status")
def status(base_url: str = DEFAULT_BASE) -> None:
    """Show control-plane + per-agent health."""
    with _client(base_url) as client:
        r = client.get("/health")
        r.raise_for_status()
        typer.echo(json.dumps(r.json(), indent=2))


@app.command("events")
def events(
    limit: int = 50,
    type: Optional[str] = None,
    base_url: str = DEFAULT_BASE,
) -> None:
    params: dict[str, object] = {"limit": limit}
    if type:
        params["type"] = type
    with _client(base_url) as client:
        r = client.get("/events", params=params)
        r.raise_for_status()
        typer.echo(json.dumps(r.json(), indent=2))


@agent_app.command("list")
def agent_list(base_url: str = DEFAULT_BASE) -> None:
    with _client(base_url) as client:
        r = client.get("/agents")
        r.raise_for_status()
        typer.echo(json.dumps(r.json(), indent=2))


@agent_app.command("chat")
def agent_chat(
    name: str = typer.Argument(..., help="unifi | proxmox | truenas"),
    message: str = typer.Argument(...),
    base_url: str = DEFAULT_BASE,
    interactive: bool = typer.Option(
        True,
        "--interactive/--no-interactive",
        help="Prompt for follow-up answers when the agent needs human input",
    ),
) -> None:
    with _client(base_url) as client:
        payload = {"message": message}
        while True:
            r = client.post(f"/agents/{name}/chat", json=payload)
            r.raise_for_status()
            data = r.json()
            typer.echo(data.get("message", json.dumps(data, indent=2)))
            if not interactive or not data.get("needs_input"):
                break
            try:
                answer = typer.prompt("Your answer")
            except typer.Abort:
                typer.echo("Aborted.")
                break
            payload = {"message": answer, "context": {"session_id": data.get("session_id")}}


def main() -> None:
    app()


if __name__ == "__main__":
    main()
