"""Event models — the game's history, split into public and private.

Public events are safe to show to every player; the leak-relevant models simply
have no fields that could carry secrets (RealignmentOccurred has no target field
at all — the cardinal rule enforced by structure, not discipline).

Private events are delivered to exactly one player's private log by the engine.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .enums import Faction, PlayerId, Role


class _Event(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Public events (visible to everyone) --------------------------------------

class GameStarted(_Event):
    event: Literal["game_started"] = "game_started"
    round: int
    players: list[PlayerId]


class NightPassed(_Event):
    event: Literal["night_passed"] = "night_passed"
    round: int


class RealignmentOccurred(_Event):
    """Announces only THAT a realignment happened. Never who moved."""
    event: Literal["realignment_occurred"] = "realignment_occurred"
    round: int


class RealignmentSkipped(_Event):
    event: Literal["realignment_skipped"] = "realignment_skipped"
    round: int
    next_in: int  # rounds until the next realignment fires


class CouncilStatement(_Event):
    event: Literal["council_statement"] = "council_statement"
    round: int
    speaker: PlayerId
    statement: str
    claimed_role: Role | None = None
    accused: PlayerId | None = None


class VoteResult(_Event):
    event: Literal["vote_result"] = "vote_result"
    round: int
    votes: dict[PlayerId, PlayerId]  # voter -> target (votes are public)
    eliminated: PlayerId | None
    tied: bool = False


class PlayerEliminated(_Event):
    """When wiped=True the Cleaner destroyed the evidence: both reveals are None."""
    event: Literal["player_eliminated"] = "player_eliminated"
    round: int
    player: PlayerId
    revealed_role: Role | None
    revealed_faction: Faction | None
    wiped: bool = False


class GameOver(_Event):
    event: Literal["game_over"] = "game_over"
    winner: Faction
    survivors: list[PlayerId]


PublicEvent = Annotated[
    GameStarted | NightPassed | RealignmentOccurred | RealignmentSkipped
    | CouncilStatement | VoteResult | PlayerEliminated | GameOver,
    Field(discriminator="event"),
]


# --- Private events (delivered to exactly one player) --------------------------

class RoleAssigned(_Event):
    event: Literal["role_assigned"] = "role_assigned"
    role: Role
    faction: Faction


class AnchorNotice(_Event):
    event: Literal["anchor_notice"] = "anchor_notice"
    note: str = "You are immune to realignment. Nobody else knows this."


class SeerResult(_Event):
    event: Literal["seer_result"] = "seer_result"
    round: int
    target: PlayerId
    faction: Faction  # the target's faction at the moment of the peek


class YouWereFlipped(_Event):
    """A flipped player must learn their own new team. Nobody else gets this."""
    event: Literal["you_were_flipped"] = "you_were_flipped"
    round: int
    new_faction: Faction


class AgentFlipConfirmed(_Event):
    """The Agent chose the target, so telling them leaks nothing new.

    Delivered even if the flip silently fizzled on the Anchor — anything else
    would leak the Anchor's identity to the Agent.
    """
    event: Literal["agent_flip_confirmed"] = "agent_flip_confirmed"
    round: int
    target: PlayerId


class MirrorCopied(_Event):
    event: Literal["mirror_copied"] = "mirror_copied"
    round: int
    target: PlayerId
    copied_role: Role


class CleanerWipeApplied(_Event):
    event: Literal["cleaner_wipe_applied"] = "cleaner_wipe_applied"
    round: int
    target: PlayerId


PrivateEvent = Annotated[
    RoleAssigned | AnchorNotice | SeerResult | YouWereFlipped
    | AgentFlipConfirmed | MirrorCopied | CleanerWipeApplied,
    Field(discriminator="event"),
]
