"""Tunable game parameters.

Every open balance question from the design bible lives here so the future
eval harness can sweep them instead of us guessing.
"""

from pydantic import BaseModel, ConfigDict


class GameConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    realignment_every: int = 3   # a realignment fires every N rounds
    cleaner_charges: int = 2     # how many corpses the Cleaner can wipe
    max_rounds: int = 20         # safety cap; sudden death decides if reached
