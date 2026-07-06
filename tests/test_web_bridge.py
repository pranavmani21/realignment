"""Web bridge tests — a full game through the queues, no server needed.

The main thread plays the browser's part: it reads the outbox and answers
prompts, while the engine runs in the session's worker thread. Every message
that would cross the wire is audited for the [HIDDEN] canary — the same
cardinal-rule enforcement as test_secrecy_invariants, extended to the web.
"""

import json
import queue
import random

import pytest

from realignment.config import GameConfig
from realignment.engine import GameEngine
from realignment.players.random_player import RandomPlayer
from realignment.web.bridge import GameSession, SeatNotifier, WebHumanPlayer

NAMES = ["nova", "vex", "mira", "juno", "rook", "cass"]


def play_through(session: GameSession) -> list[dict]:
    """Act as the browser: answer every prompt until game_over arrives."""
    messages = []
    while True:
        try:
            msg = session.outbox.get(timeout=30)
        except queue.Empty:
            pytest.fail("bridge went silent before game_over")
        messages.append(msg)
        if msg["type"] == "game_over":
            return messages
        if msg["type"] != "prompt":
            continue
        view, kind = msg["view"], msg["kind"]
        others = [p for p in view["living_players"] if p != view["you"]]
        if kind == "night":
            session.inbox.put({"action": "pass"})
        elif kind == "flip":
            session.inbox.put({"target": view["you"]})
        elif kind == "statement":
            session.inbox.put({"statement": "I see everything.",
                               "claimed_role": None, "accused": None})
        elif kind == "vote":
            session.inbox.put({"target": others[0]})


def make_session(seed: int) -> GameSession:
    session = GameSession(human_seat="nova")
    players = {}
    for i, name in enumerate(NAMES):
        if name == "nova":
            players[name] = WebHumanPlayer(name, session)
        else:
            players[name] = SeatNotifier(
                RandomPlayer(name, random.Random(seed + i)), session)
    engine = GameEngine(GameConfig(), players, random.Random(seed))
    session.start(engine, seed=seed, model=None)
    return session


def test_full_game_over_the_bridge():
    messages = play_through(make_session(seed=7))
    types = [m["type"] for m in messages]
    assert types[0] == "hello"
    assert types[-1] == "game_over"
    assert "state" in types and "prompt" in types
    roster = messages[-1]["roster"]
    assert len(roster) == 6
    assert all({"player", "role", "faction", "alive"} <= set(r) for r in roster)


def test_no_hidden_canary_crosses_the_wire():
    # 20 seeded games: nothing engine-internal may reach the browser.
    for seed in range(20):
        messages = play_through(make_session(seed))
        wire = json.dumps(messages)
        assert "[HIDDEN]" not in wire, f"seed {seed} leaked hidden log to the web"


def test_thinking_only_in_public_phases():
    # A per-seat indicator outside council/vote would leak who holds a power
    # (only the Agent is prompted during realignment).
    for seed in range(10):
        messages = play_through(make_session(seed))
        for msg in messages:
            if msg["type"] == "thinking":
                assert msg["phase"] in ("council", "vote"), (
                    f"seed {seed}: thinking indicator during {msg['phase']}")


def test_malformed_action_degrades_safely():
    session = GameSession(human_seat="nova")
    players = {}
    for i, name in enumerate(NAMES):
        if name == "nova":
            players[name] = WebHumanPlayer(name, session)
        else:
            players[name] = RandomPlayer(name, random.Random(i))
    engine = GameEngine(GameConfig(), players, random.Random(3))
    session.start(engine, seed=3, model=None)

    while True:
        msg = session.outbox.get(timeout=30)
        if msg["type"] == "game_over":
            break
        if msg["type"] != "prompt":
            continue
        # Garbage in — the bridge must fall back, the engine must keep going.
        session.inbox.put({"nonsense": True, "target": 42})
