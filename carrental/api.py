"""FastAPI wrapper:  uvicorn carrental.api:app --reload   (POST /chat, GET /health, GET /state/{id})"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .config import Clock, RUNTIME_DIR
from .data import Catalog
from .dialogue_manager import DialogueManager
from .services.mock_backend import MockBackend


class ChatIn(BaseModel):
    session_id: str
    message: str


def create_app(today: Optional[str] = None, store: Optional[str] = "default") -> FastAPI:
    app = FastAPI(title="Car Rental Assistant", version="1.0.0")
    clock = Clock(date.fromisoformat(today) if today else None)
    catalog = Catalog()
    store_path = None if store is None else Path(os.getenv("CARRENTAL_STORE", RUNTIME_DIR / "holds.json") if store == "default" else store)
    backend = MockBackend(catalog, clock, store_path)       # shared by all sessions
    sessions: dict[str, DialogueManager] = {}

    def get(sid: str) -> DialogueManager:
        if sid not in sessions:
            sessions[sid] = DialogueManager(backend=backend, catalog=catalog, clock=clock)
        return sessions[sid]

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/chat")
    def chat(body: ChatIn):
        bot = get(body.session_id)
        reply = bot.respond(body.message)
        return {"reply": reply, "state": bot.state.to_dict(), "tools": bot.turn_tools}

    @app.get("/state/{session_id}")
    def state(session_id: str):
        if session_id not in sessions:
            raise HTTPException(404, "unknown session")
        return sessions[session_id].state.to_dict()

    @app.delete("/state/{session_id}")
    def reset(session_id: str):
        sessions.pop(session_id, None)
        return {"status": "cleared"}

    return app


app = create_app(today=os.getenv("CARRENTAL_TODAY"))
