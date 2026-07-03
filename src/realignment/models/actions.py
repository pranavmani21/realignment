"""Action schemas — the contract between players (human, random, LLM) and the engine.

Each schema doubles as the JSON Schema handed to Ollama's structured-output mode,
which grammar-constrains the LLM so it can only emit valid instances. `extra="forbid"`
rejects hallucinated fields at validation time.

The `reasoning` fields are a private scratchpad: they help small models decide and
make transcripts fun to read, but the engine ignores them and no other player ever
sees them.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .enums import Role


class _Action(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Night actions -----------------------------------------------------------

class SeerPeek(_Action):
    action: Literal["seer_peek"] = "seer_peek"
    target: str
    reasoning: str = ""


class CleanerArm(_Action):
    action: Literal["cleaner_arm"] = "cleaner_arm"
    arm: bool
    reasoning: str = ""


class MirrorCopy(_Action):
    action: Literal["mirror_copy"] = "mirror_copy"
    target: str
    reasoning: str = ""


class PassAction(_Action):
    action: Literal["pass"] = "pass"
    reasoning: str = ""


NightAction = Annotated[
    SeerPeek | CleanerArm | MirrorCopy | PassAction,
    Field(discriminator="action"),
]


# --- Realignment -------------------------------------------------------------

class AgentFlip(_Action):
    action: Literal["agent_flip"] = "agent_flip"
    target: str  # may equal self — flipping yourself is legal cover
    reasoning: str = ""


# --- Council -----------------------------------------------------------------

class StatementAction(_Action):
    action: Literal["statement"] = "statement"
    statement: str = Field(max_length=600)
    claimed_role: Role | None = None
    accused: str | None = None


# --- Vote --------------------------------------------------------------------

class VoteAction(_Action):
    action: Literal["vote"] = "vote"
    target: str
    reasoning: str = ""
