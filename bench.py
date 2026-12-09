# =========================================================
# Speed benchmark for the engine, the agents and MCTS.
#
#   python3 bench.py               # about 30 seconds
#   python3 bench.py --quick       # fewer repeats
#
# Measures:
#   - random playouts per second from the empty board
#   - random playouts per second from a midgame position
#     (move 40 of a saved baseline game)
#   - MCTS playouts per second (pure and guided by "tactical")
#   - seconds for one greedy move and one mcts:200:tactical move
#     (random and heavy practice games)
# Run it before and after an engine change and compare.
# =========================================================

import argparse
import random
import time

from agent import decide
from analyze_games import read_sgf
from go_engine import GoGame
from mcts import mcts_decide, random_playout, search

MIDGAME_SGF = "games/greedy-aggressive_vs_mcts-200-aggressive_002.sgf"
MIDGAME_MOVE = 40


def midgame_position(path=MIDGAME_SGF, move_number=MIDGAME_MOVE):
    """The game after `move_number` moves of a saved SGF."""
    _, moves = read_sgf(path)
    game = GoGame()
    for color, move in moves[:move_number]:
        game.current_player = color
        if move == "pass":
            game.pass_turn()
        else:
            game.play_move(*move)
    return game


def playouts_per_second(start, count, seed=0):
    rng = random.Random(seed)
    t0 = time.perf_counter()
    for _ in range(count):
        random_playout(start.copy(), rng)
    return count / (time.perf_counter() - t0)


def seconds(func, repeats):
    """Best (smallest) time of `repeats` runs: less noise from other programs."""
    best = float("inf")
    for _ in range(repeats):
        t0 = time.perf_counter()
        func()
        best = min(best, time.perf_counter() - t0)
    return best


def main():
    parser = argparse.ArgumentParser(description="Benchmark engine and agent speed.")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    n = 200 if args.quick else 1000
    repeats = 1 if args.quick else 3

    empty = GoGame()
    mid = midgame_position()
    color = mid.current_player

    rows = [
        ("random playouts/s, empty board", f"{playouts_per_second(empty, n):8.0f}"),
        ("random playouts/s, move 40", f"{playouts_per_second(mid, n):8.0f}"),
    ]
    pure = seconds(lambda: search(mid, 200, rng=random.Random(1)), repeats)
    rows.append(("MCTS playouts/s, pure, move 40", f"{200 / pure:8.0f}"))
    guided = seconds(lambda: mcts_decide(mid, color, 200, rng=random.Random(1), prior="tactical"), repeats)
    rows.append(("MCTS playouts/s, tactical, move 40", f"{200 / guided:8.0f}"))
    rows.append(("s per mcts:200:tactical move", f"{guided:8.3f}"))
    heavy = seconds(lambda: mcts_decide(mid, color, 200, rng=random.Random(1), prior="tactical",
                                        policy="heavy"), repeats)
    rows.append(("s per mcts:200:tactical:heavy move", f"{heavy:8.3f}"))
    for strategy in ("aggressive", "tactical"):
        t = seconds(lambda: decide(mid, color, strategy, random.Random(1)), repeats * 3)
        rows.append((f"s per greedy:{strategy} move", f"{t:8.4f}"))

    width = max(len(name) for name, _ in rows)
    for name, value in rows:
        print(f"{name:<{width}}  {value}")


if __name__ == "__main__":
    main()
