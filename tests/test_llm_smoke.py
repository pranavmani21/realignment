"""LLM smoke tests — require a running Ollama server; auto-skip otherwise.

Run explicitly with:  pytest -m llm
"""

import pytest
from pydantic import TypeAdapter

from realignment.llm.client import OllamaClient
from realignment.llm.prompts import (
    FLIP_INSTRUCTION,
    STATEMENT_INSTRUCTION,
    VOTE_INSTRUCTION,
    PERSONAS,
    decision_messages,
)
from realignment.models import (
    AgentFlip,
    Faction,
    PassAction,
    Phase,
    PrivateView,
    Role,
    SeerPeek,
    StatementAction,
    VoteAction,
)

pytestmark = pytest.mark.llm

client = OllamaClient()

if not client.is_available():
    pytest.skip("Ollama server not reachable", allow_module_level=True)


def tiny_view(role: Role, phase: Phase, legal: list[str]) -> PrivateView:
    return PrivateView(
        you="vex",
        your_role=role,
        your_faction=Faction.CRIMSON,
        round_number=3,
        phase=phase,
        living_players=["nova", "vex", "mira", "juno"],
        public_log=[],
        your_private_events=[],
        legal_actions=legal,
        notes=[],
    )


persona = PERSONAS[1]  # vex


def test_night_union_call():
    view = tiny_view(Role.SEER, Phase.NIGHT, ["seer_peek", "pass"])
    messages = decision_messages(view, persona, "Peek someone or pass.")
    move = client.structured_call(TypeAdapter(SeerPeek | PassAction), messages)
    assert isinstance(move, (SeerPeek, PassAction))


def test_flip_call():
    view = tiny_view(Role.AGENT, Phase.REALIGNMENT, ["agent_flip"])
    move = client.structured_call(
        AgentFlip, decision_messages(view, persona, FLIP_INSTRUCTION))
    assert isinstance(move, AgentFlip)


def test_statement_call():
    view = tiny_view(Role.FOOT_SOLDIER, Phase.COUNCIL, ["statement"])
    move = client.structured_call(
        StatementAction, decision_messages(view, persona, STATEMENT_INSTRUCTION))
    assert move.statement.strip()


def test_vote_call():
    view = tiny_view(Role.FOOT_SOLDIER, Phase.VOTE, ["vote"])
    move = client.structured_call(
        VoteAction, decision_messages(view, persona, VOTE_INSTRUCTION))
    assert isinstance(move, VoteAction)
