"""Rung 3 verification: a full 6-bot LLM-vs-LLM game with a transcript artifact.

Streams public events to stdout as they happen, then writes a sectioned
transcript (public / per-player private / hidden) to transcripts/ for manual
leak auditing.

Run:  python scripts/play_ai_only.py --seed 42 [--model qwen3:8b] [--max-rounds 6]
"""

import argparse
import random
import sys
import time
from pathlib import Path

from realignment.config import GameConfig
from realignment.engine import GameEngine
from realignment.llm.client import DEFAULT_MODEL, OllamaClient
from realignment.llm.prompts import PERSONAS, render_public_event
from realignment.players.llm_player import LLMPlayer


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--max-rounds", type=int, default=8)
    args = parser.parse_args()

    client = OllamaClient(model=args.model)
    if not client.is_available():
        print("Ollama server is not reachable at localhost:11434", file=sys.stderr)
        return 1

    rng = random.Random(args.seed)
    players = {
        p.name: LLMPlayer(p.name, client, p, random.Random(args.seed + i))
        for i, p in enumerate(PERSONAS[:6])
    }
    config = GameConfig(max_rounds=args.max_rounds)
    engine = GameEngine(config, players, rng)
    engine.setup()

    printed = 0

    def print_new_events():
        nonlocal printed
        for event in engine.state.public_log[printed:]:
            print(f"  {render_public_event(event)}")
        printed = len(engine.state.public_log)

    print(f"seed={args.seed} model={args.model} — running...")
    start = time.perf_counter()
    result = None
    while result is None and engine.state.round_number < config.max_rounds:
        round_start = time.perf_counter()
        result = engine.run_round()
        print(f"\n=== round {engine.state.round_number} "
              f"({time.perf_counter() - round_start:.0f}s) ===")
        print_new_events()
    if result is None:
        result = engine._sudden_death()
        print_new_events()

    print(f"\nWinner: {result.winner.upper()} in {engine.state.round_number} rounds "
          f"({time.perf_counter() - start:.0f}s total)")

    out_dir = Path(__file__).parents[1] / "transcripts"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"game_seed{args.seed}.txt"
    with out_path.open("w", encoding="utf-8") as f:
        f.write("=== PUBLIC LOG (what every player saw) ===\n")
        for event in engine.state.public_log:
            f.write(render_public_event(event) + "\n")
        f.write("\n=== TRUE FINAL ROSTER (engine truth) ===\n")
        for pid, ps in engine.state.players.items():
            status = "alive" if ps.alive else "dead"
            f.write(f"{pid}: {ps.role} / {ps.faction} ({status})\n")
        f.write("\n=== PRIVATE LOGS (one section per player — never shared) ===\n")
        for pid, events in engine.state.private_log.items():
            f.write(f"\n--- {pid} ---\n")
            for event in events:
                f.write(event.model_dump_json() + "\n")
        f.write("\n=== HIDDEN LOG (engine-only; must appear NOWHERE above) ===\n")
        for line in engine.state.hidden_log:
            f.write(line + "\n")
    print(f"transcript: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
