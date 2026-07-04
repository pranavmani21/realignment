"""Shared test helpers: a scriptable player and a standard 6-seat game factory."""

import random
from collections import deque

import pytest

from realignment.config import GameConfig
from realignment.engine import GameEngine
from realignment.models import (
    AgentFlip,
    Faction,
    PassAction,
    Role,
    StatementAction,
    VoteAction,
)
from realignment.players import Player, RandomPlayer

NAMES = ["nova", "vex", "mira", "juno", "rook", "cass"]

# A convenient fixed deal: one of each role, factions 3/3.
STANDARD_ASSIGNMENT = {
    "nova": (Role.SEER, Faction.AZURE),
    "vex": (Role.AGENT, Faction.CRIMSON),
    "mira": (Role.CLEANER, Faction.AZURE),
    "juno": (Role.ANCHOR, Faction.CRIMSON),
    "rook": (Role.MIRROR, Faction.AZURE),
    "cass": (Role.FOOT_SOLDIER, Faction.CRIMSON),
}


class ScriptedPlayer(Player):
    """Pops queued actions per decision type; falls back to safe defaults.

    Defaults: pass at night, flip/vote the first living non-self player,
    say nothing much at council.
    """

    def __init__(self, player_id, night=(), flips=(), statements=(), votes=()):
        super().__init__(player_id)
        self.night = deque(night)
        self.flips = deque(flips)
        self.statements = deque(statements)
        self.votes = deque(votes)

    def _first_other(self, view):
        return next(p for p in view.living_players if p != view.you)

    def choose_night_action(self, view):
        return self.night.popleft() if self.night else PassAction()

    def choose_flip_target(self, view):
        if self.flips:
            return self.flips.popleft()
        return AgentFlip(target=self._first_other(view))

    def make_statement(self, view):
        if self.statements:
            return self.statements.popleft()
        return StatementAction(statement="No comment.")

    def vote(self, view):
        return self.votes.popleft() if self.votes else VoteAction(target=self._first_other(view))


def make_engine(players=None, config=None, seed=0, assignment=STANDARD_ASSIGNMENT):
    """Engine with ScriptedPlayers (or given players) and a fixed deal."""
    if players is None:
        players = {name: ScriptedPlayer(name) for name in NAMES}
    engine = GameEngine(config or GameConfig(), players, random.Random(seed))
    engine.setup(assignment)
    return engine


def make_random_engine(seed, config=None):
    """Engine with 6 seeded RandomPlayers and a random deal."""
    rng = random.Random(seed)
    players = {name: RandomPlayer(name, rng) for name in NAMES}
    engine = GameEngine(config or GameConfig(), players, rng)
    engine.setup()
    return engine


@pytest.fixture
def engine():
    return make_engine()
