# =========================================================
# Quick "practice games" played to the end from a position.
# MCTS uses them to judge moves, and ownership.py uses them to
# guess which stones are dead.
#
#   random_playout(game, rng)  -> winner ("B" or "W"); changes `game`
#   heavy_playout(game, rng)   -> same, but both sides play a little
#                                 smarter (see below)
#   PLAYOUT_POLICIES           -> {"random": ..., "heavy": ...}
# =========================================================

from go_engine import EMPTY, other_color

MAX_PLAYOUT_MOVES = 200    # safety cap so a random game always ends


def random_playout(game, rng, max_moves=MAX_PLAYOUT_MOVES):
    """Play random moves (never filling your own eye) until two passes
    or the move cap. Changes `game` in place; returns the winner."""
    size = game.size
    points = [(r, c) for r in range(size) for c in range(size)]
    board = game.board
    rand = rng.random
    for _ in range(max_moves):
        if game.game_over():
            break
        color = game.current_player
        # Try points in random order without shuffling the whole list:
        # pick a random remaining point, swap it to the end, repeat.
        n = len(points)
        while n:
            i = int(rand() * n)
            r, c = points[i]
            n -= 1
            points[i], points[n] = points[n], points[i]
            if board[r][c] == EMPTY and not game.is_eye(r, c, color) and game.play_move(r, c):
                break
        else:
            game.pass_turn()
    return game.winner()


# ---------------------------------------------------------
# "Heavy" playouts: random games with three bits of Go sense.
# Purely random games are a poor guess of what really happens:
# nobody captures a stone in atari, nobody saves one, and players
# keep walking into atari. Each turn the heavy policy:
#   1. captures an enemy group in atari, if it can;
#   2. otherwise saves its own group in atari by extending, if
#      that gives the group 2 or more liberties;
#   3. otherwise plays a random move that is not self-atari and
#      doesn't fill its own eye (and passes if there is none).
# To stay fast, steps 1 and 2 only look near the last two moves
# (that's where new ataris appear), not at the whole board.
# ---------------------------------------------------------

def _single_liberty(game, point):
    """The only liberty of the group at `point`, or None if it has 0 or 2+."""
    libs = game.liberties_up_to(*point, 2)
    return next(iter(libs)) if len(libs) == 1 else None


def _capture_move(game, color):
    """A point that captures an enemy group in atari near the last two moves."""
    enemy = other_color(color)
    history = game.move_history
    candidates = []
    # the opponent's last stone (it may have walked into atari)
    if history and history[-1][1] != "pass":
        candidates.append(history[-1][1])
    # enemy stones next to my previous move (I may have put them in atari)
    if len(history) >= 2 and history[-2][1] != "pass":
        candidates.extend(game.neighbors[history[-2][1]])
    for r, c in candidates:
        if game.board[r][c] == enemy:
            liberty = _single_liberty(game, (r, c))
            if liberty and game.is_legal(*liberty, color):
                return liberty
    return None


def _escape_move(game, color):
    """Extend a group of mine that the opponent's last stone put in atari,
    if that leaves it with 2 or more liberties."""
    history = game.move_history
    if not history or history[-1][1] == "pass":
        return None
    for r, c in game.neighbors[history[-1][1]]:
        if game.board[r][c] == color:
            liberty = _single_liberty(game, (r, c))
            if liberty:
                result, libs = game.try_move(*liberty, color, limit=2)
                if result and libs >= 2:
                    return liberty
    return None


def _safe_random_move(game, color, points, rand):
    """A random point that is legal, not my own eye and not self-atari.
    Reorders `points` in place (same trick as random_playout)."""
    board = game.board
    n = len(points)
    while n:
        i = int(rand() * n)
        r, c = points[i]
        n -= 1
        points[i], points[n] = points[n], points[i]
        if board[r][c] != EMPTY or game.is_eye(r, c, color):
            continue
        # Quick accept: 2+ empty neighbors means at least 2 liberties.
        # Such a move is always legal too: it can't be suicide, and a
        # ko point never has an empty neighbor.
        empty = sum(1 for nr, nc in game.neighbors[(r, c)] if board[nr][nc] == EMPTY)
        if empty >= 2:
            return (r, c)
        result, libs = game.try_move(r, c, color, limit=2)
        if result and (libs >= 2 or result.captured):
            return (r, c)
    return None


def heavy_playout(game, rng, max_moves=MAX_PLAYOUT_MOVES):
    """Like random_playout, but each side captures, escapes atari and
    avoids self-atari (see above). Changes `game`; returns the winner."""
    size = game.size
    points = [(r, c) for r in range(size) for c in range(size)]
    rand = rng.random
    for _ in range(max_moves):
        if game.game_over():
            break
        color = game.current_player
        move = (_capture_move(game, color)
                or _escape_move(game, color)
                or _safe_random_move(game, color, points, rand))
        if move is None:
            game.pass_turn()
        else:
            game.play_move(*move)
    return game.winner()


PLAYOUT_POLICIES = {"random": random_playout, "heavy": heavy_playout}
