"""HumanPlayer — you, at the table, through the terminal.

Builds the exact same Pydantic actions the bots produce, from rich prompts.
Receives only a PrivateView, like every other player.
"""

from realignment.models import (
    AgentFlip,
    CleanerArm,
    MirrorCopy,
    NightAction,
    PassAction,
    PlayerId,
    PrivateView,
    Role,
    SeerPeek,
    StatementAction,
    VoteAction,
)
from realignment.ui.console import ConsoleRenderer

from .base import Player


class HumanPlayer(Player):
    def __init__(self, player_id: PlayerId, renderer: ConsoleRenderer) -> None:
        super().__init__(player_id)
        self.ui = renderer

    def _others(self, view: PrivateView) -> list[PlayerId]:
        return [p for p in view.living_players if p != view.you]

    def choose_night_action(self, view: PrivateView) -> NightAction:
        self.ui.catch_up(view)
        power = next((a for a in view.legal_actions if a != "pass"), None)
        if power is None:
            self.ui.wait_enter("Night falls. You have no action tonight.")
            return PassAction()
        if self.ui.ask_choice(f"Use your power ({power})?", ["y", "n"]) == "n":
            return PassAction()
        if power == "seer_peek":
            return SeerPeek(target=self.ui.pick_player("Peek whom?", self._others(view)))
        if power == "cleaner_arm":
            return CleanerArm(arm=True)
        if power == "mirror_copy":
            return MirrorCopy(target=self.ui.pick_player("Copy whom?", self._others(view)))
        return PassAction()

    def choose_flip_target(self, view: PrivateView) -> AgentFlip:
        self.ui.catch_up(view)
        return AgentFlip(target=self.ui.pick_player(
            "Realignment: whose allegiance flips (picking yourself is legal cover)?",
            view.living_players))

    def make_statement(self, view: PrivateView) -> StatementAction:
        self.ui.catch_up(view)
        statement = self.ui.ask_text("Your council statement")[:600]
        claimed = None
        if self.ui.ask_choice("Attach a role claim?", ["n", "y"]) == "y":
            claimed = Role(self.ui.ask_choice("Claim which role?", [r.value for r in Role]))
        accused = None
        if self.ui.ask_choice("Formally accuse someone?", ["n", "y"]) == "y":
            accused = self.ui.pick_player("Accuse whom?", self._others(view))
        return StatementAction(statement=statement, claimed_role=claimed, accused=accused)

    def vote(self, view: PrivateView) -> VoteAction:
        self.ui.catch_up(view)
        return VoteAction(target=self.ui.pick_player("Vote to banish whom?", self._others(view)))
