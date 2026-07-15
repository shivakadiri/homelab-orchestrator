"""Control plane HTTP API.

Control-plane + CLI only: no scheduler, upgrader, memory sync, or Temporal
workflows here (those live in the ``homelab`` monorepo). This app exposes
just enough surface to talk to the three agents: chat, status/health, and
the event feed.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from homelab_control.events import get_event_bus
from homelab_control.registry import AgentRegistry
from homelab_control.router import route_agent
from homelab_control.settings import get_settings


class ChatRequest(BaseModel):
    message: str
    context: dict[str, Any] = Field(default_factory=dict)


def create_app(registry: AgentRegistry | None = None) -> FastAPI:
    settings = get_settings()
    events = get_event_bus()
    registry = registry or AgentRegistry()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await events.emit_type(
            "agent.message",
            source="control_plane",
            target="system",
            payload={"status": "started"},
        )
        yield

    app = FastAPI(title="Homelab Control Plane", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        agent_health: dict[str, Any] = {}
        all_ok = True
        for item in registry.list():
            name = item["name"]
            try:
                h = await registry.get(name).health()
                agent_health[name] = h.model_dump()
                if not h.healthy:
                    all_ok = False
            except Exception as exc:  # noqa: BLE001
                all_ok = False
                agent_health[name] = {
                    "agent": name,
                    "healthy": False,
                    "details": {"error": str(exc), "url": item.get("url")},
                }
        return {"ok": all_ok, "agents": agent_health}

    @app.get("/agents")
    async def list_agents() -> list[dict[str, Any]]:
        return registry.list()

    async def _run_chat(name: str, body: ChatRequest) -> dict[str, Any]:
        try:
            agent = registry.get(name)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        await events.emit_type(
            "agent.call",
            source="control_plane",
            target=name,
            payload={"action": "chat", "routed": True},
        )
        result = await agent.run(body.message, body.context)
        payload = result.model_dump()
        payload.setdefault("agent", name)
        return payload

    @app.post("/chat")
    async def chat_auto(body: ChatRequest) -> dict[str, Any]:
        """Route message to an agent; UI should prefer this over /agents/{name}/chat."""
        available = [a["name"] for a in registry.list()]
        name = route_agent(body.message, body.context, available=available)
        return await _run_chat(name, body)

    @app.post("/agents/{name}/chat")
    async def chat(name: str, body: ChatRequest) -> dict[str, Any]:
        return await _run_chat(name, body)

    @app.get("/events")
    async def list_events(limit: int = 100, type: str | None = None) -> list[dict[str, Any]]:
        return [e.to_graph_edge() for e in events.recent(limit=limit, event_type=type)]

    @app.websocket("/ws/events")
    async def ws_events(ws: WebSocket) -> None:
        await ws.accept()
        for e in events.recent(limit=50):
            await ws.send_json(e.to_graph_edge())
        q = events.add_queue()
        try:
            while True:
                event = await q.get()
                await ws.send_json(event.to_graph_edge())
        except WebSocketDisconnect:
            pass
        finally:
            events.remove_queue(q)

    return app


app = create_app()


def main() -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "homelab_control.app:app",
        host=settings.control_host,
        port=settings.control_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
