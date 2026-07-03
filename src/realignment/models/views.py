"""PrivateView — the ONLY object a player ever receives from the engine.

Everything a player knows must fit in this model. The engine builds it in exactly
one place (engine/view_builder.py), which makes leak auditing a one-function job.
"""

from pydantic import BaseModel, ConfigDict

from .enums import Faction, Phase, PlayerId, Role
from .events import PrivateEvent, PublicEvent


class PrivateView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    you: PlayerId
    your_role: Role
    your_faction: Faction  # always current — updated after any flip
    round_number: int
    phase: Phase
    living_players: list[PlayerId]
    public_log: list[PublicEvent]
    your_private_events: list[PrivateEvent]
    legal_actions: list[str]  # e.g. ["seer_peek", "pass"] — hint for humans and LLMs
    notes: list[str] = []     # engine hints: "realignment fires this round", etc.
