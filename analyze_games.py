# =========================================================
# Replay saved games (.sgf) and measure HOW each player loses
# points, not just who won.
#
#   python3 analyze_games.py "games/*.sgf"
#   python3 analyze_games.py "games/*.sgf" --examples   # also list moves to look at in Sabaki
#
# What it counts, per player:
#   wasted stones   stones that were later captured
#   re-entries      moves on a point where that player's stones were
#                   already captured earlier, and that got captured again
#                   (throwing stones into an area that is already lost)
#   self-atari      moves that leave the new stone's group with 1 liberty
#                   (and capture nothing); "punished" = captured next turn
#   center replays  times the player played the center (4,4) after it
#                   had been emptied by a capture
#   lone stones     moves with no friendly stone within 2 steps but at
#                   least 2 enemy stones within 2 steps; how many died
#   eye chances     turns where the player could have given a group two
#                   eyes (life) and played elsewhere
#   eye denials     turns where the OPPONENT had such a point and the
#                   player didn't take it away
# The two eye counts only see single-point eyes, so treat them as rough,
# and ignore them for strong engines (big territories have no such eyes).
#
# make_report.py imports analyze_files() to build charts.
# =========================================================

import argparse
import glob
import re
from collections import defaultdict

from go_engine import BLACK, WHITE, EMPTY, GoGame, other_color

CENTER = (4, 4)

METRICS = [
    "wasted stones", "re-entries that died again", "self-atari",
    "self-atari punished next turn", "self-atari on center", "center replays",
    "lone stones", "lone stones that died", "eye chances missed", "eye denials missed",
    "illegal (rules mismatch)",
]


def read_sgf(path):
    text = open(path).read()
    info = {k: v for k, v in re.findall(r"(PB|PW|RE|KM|SZ)\[([^\]]*)\]", text)}
    moves = []
    for color, coord in re.findall(r";([BW])\[([a-s]{2})?\]", text):
        if coord:
            moves.append((color, (ord(coord[1]) - 97, ord(coord[0]) - 97)))
        else:
            moves.append((color, "pass"))
    return info, moves


def two_eye_points(game, color):
    """Empty points where `color` could play to give one of its groups
    two eyes when it doesn't have them yet."""
    points = set()
    for r in range(game.size):
        for c in range(game.size):
            if game.board[r][c] != EMPTY or game.is_eye(r, c, color):
                continue
            touching = [(nr, nc) for nr, nc in game.neighbors[(r, c)] if game.board[nr][nc] == color]
            if not touching:
                continue
            if any(game.has_two_eyes(game.get_group(nr, nc)) for nr, nc in touching):
                continue
            trial = game.copy()
            trial.current_player = color
            if trial.play_move(r, c) and trial.has_two_eyes(trial.get_group(r, c)):
                points.add((r, c))
    return points


def near(point, size, dist=2):
    r0, c0 = point
    for r in range(max(0, r0 - dist), min(size, r0 + dist + 1)):
        for c in range(max(0, c0 - dist), min(size, c0 + dist + 1)):
            if (r, c) != point and abs(r - r0) + abs(c - c0) <= dist:
                yield r, c


def analyze(moves, stats, names, examples=None, game_label="", events=None):
    """Replay one game. Adds counts to stats[player][metric]. If `events`
    is a list, appends one dict per notable event:
    {game, player, kind, move (1-based), point}."""
    game = GoGame()
    captured_at = {BLACK: set(), WHITE: set()}      # points where that color lost stones
    stone_move = {}                                  # point -> (color, move index) of current stone
    lone, reentry, self_atari = {}, {}, {}           # move index -> point
    center_was_emptied = False

    def log(player, kind, index, point):
        if events is not None:
            events.append({"game": game_label, "player": player, "kind": kind,
                           "move": index + 1, "point": point})

    for i, (color, move) in enumerate(moves):
        name = names[color]
        s = stats[name]
        s["moves"] += 1
        enemy = other_color(color)

        own_points = two_eye_points(game, color)
        enemy_points = two_eye_points(game, enemy)

        if move == "pass":
            game.current_player = color
            game.pass_turn()
            continue
        r, c = move

        if own_points and move not in own_points:
            s["eye chances missed"] += 1
            log(name, "eye chance missed", i, move)
        if enemy_points and move not in enemy_points:
            s["eye denials missed"] += 1
            log(name, "eye denial missed", i, move)

        friends = [p for p in near(move, game.size) if game.board[p[0]][p[1]] == color]
        foes = [p for p in near(move, game.size) if game.board[p[0]][p[1]] == enemy]
        if not friends and len(foes) >= 2:
            lone[i] = move
            s["lone stones"] += 1
            log(name, "lone stone", i, move)
        if move in captured_at[color]:
            reentry[i] = move
        if move == CENTER and center_was_emptied:
            s["center replays"] += 1
            log(name, "center replay", i, move)

        game.current_player = color
        result = game.play_move(r, c)
        if not result:
            s["illegal (rules mismatch)"] += 1
            game.current_player = color
            game.pass_turn()
            continue
        stone_move[move] = (color, i)

        _, libs = game.get_group_and_liberties(r, c)
        if len(libs) == 1 and not result.captured:
            self_atari[i] = move
            s["self-atari"] += 1
            log(name, "self-atari", i, move)
            if move == CENTER:
                s["self-atari on center"] += 1

        for p in result.captured:
            owner, j = stone_move.pop(p)
            captured_at[owner].add(p)
            victim = names[owner]
            v = stats[victim]
            v["wasted stones"] += 1
            log(victim, "stone captured", j, p)
            if j in lone:
                v["lone stones that died"] += 1
            if j in reentry:
                v["re-entries that died again"] += 1
                log(victim, "re-entry died", j, p)
                if examples is not None:
                    examples[victim]["re-entry"].append(f"{game_label} move {j + 1} {p}")
            if j in self_atari:
                if j == i - 1:
                    v["self-atari punished next turn"] += 1
                if examples is not None:
                    examples[victim]["self-atari"].append(f"{game_label} move {j + 1} {p}")
            if p == CENTER:
                center_was_emptied = True
    return game


def analyze_files(patterns, examples=None):
    """Analyze every SGF matching `patterns`.
    Returns (stats, events, games) where games is a list of dicts with
    file, black, white, result, moves."""
    files = sorted({f for pattern in patterns for f in glob.glob(pattern)})
    stats = defaultdict(lambda: defaultdict(int))
    events, games = [], []
    for path in files:
        info, moves = read_sgf(path)
        names = {BLACK: info.get("PB", "Black"), WHITE: info.get("PW", "White")}
        label = path.rsplit("/", 1)[-1].replace(".sgf", "")
        analyze(moves, stats, names, examples, label, events)
        games.append({"file": label, "black": names[BLACK], "white": names[WHITE],
                      "result": info.get("RE", ""), "moves": len(moves)})
    return stats, events, games


def main():
    parser = argparse.ArgumentParser(description="Measure mistakes in saved games.")
    parser.add_argument("files", nargs="+", help='SGF files or patterns, e.g. "games/*.sgf"')
    parser.add_argument("--examples", action="store_true", help="list example moves to look at in Sabaki")
    args = parser.parse_args()

    examples = defaultdict(lambda: defaultdict(list)) if args.examples else None
    stats, _, games = analyze_files(args.files, examples)
    players = sorted(stats)
    if not players:
        print("no games found")
        return
    width = max(len(p) for p in players) + 2
    print(f"{len(games)} games\n")
    print(f"{'':<32}" + "".join(f"{p:>{width}}" for p in players))
    for k in ["moves"] + METRICS:
        if any(stats[p][k] for p in players) or k == "moves":
            print(f"{k:<32}" + "".join(f"{stats[p][k]:>{width}}" for p in players))
    if examples:
        for p in players:
            for kind, items in examples[p].items():
                print(f"\n{p} {kind} examples: " + ", ".join(items[:8]))


if __name__ == "__main__":
    main()
