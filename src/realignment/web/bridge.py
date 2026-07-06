"""Bridge between the synchronous engine and the asynchronous web server.

The engine blocks inside run_game() waiting for each player's move; a web
server must never block. The bridge gives each side its own world:

    engine (worker thread)              server (asyncio event loop)
    ----------------------              ---------------------------
    WebHumanPlayer.vote(view)
      outbox.put(prompt)    --------->  websocket.send_json(...)
      inbox.get()  [blocks]
                            <---------  websocket.receive_json()
      returns VoteAction                  inbox.put(payload)

Both queues are thread-safe (queue.Queue), so neither side needs locks.
The engine thread is a daemon: if the browser vanishes mid-game, an abort
sentinel unblocks it and the thread exits quietly.

Secrecy note: SeatNotifier emits "thinking" indicators ONLY for council and
vote, where speaking order is public anyway. Night would leak mirror usage
(a second prompt) and realignment would out the Agent (the only seat that
gets prompted at all).
"""

import queue
import threading
from typing import Any

from pydantic import TypeAdapter, ValidationError

from realignment.engine import GameEngine, build_private_view
from realignment.models import (
    AgentFlip,
    NightAction,
    PassAction,
    Phase,
    PlayerId,
    PrivateView,
    StatementAction,
    VoteAction,
)
from realignment.players.base import Player

_NIGHT_ADAPTER = TypeAdapter(NightAction)
_ABORT = {"__abort__": True}


class GameAborted(Exception):
    """Raised inside the engine thread when the browser has gone away."""


class GameSession:
    """Owns one game: the engine thread and the two queues the server pumps."""

    def __init__(self, human_seat: PlayerId | None) -> None:
        self.human_seat = human_seat
        self.outbox: queue.Queue[dict] = queue.Queue()
        self.inbox: queue.Queue[dict] = queue.Queue()
        self.engine: GameEngine | None = None
        self.thread: threading.Thread | None = None

    # --- called from the asyncio side --------------------------------------

    def start(self, engine: GameEngine, seed: int, model: str | None) -> None:
        self.engine = engine
        engine.phase_hook = self._on_phase
        self.thread = threading.Thread(
            target=self._run, args=(seed, model), daemon=True)
        self.thread.start()

    def abort(self) -> None:
        """Unblock the engine thread so it can exit (browser disconnected)."""
        self.inbox.put(_ABORT)

    # --- engine thread ------------------------------------------------------

    def _run(self, seed: int, model: str | None) -> None:
        engine = self.engine
        engine.setup()
        self.send({
            "type": "hello",
            "players": list(engine.players),
            "you": self.human_seat,
            "seed": seed,
            "model": model,
        })
        self.send(self._state_message(engine.state.phase))
        try:
            engine.run_game()
        except GameAborted:
            return
        st = engine.state
        over = st.public_log[-1]  # run_game always ends with GameOver
        self.send({
            "type": "game_over",
            "winner": over.winner,
            "survivors": over.survivors,
            # True roster: public once the game ends, exactly like cli.py.
            "roster": [
                {"player": pid, "role": ps.role, "faction": ps.faction,
                 "alive": ps.alive}
                for pid, ps in st.players.items()
            ],
        })

    def send(self, message: dict) -> None:
        self.outbox.put(message)

    def prompt(self, kind: str, view: PrivateView) -> dict:
        """Ask the browser for a decision; blocks the engine thread until it answers."""
        self.send({"type": "prompt", "kind": kind,
                   "view": view.model_dump(mode="json")})
        payload = self.inbox.get()
        if payload.get("__abort__"):
            raise GameAborted
        return payload

    def _on_phase(self, state, phase: Phase) -> None:
        self.send(self._state_message(phase))

    def _state_message(self, phase: Phase) -> dict:
        st = self.engine.state
        msg: dict[str, Any] = {
            "type": "state",
            "round": st.round_number,
            "phase": phase.value,
            "living": st.living(),
            "public_log": [e.model_dump(mode="json") for e in st.public_log],
            "you": None,
        }
        if self.human_seat is not None:
            # Through the choke point, like every other view in the game.
            view = build_private_view(st, self.human_seat, [])
            msg["you"] = {
                "role": view.your_role,
                "faction": view.your_faction,
                "private_events": [
                    e.model_dump(mode="json") for e in view.your_private_events
                ],
            }
        return msg


class WebHumanPlayer(Player):
    """The human seat: every decision is a round-trip through the session queues.

    The browser builds the same JSON shapes Pydantic expects, so validation is
    one adapter call. Malformed input degrades to a safe action — the engine
    legality-checks everything again anyway.
    """

    def __init__(self, player_id: PlayerId, session: GameSession) -> None:
        super().__init__(player_id)
        self.session = session

    def choose_night_action(self, view: PrivateView) -> NightAction:
        payload = self.session.prompt("night", view)
        try:
            return _NIGHT_ADAPTER.validate_python(payload)
        except ValidationError:
            return PassAction()

    def choose_flip_target(self, view: PrivateView) -> AgentFlip:
        payload = self.session.prompt("flip", view)
        try:
            return AgentFlip.model_validate(payload)
        except ValidationError:
            return AgentFlip(target=view.you)  # self-flip is legal cover

    def make_statement(self, view: PrivateView) -> StatementAction:
        payload = self.session.prompt("statement", view)
        try:
            return StatementAction.model_validate(payload)
        except ValidationError:
            return StatementAction(statement="I abstain from comment.")

    def vote(self, view: PrivateView) -> VoteAction:
        payload = self.session.prompt("vote", view)
        try:
            return VoteAction.model_validate(payload)
        except ValidationError:
            others = [p for p in view.living_players if p != view.you]
            return VoteAction(target=others[0])


class SeatNotifier(Player):
    """Decorator around a bot: tells the UI whose turn it is — but only in
    phases where turn order is public. See the module docstring for why."""

    _PUBLIC_PHASES = (Phase.COUNCIL, Phase.VOTE)

    def __init__(self, inner: Player, session: GameSession) -> None:
        super().__init__(inner.player_id)
        self.inner = inner
        self.session = session

    def _notify(self, view: PrivateView) -> None:
        if view.phase in self._PUBLIC_PHASES:
            self.session.send({
                "type": "thinking",
                "player": self.player_id,
                "phase": view.phase.value,
            })

    def choose_night_action(self, view: PrivateView) -> NightAction:
        self._notify(view)
        return self.inner.choose_night_action(view)

    def choose_flip_target(self, view: PrivateView) -> AgentFlip:
        self._notify(view)
        return self.inner.choose_flip_target(view)

    def make_statement(self, view: PrivateView) -> StatementAction:
        self._notify(view)
        return self.inner.make_statement(view)

    def vote(self, view: PrivateView) -> VoteAction:
        self._notify(view)
        return self.inner.vote(view)
