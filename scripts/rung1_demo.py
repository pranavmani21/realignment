"""Rung 1 — prove the scariest unknown: an LLM takes a private view and returns
a VALIDATED structured move.

Hand-builds a mid-game situation for a Seer and asks the model who to peek.
Run with:  python scripts/rung1_demo.py [--runs 10] [--model qwen3:8b]
"""

import argparse
import sys
import time

from realignment.llm.client import DEFAULT_MODEL, OllamaClient
from realignment.llm.prompts import RULES_BRIEF, render_view
from realignment.models import (
    CouncilStatement,
    Faction,
    GameStarted,
    NightPassed,
    Phase,
    PrivateView,
    Role,
    SeerPeek,
    SeerResult,
    VoteResult,
)

LIVING = ["nova", "vex", "mira", "juno", "rook"]  # cass was banished in round 1


def build_demo_view() -> PrivateView:
    """Round 2 as the Seer: one peek done, one accusation flying."""
    players = LIVING + ["cass"]
    return PrivateView(
        you="nova",
        your_role=Role.SEER,
        your_faction=Faction.AZURE,
        round_number=2,
        phase=Phase.NIGHT,
        living_players=LIVING,
        public_log=[
            GameStarted(round=1, players=players),
            NightPassed(round=1),
            CouncilStatement(
                round=1, speaker="vex",
                statement="I have a strong feeling cass is Crimson.",
                accused="cass",
            ),
            CouncilStatement(
                round=1, speaker="cass",
                statement="That's baseless. I'm just a foot soldier.",
                claimed_role=Role.FOOT_SOLDIER,
            ),
            VoteResult(
                round=1,
                votes={"nova": "cass", "vex": "cass", "mira": "cass",
                       "juno": "rook", "rook": "cass", "cass": "vex"},
                eliminated="cass",
            ),
        ],
        your_private_events=[
            SeerResult(round=1, target="juno", faction=Faction.AZURE),
        ],
        legal_actions=["seer_peek", "pass"],
        notes=["You may peek one living player tonight."],
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    client = OllamaClient(model=args.model)
    if not client.is_available():
        print("Ollama server is not reachable at localhost:11434", file=sys.stderr)
        return 1

    view = build_demo_view()
    messages = [
        {"role": "system", "content": RULES_BRIEF},
        {
            "role": "user",
            "content": render_view(view)
            + "\n\nAs the Seer, choose ONE living player to secretly peek tonight. "
              "Peeking yourself is pointless. Respond with your chosen target.",
        },
    ]

    ok = 0
    for i in range(1, args.runs + 1):
        start = time.perf_counter()
        try:
            move = client.structured_call(SeerPeek, messages)
        except Exception as exc:
            print(f"run {i:2d}: FAILED — {exc}")
            continue
        elapsed = time.perf_counter() - start
        legal = move.target in view.living_players
        ok += legal
        flag = "ok " if legal else "ILLEGAL TARGET"
        print(f"run {i:2d}: {flag} peek {move.target!r:8s} {elapsed:5.1f}s"
              f"  reasoning: {move.reasoning[:90]}")

    print(f"\n{ok}/{args.runs} runs returned a validated SeerPeek with a living target")
    return 0 if ok == args.runs else 2


if __name__ == "__main__":
    sys.exit(main())
