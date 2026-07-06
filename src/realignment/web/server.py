"""FastAPI server — one page, one WebSocket per game.

Deliberately thin: rules live in the engine, sync/async plumbing in bridge.py.
This module only composes a game from the browser's lobby choices and pumps
the session's outbox into the socket.

Protocol (all JSON over the WebSocket):
  client -> server:  {"type": "new_game", "seed"?, "model"?, "bots"?, "spectate"?}
                     {"type": "action", "payload": {...}}   # answers a prompt
  server -> client:  hello / state / thinking / prompt / game_over / error
"""

import asyncio
import random
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from realignment.config import GameConfig
from realignment.engine import GameEngine
from realignment.llm.client import DEFAULT_MODEL, OllamaClient
from realignment.llm.prompts import PERSONAS
from realignment.players.llm_player import LLMPlayer
from realignment.players.random_player import RandomPlayer

from .bridge import GameSession, SeatNotifier, WebHumanPlayer

HUMAN_SEAT = "nova"
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="REALIGNMENT")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


def build_session(
    seed: int, model: str, bots: str, spectate: bool
) -> GameSession:
    """Compose a game the same way cli.py does, but seated at the bridge."""
    session = GameSession(human_seat=None if spectate else HUMAN_SEAT)
    rng = random.Random(seed)
    client = OllamaClient(model=model) if bots == "llm" else None
    players = {}
    for i, persona in enumerate(PERSONAS[:6]):
        if persona.name == session.human_seat:
            players[persona.name] = WebHumanPlayer(persona.name, session)
        elif bots == "random":
            # Practice mode: legal-but-mindless bots that answer instantly —
            # perfect for learning the UI without waiting on the LLM.
            players[persona.name] = SeatNotifier(
                RandomPlayer(persona.name, random.Random(seed + i)), session)
        else:
            players[persona.name] = SeatNotifier(
                LLMPlayer(persona.name, client, persona,
                          random.Random(seed + i)), session)
    engine = GameEngine(GameConfig(), players, rng)
    session.start(engine, seed=seed, model=model if bots == "llm" else None)
    return session


async def _pump(session: GameSession, ws: WebSocket) -> None:
    """Move messages from the engine thread's outbox onto the socket."""
    while True:
        message = await asyncio.to_thread(session.outbox.get)
        await ws.send_json(message)
        if message["type"] == "game_over":
            return


@app.websocket("/ws")
async def game_socket(ws: WebSocket) -> None:
    await ws.accept()
    session: GameSession | None = None
    pump: asyncio.Task | None = None
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "new_game":
                if session is not None:
                    session.abort()
                if pump is not None:
                    pump.cancel()
                bots = msg.get("bots", "llm")
                model = msg.get("model") or DEFAULT_MODEL
                if bots == "llm" and not OllamaClient(model=model).is_available():
                    await ws.send_json({
                        "type": "error",
                        "message": "Ollama server is not reachable — "
                                   "start it, or choose practice bots.",
                    })
                    continue
                seed = msg.get("seed")
                seed = int(seed) if seed not in (None, "") else random.randrange(1_000_000)
                session = build_session(
                    seed=seed, model=model, bots=bots,
                    spectate=bool(msg.get("spectate", False)))
                pump = asyncio.create_task(_pump(session, ws))
            elif msg.get("type") == "action" and session is not None:
                payload = msg.get("payload")
                if isinstance(payload, dict):
                    session.inbox.put(payload)
    except WebSocketDisconnect:
        pass
    finally:
        if session is not None:
            session.abort()
        if pump is not None:
            pump.cancel()
