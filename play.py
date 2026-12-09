# =========================================================
# Play against the agent in the terminal.
#
#   python3 play.py                 # you are Black
#   python3 play.py --color W       # you are White (agent opens)
#   python3 play.py --strategy aggressive --seed 1
#   python3 play.py --mcts 400      # play the MCTS agent (guided by --strategy)
#   python3 play.py --mcts 400 --pure   # pure MCTS, no reward function
#   python3 play.py --mcts 200 --strategy tactical --policy heavy
#
# Commands: "row col" (e.g. 4 4), pass, hint, quit
# =========================================================

import argparse

from go_engine import BLACK, EMPTY, WHITE
from session import GameSession
from strategies import STRATEGIES

NAMES = {BLACK: "Black (X)", WHITE: "White (O)"}
SYMBOLS = {EMPTY: ".", BLACK: "X", WHITE: "O"}


def show_board(state):
    size = state["size"]
    last = state["last_move"]
    last_point = tuple(last["move"]) if last and last["move"] != "pass" else None

    print("\n   " + " ".join(str(c) for c in range(size)))
    for r, row in enumerate(state["board"]):
        line = ""
        for c, value in enumerate(row):
            # parentheses around the most recent stone: (X)
            if (r, c) == last_point:
                line += "("
            elif (r, c - 1) == last_point:
                line += ")"
            else:
                line += " "
            line += SYMBOLS[value]
        line += ")" if (r, size - 1) == last_point else ""
        print(f"{r:>2}" + line)
    caps = state["captures"]
    print(f"\n Captures  X: {caps[BLACK]}   O: {caps[WHITE]}    move {state['move_number']}")


def show_agent_move(state):
    agent = state["agent_move"]
    if not agent or state["last_move"] is None or state["last_move"]["color"] != state["agent"]:
        return
    move = agent["move"]
    where = "passes" if move == "pass" else f"plays {move[0]} {move[1]}"
    print(f"\n Agent {where}  ({agent['why']})")
    if agent["breakdown"]:
        parts = [f"{name} {value:+g}" for name, value in agent["breakdown"].items() if value]
        print(f"   reward {agent['total']:+g}: " + (", ".join(parts) or "all zero"))


def show_result(state):
    """The end-of-game count: a map of who owns every point, then the totals."""
    final = state["final"]
    dead = {tuple(p) for p in final["dead"]}
    owners = final["owners"]
    size = state["size"]

    print("\n Game over. Counting (dead stones are taken off first):")
    print("\n   " + " ".join(str(c) for c in range(size)))
    for r in range(size):
        cells = []
        for c in range(size):
            value = state["board"][r][c]
            if (r, c) in dead:
                cells.append(SYMBOLS[value].lower())       # x / o: dead stone
            elif value != EMPTY:
                cells.append(SYMBOLS[value])               # X / O: living stone
            else:
                cells.append({BLACK: "b", WHITE: "w"}.get(owners[r][c], "."))
        print(f"{r:>2} " + " ".join(cells))
    print("\n   X O = living stones   x o = dead stones (removed)")
    print("   b w = territory (empty points only Black / White surrounds)   . = nobody's")

    stones, territory, komi = final["stones"], final["territory"], final["komi"]
    area, prisoners, terr = final["area_total"], final["prisoners"], final["territory_total"]
    print("\n Area scoring (Chinese rules; decides the game here):")
    print(f"   Black: {stones[BLACK]} stones + {territory[BLACK]} territory = {area[BLACK]:g}")
    print(f"   White: {stones[WHITE]} stones + {territory[WHITE]} territory + {komi:g} komi = {area[WHITE]:g}")
    print(" Territory scoring (Japanese rules), for comparison:")
    print(f"   Black: {territory[BLACK]} territory + {prisoners[BLACK]} prisoners = {terr[BLACK]:g}")
    print(f"   White: {territory[WHITE]} territory + {prisoners[WHITE]} prisoners + {komi:g} komi = {terr[WHITE]:g}")
    if final["territory_winner"] != final["winner"]:
        print(f"   (under territory scoring {NAMES[final['territory_winner']]} would win)")

    margin = abs(area[BLACK] - area[WHITE])
    you_won = state["winner"] == state["human"]
    print(f"\n {NAMES[state['winner']]} wins by {margin:g}. " + ("You win!" if you_won else "The agent wins."))


def parse_move(text):
    """'4 4' or '4,4' -> (4, 4); anything else -> None."""
    parts = text.replace(",", " ").split()
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None
    return (int(parts[0]), int(parts[1]))


def main():
    parser = argparse.ArgumentParser(description="Play 9x9 Go against the reward-function agent.")
    parser.add_argument("--color", choices=["B", "W"], default="B", help="your color (default B)")
    parser.add_argument("--strategy", choices=sorted(STRATEGIES), default="aggressive")
    parser.add_argument("--seed", type=int, default=None, help="make the agent's tie-breaks repeatable")
    parser.add_argument("--mcts", type=int, default=0, metavar="N",
                        help="use the MCTS agent with N playouts per move (0 = greedy agent)")
    parser.add_argument("--pure", action="store_true", help="with --mcts: don't use the reward function")
    parser.add_argument("--policy", choices=["random", "heavy"], default="random",
                        help="with --mcts: how practice games are played")
    args = parser.parse_args()

    session = GameSession(args.color, args.strategy, args.seed, args.mcts, not args.pure, args.policy)
    kind = (f"MCTS {args.mcts} playouts" + (" (pure)" if args.pure else "")
            + (f", {args.policy} playouts" if args.policy != "random" else "")) if args.mcts else "greedy"
    print(f" You are {NAMES[session.human]}. Agent: {kind}, strategy {session.strategy}.")
    print(" Enter 'row col' (e.g. 4 4), 'pass', 'hint', or 'quit'.")

    while True:
        state = session.state()
        show_board(state)
        show_agent_move(state)
        if state["message"]:
            print(f" {state['message']}")
        if state["game_over"]:
            show_result(state)
            return

        try:
            text = input(f"\n {NAMES[session.human]} > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if text in ("quit", "q", "exit"):
            return
        if text == "hint":
            tips = [f"{m[0]} {m[1]} ({reward.total:+g})" for m, reward in session.hints()]
            session.message = "Agent's top picks for you: " + ", ".join(tips)
            continue
        if text in ("pass", "p"):
            session.human_move("pass")
            continue

        move = parse_move(text)
        if move is None:
            session.message = "Enter 'row col' like 4 4, or pass / hint / quit."
            continue
        session.human_move(move)


if __name__ == "__main__":
    main()
