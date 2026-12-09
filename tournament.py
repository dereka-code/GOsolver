# =========================================================
# Automated tournaments: how strong is the bot?
#
#   python3 tournament.py mcts:400 greedy --games 20
#   python3 tournament.py random greedy greedy:passive mcts:200 --games 10
#   python3 tournament.py mcts:2s "kata=gtp:katago gtp -model kata.bin.gz -config gtp.cfg -override-config maxVisits=1"
#
# Two players -> one match. More players -> round robin (everyone
# plays everyone). Colors alternate every game so neither side keeps
# the first-move advantage.
#
# Player specs (optionally prefixed with "label=" to name them):
#   random              random legal moves (never fills own eyes)
#   greedy[:strategy]   the reward-function agent, e.g. greedy:passive
#   mcts[:N]            pure MCTS with N playouts per move (default 400)
#   mcts:Ns             MCTS with N seconds per move, e.g. mcts:2s
#   mcts:N:strategy     MCTS guided by a reward strategy, e.g. mcts:400:aggressive
#   mcts:N:strategy:policy   ... with "random" or "heavy" practice games,
#                       e.g. mcts:200:tactical:heavy (mcts:200::heavy = pure, heavy)
#   gtp:<command>       any outside GTP engine (KataGo, GNU Go, ...)
#
# For each pairing it prints wins, win rate with a 95% confidence
# interval, and the Elo difference that win rate implies.
# =========================================================

import argparse
import csv
import itertools
import math
import os
import random
import time
from datetime import datetime

from agent import choose_move, play
from go_engine import BLACK, EMPTY, WHITE, GoGame, other_color
from gtp import GTPClient, GTPError, from_gtp, gtp_color, parse_final_score, to_gtp

MAX_GAME_MOVES = 300


# ---------------------------------------------------------
# Players: anything with genmove(game, color) and observe(color, move)
# ---------------------------------------------------------

class Player:
    external = False

    def __init__(self, name):
        self.name = name
        self.think_time = 0.0       # total seconds spent choosing moves
        self.moves_made = 0

    def new_game(self, game):
        pass

    def observe(self, color, move):
        """Told about every move played (by either side)."""

    def genmove(self, game, color):
        raise NotImplementedError

    def close(self):
        pass


class RandomPlayer(Player):
    def __init__(self, name, rng):
        super().__init__(name)
        self.rng = rng

    def genmove(self, game, color):
        points = [(r, c) for r in range(game.size) for c in range(game.size)
                  if game.board[r][c] == EMPTY and not game.is_eye(r, c, color)]
        self.rng.shuffle(points)
        return next((p for p in points if game.is_legal(*p, color)), "pass")


class GreedyPlayer(Player):
    def __init__(self, name, strategy, rng):
        super().__init__(name)
        self.strategy, self.rng = strategy, rng

    def genmove(self, game, color):
        return choose_move(game, color, self.strategy, self.rng)


class MCTSPlayer(Player):
    def __init__(self, name, playouts, time_limit, rng, prior=None, policy="random"):
        super().__init__(name)
        self.playouts, self.time_limit, self.rng, self.prior = playouts, time_limit, rng, prior
        self.policy = policy

    def genmove(self, game, color):
        from mcts import mcts_decide
        return mcts_decide(game, color, self.playouts, self.time_limit, self.rng,
                           prior=self.prior, policy=self.policy).move


class GTPPlayer(Player):
    """An outside engine. Kept in sync by replaying every move to it."""
    external = True

    def __init__(self, name, command):
        super().__init__(name)
        self.engine = GTPClient(command)
        # KataGo understands rule names; Chinese rules = area scoring,
        # no suicide, which matches our engine.
        if self.engine.knows("kata-set-rules"):
            self.engine.try_send("kata-set-rules chinese")

    def new_game(self, game):
        self.size = game.size
        self.engine.send(f"boardsize {game.size}")
        self.engine.send("clear_board")
        self.engine.send(f"komi {game.komi}")

    def observe(self, color, move):
        self.engine.send(f"play {gtp_color(color)} {to_gtp(move, self.size)}")

    def genmove(self, game, color):
        return from_gtp(self.engine.send(f"genmove {gtp_color(color)}"), self.size)

    def final_score(self):
        return self.engine.try_send("final_score")

    def close(self):
        self.engine.close()


def make_player(spec, rng):
    label, _, body = spec.partition("=") if "=" in spec.split(":")[0] else (None, None, spec)
    kind, _, arg = body.partition(":")
    if kind == "random":
        return RandomPlayer(label or "random", rng)
    if kind == "greedy":
        strategy = arg or "aggressive"
        return GreedyPlayer(label or f"greedy:{strategy}", strategy, rng)
    if kind == "mcts":
        from playout import PLAYOUT_POLICIES
        budget, _, rest = (arg or "400").partition(":")
        prior, _, policy = rest.partition(":")
        policy = policy or "random"
        if policy not in PLAYOUT_POLICIES:
            raise ValueError(f"unknown playout policy {policy!r} in {spec!r}; "
                             f"known: {sorted(PLAYOUT_POLICIES)}")
        name = label or f"mcts:{arg or '400'}"
        if budget.endswith("s"):
            return MCTSPlayer(name, 10**9, float(budget[:-1]), rng, prior or None, policy)
        return MCTSPlayer(name, int(budget), None, rng, prior or None, policy)
    if kind == "gtp":
        return GTPPlayer(label or arg.split()[0].split("/")[-1], arg)
    raise ValueError(f"unknown player spec {spec!r}")


# ---------------------------------------------------------
# One game
# ---------------------------------------------------------

def play_game(black, white, max_moves=MAX_GAME_MOVES):
    """Returns a dict: winner, margin, reason, moves, sgf_moves."""
    players = {BLACK: black, WHITE: white}
    # Simple ko, like KataGo's "chinese" rules and GNU Go. (Positional
    # superko here made us reject legal KataGo moves.)
    game = GoGame()
    for p in players.values():
        p.new_game(game)

    winner, reason = None, ""
    while not game.game_over() and len(game.move_history) < max_moves:
        color = game.current_player
        mover, other = players[color], players[other_color(color)]

        start = time.time()
        move = mover.genmove(game.copy(), color)
        mover.think_time += time.time() - start
        mover.moves_made += 1

        if move == "resign":
            winner, reason = other_color(color), f"{mover.name} resigned"
            break
        if move != "pass" and not game.is_legal(*move, color):
            if mover.external:
                # An outside engine follows its own rules; if ours disagree,
                # that's a rules mismatch, not a loss for the engine.
                winner, reason = None, f"rules disagreement, game void: {mover.name} played {move}"
            else:
                winner, reason = other_color(color), f"{mover.name} played an illegal move {move}"
            break
        play(game, move)
        try:
            other.observe(color, move)
        except GTPError as error:
            winner, reason = None, f"rules disagreement, game void: {error}"
            break

    margin = None
    if winner is None and not reason.startswith("rules"):
        # Ask an outside engine to score if there is one: it removes dead
        # stones properly, which our simple area count does not.
        external = [p for p in players.values() if p.external]
        engine_score = external[0].final_score() if external else None
        if engine_score:
            winner, margin = parse_final_score(engine_score)
            reason = f"scored by {external[0].name}: {engine_score}"
        else:
            s = game.score()
            winner = game.winner()
            margin = abs(s[BLACK] - s[WHITE])
            reason = "two passes" if game.game_over() else f"move cap ({max_moves})"

    return {"winner": winner, "margin": margin, "reason": reason,
            "moves": len(game.move_history), "history": list(game.move_history),
            "komi": game.komi, "size": game.size}


# ---------------------------------------------------------
# Statistics
# ---------------------------------------------------------

def wilson_interval(wins, n, z=1.96):
    """95% confidence interval for a win rate (works well for small n)."""
    if n == 0:
        return 0.0, 1.0
    p = wins / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def elo_difference(win_rate):
    """Elo gap implied by a win rate (capped so 0% / 100% stay finite)."""
    p = min(max(win_rate, 0.01), 0.99)
    return 400 * math.log10(p / (1 - p))


# ---------------------------------------------------------
# SGF export (open the files in Sabaki or KataGo to review games)
# ---------------------------------------------------------

def to_sgf(result, black_name, white_name):
    letters = "abcdefghijklmnopqrs"
    moves = "".join(
        f";{gtp_color(c)}[{'' if m == 'pass' else letters[m[1]] + letters[m[0]]}]"
        for c, m in result["history"]
    )
    re = "0" if result["winner"] is None else \
        f"{gtp_color(result['winner'])}+{result['margin'] if result['margin'] is not None else 'R'}"
    return (f"(;GM[1]FF[4]SZ[{result['size']}]KM[{result['komi']}]RU[Chinese]"
            f"PB[{black_name}]PW[{white_name}]RE[{re}]{moves})\n")


# ---------------------------------------------------------
# Matches and tournaments
# ---------------------------------------------------------

def run_match(a, b, games, sgf_dir=None, csv_writer=None, verbose=True):
    """a and b play `games` games, alternating colors. Returns a's wins."""
    a_wins = voids = 0
    for i in range(games):
        black, white = (a, b) if i % 2 == 0 else (b, a)
        result = play_game(black, white)
        if result["winner"] is None:
            voids += 1
            outcome = "void"
        else:
            winner_player = black if result["winner"] == BLACK else white
            a_wins += winner_player is a
            outcome = f"{winner_player.name} wins"
        if verbose:
            print(f"  game {i + 1:>3}: B={black.name:<14} W={white.name:<14} "
                  f"{outcome:<22} ({result['moves']} moves, {result['reason']})")
        if sgf_dir:
            os.makedirs(sgf_dir, exist_ok=True)
            path = os.path.join(sgf_dir, f"{a.name}_vs_{b.name}_{i + 1:03}.sgf".replace(":", "-"))
            with open(path, "w") as f:
                f.write(to_sgf(result, black.name, white.name))
        if csv_writer:
            csv_writer.writerow([datetime.now().isoformat(timespec="seconds"), black.name,
                                 white.name, result["winner"] or "", result["margin"],
                                 result["moves"], result["reason"]])
    return a_wins, games - voids


def summary_line(a, b, wins, n):
    rate = wins / n if n else 0.0
    lo, hi = wilson_interval(wins, n)
    return (f"{a.name:>16} vs {b.name:<16} {wins:>3}/{n:<3} = {rate:5.0%} "
            f"(95% CI {lo:4.0%}-{hi:4.0%})   Elo diff {elo_difference(rate):+5.0f}")


def main():
    parser = argparse.ArgumentParser(description="Play automated Go tournaments.")
    parser.add_argument("players", nargs="+", help="player specs, see the top of this file")
    parser.add_argument("--games", type=int, default=10, help="games per pairing")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--sgf", metavar="DIR", help="save every game as an SGF file in DIR")
    parser.add_argument("--csv", metavar="FILE", help="append one row per game to FILE")
    parser.add_argument("--quiet", action="store_true", help="only print the summary")
    args = parser.parse_args()

    if len(args.players) < 2:
        parser.error("need at least two players")
    rng = random.Random(args.seed)
    players = [make_player(spec, rng) for spec in args.players]

    csv_file = writer = None
    if args.csv:
        new = not os.path.exists(args.csv)
        csv_file = open(args.csv, "a", newline="")
        writer = csv.writer(csv_file)
        if new:
            writer.writerow(["time", "black", "white", "winner", "margin", "moves", "reason"])

    lines = []
    try:
        for a, b in itertools.combinations(players, 2):
            print(f"\n{a.name} vs {b.name}: {args.games} games")
            wins, n = run_match(a, b, args.games, args.sgf, writer, not args.quiet)
            lines.append(summary_line(a, b, wins, n))
    finally:
        for p in players:
            p.close()
        if csv_file:
            csv_file.close()

    print("\nResults")
    print("\n".join(lines))
    print("\nAverage seconds per move:")
    for p in players:
        if p.moves_made:
            print(f"  {p.name:<16} {p.think_time / p.moves_made:6.3f}")


if __name__ == "__main__":
    main()
