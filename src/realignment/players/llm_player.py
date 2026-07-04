"""LLMPlayer — an Ollama-backed bot.

Per decision: pick the action schema the engine's legal_actions hint implies,
grammar-constrain the model to it, and validate. If the model still fails after
retries, fall back to a safe legal action — the engine double-checks everything
anyway, so a bad bot degrades into a random player, never a crash.
"""

import random

from pydantic import TypeAdapter

from realignment.llm.client import LLMActionError, OllamaClient
from realignment.llm.prompts import (
    FLIP_INSTRUCTION,
    NIGHT_INSTRUCTIONS,
    STATEMENT_INSTRUCTION,
    VOTE_INSTRUCTION,
    Persona,
    decision_messages,
)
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

_NIGHT_SCHEMAS = {
    "seer_peek": TypeAdapter(SeerPeek | PassAction),
    "cleaner_arm": TypeAdapter(CleanerArm | PassAction),
    "mirror_copy": TypeAdapter(MirrorCopy | PassAction),
}


class LLMPlayer(Player):
    def __init__(
        self,
        player_id: PlayerId,
        client: OllamaClient,
        persona: Persona,
        rng: random.Random | None = None,
    ) -> None:
        super().__init__(player_id)
        self.client = client
        self.persona = persona
        self.rng = rng or random.Random()

    def _others(self, view: PrivateView) -> list[PlayerId]:
        return [p for p in view.living_players if p != view.you]

    def choose_night_action(self, view: PrivateView) -> NightAction:
        power = next((a for a in view.legal_actions if a != "pass"), None)
        if power is None:
            return PassAction()  # no decision to make; don't burn an LLM call
        messages = decision_messages(view, self.persona, NIGHT_INSTRUCTIONS[power])
        try:
            return self.client.structured_call(_NIGHT_SCHEMAS[power], messages)
        except LLMActionError:
            return PassAction()

    def choose_flip_target(self, view: PrivateView) -> AgentFlip:
        messages = decision_messages(view, self.persona, FLIP_INSTRUCTION)
        try:
            return self.client.structured_call(AgentFlip, messages)
        except LLMActionError:
            return AgentFlip(target=self.rng.choice(view.living_players))

    def make_statement(self, view: PrivateView) -> StatementAction:
        messages = decision_messages(view, self.persona, STATEMENT_INSTRUCTION)
        try:
            return self.client.structured_call(StatementAction, messages)
        except LLMActionError:
            return StatementAction(statement="I'm still watching. No accusations yet.")

    def vote(self, view: PrivateView) -> VoteAction:
        messages = decision_messages(view, self.persona, VOTE_INSTRUCTION)
        try:
            return self.client.structured_call(VoteAction, messages)
        except LLMActionError:
            return VoteAction(target=self.rng.choice(self._others(view)))
