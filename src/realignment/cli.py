"""Entry point: python -m realignment [--seed N] [--ai-only] [--model ...]

Seats 1 human + 5 LLM bots (or 6 bots with --ai-only), composes the engine,
runs the game, and reveals the true roster at the end.
"""

import argparse
import random
import sys

from realignment.config import GameConfig
from realignment.engine import GameEngine, build_private_view
from realignment.llm.client import DEFAULT_MODEL, OllamaClient
from realignment.llm.prompts import PERSONAS, ROLE_CARDS, render_public_event
from realignment.players.human_player import HumanPlayer
from realignment.players.llm_player import LLMPlayer
from realignment.ui.console import ConsoleRenderer

HUMAN_SEAT = "nova"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="realignment")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ai-only", action="store_true")
    parser.add_argument("--max-rounds", type=int, default=12)
    parser.add_argument("--realignment-every", type=int, default=3)
    args = parser.parse_args(argv)

    seed = args.seed if args.seed is not None else random.randrange(1_000_000)
    rng = random.Random(seed)
    client = OllamaClient(model=args.model)
    if not client.is_available():
        print("Ollama server is not reachable at localhost:11434", file=sys.stderr)
        return 1

    renderer = ConsoleRenderer()
    players = {}
    for i, persona in enumerate(PERSONAS[:6]):
        if persona.name == HUMAN_SEAT and not args.ai_only:
            players[persona.name] = HumanPlayer(persona.name, renderer)
        else:
            players[persona.name] = LLMPlayer(
                persona.name, client, persona, random.Random(seed + i))

    config = GameConfig(
        realignment_every=args.realignment_every, max_rounds=args.max_rounds)
    engine = GameEngine(config, players, rng)
    engine.setup()

    if not args.ai_only:
        view = build_private_view(engine.state, HUMAN_SEAT, [])
        renderer.show_role_card(view, ROLE_CARDS[view.your_role])
        renderer.wait_enter(f"5 bots are seated (seed {seed}). Trust nobody.")

    result = engine.run_game()

    # Final catch-up so the human sees how it ended even if they were dead.
    if not args.ai_only:
        renderer.catch_up(build_private_view(engine.state, HUMAN_SEAT, []))
    else:
        for event in engine.state.public_log:
            print(render_public_event(event))

    print(f"\n*** {result.winner.upper()} WINS ***")
    print("True roster:")
    for pid, ps in engine.state.players.items():
        status = "alive" if ps.alive else "dead"
        print(f"  {pid}: {ps.role} / {ps.faction} ({status})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
