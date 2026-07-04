"""Architectural rule: players/, llm/, and ui/ must never import the engine.

If this fails, someone opened a path for true game state to reach a player.
"""

import re
from pathlib import Path

SRC = Path(__file__).parents[1] / "src" / "realignment"
FORBIDDEN = re.compile(r"realignment\.engine|from\s+\.\.\s*engine|import\s+engine\b")


def test_player_facing_layers_never_import_engine():
    offenders = []
    for layer in ("players", "llm", "ui"):
        for path in (SRC / layer).rglob("*.py"):
            if FORBIDDEN.search(path.read_text(encoding="utf-8")):
                offenders.append(str(path))
    assert not offenders, f"engine imported outside the engine layer: {offenders}"
