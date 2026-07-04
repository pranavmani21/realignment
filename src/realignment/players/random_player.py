"""RandomPlayer — legal but mindless. Powers Rung 2: the engine is fully
testable with these before any AI exists. Deterministic under a seeded rng."""

import random

from realignment.models import (
    AgentFlip,
    CleanerArm,
    MirrorCopy,
    NightAction,
    PassAction,
    PlayerId,
    PrivateView,
    SeerPeek,
    StatementAction,
    VoteAction,
)

from .base import Player

_STATEMENTS = [
    "I have nothing to add.",
    "Someone here is lying.",
    "I trust nobody after that realignment.",
    "Let's not rush this vote.",
]


class RandomPlayer(Player):
    def __init__(self, player_id: PlayerId, rng: random.Random) -> None:
        super().__init__(player_id)
        self.rng = rng

    def _others(self, view: PrivateView) -> list[PlayerId]:
        return [p for p in view.living_players if p != view.you]

    def choose_night_action(self, view: PrivateView) -> NightAction:
        choice = self.rng.choice(view.legal_actions)
        others = self._others(view)
        if choice == "seer_peek" and others:
            return SeerPeek(target=self.rng.choice(others))
        if choice == "cleaner_arm":
            return CleanerArm(arm=self.rng.random() < 0.5)
        if choice == "mirror_copy" and others:
            return MirrorCopy(target=self.rng.choice(others))
        return PassAction()

    def choose_flip_target(self, view: PrivateView) -> AgentFlip:
        return AgentFlip(target=self.rng.choice(view.living_players))  # self allowed

    def make_statement(self, view: PrivateView) -> StatementAction:
        others = self._others(view)
        if others and self.rng.random() < 0.5:
            target = self.rng.choice(others)
            return StatementAction(statement=f"I suspect {target}.", accused=target)
        return StatementAction(statement=self.rng.choice(_STATEMENTS))

    def vote(self, view: PrivateView) -> VoteAction:
        return VoteAction(target=self.rng.choice(self._others(view)))
