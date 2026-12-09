# =========================================================
# Go "shape" helpers shared by the reward rules (reward.py) and
# the game analyzer (analyze_games.py), so both use exactly the
# same definitions.
#
#   gives_two_eyes(game, point, color)    would playing here make a group alive?
#   two_eye_points(game, color)           every such point on the board
#   near(point, size, dist=2)             points within Manhattan distance 2
#   is_lone_stone(game, point, color)     stone far from friends, close to enemies
#   points_where_captured(game)           where each color has lost stones so far
# =========================================================

from functools import lru_cache

from go_engine import BLACK, EMPTY, WHITE, GoGame, other_color


# ---------------------------------------------------------
# Eyes: the point that gives a group its second eye
# ---------------------------------------------------------

def gives_two_eyes(game, point, color):
    """True if `color` playing at `point` would give one of its groups
    two eyes (= it can never be captured) when none of the groups it
    touches had two eyes before.

    The opposite view is just as useful: if this is true for my
    OPPONENT, then playing here myself takes away their second eye."""
    r, c = point
    if game.board[r][c] != EMPTY or game.is_eye(r, c, color):
        return False
    touching = [(nr, nc) for nr, nc in game.neighbors[point] if game.board[nr][nc] == color]
    if not touching:
        return False
    if any(game.has_two_eyes(game.get_group(nr, nc)) for nr, nc in touching):
        return False
    trial = game.copy()
    trial.current_player = color
    return bool(trial.play_move(r, c)) and trial.has_two_eyes(trial.get_group(r, c))


def two_eye_points(game, color):
    """Empty points where `color` could play to give one of its groups
    two eyes when it doesn't have them yet."""
    return {
        (r, c)
        for r in range(game.size)
        for c in range(game.size)
        if gives_two_eyes(game, (r, c), color)
    }


# ---------------------------------------------------------
# Lone stones: dropped far from friends, close to enemies
# ---------------------------------------------------------

def near(point, size, dist=2):
    """Every point within Manhattan distance `dist` of `point` (not itself)."""
    r0, c0 = point
    for r in range(max(0, r0 - dist), min(size, r0 + dist + 1)):
        for c in range(max(0, c0 - dist), min(size, c0 + dist + 1)):
            if (r, c) != point and abs(r - r0) + abs(c - c0) <= dist:
                yield r, c


def is_lone_stone(game, point, color):
    """True if a `color` stone at `point` would have no friendly stone
    within 2 steps but at least 2 enemy stones within 2 steps.
    (Looks at the board as it is, i.e. before the stone is played.)
    Such stones are easy to surround: in the baseline games every
    lone stone greedy played was captured."""
    enemy = other_color(color)
    friends = foes = 0
    for r, c in near(point, game.size):
        value = game.board[r][c]
        if value == color:
            friends += 1
        elif value == enemy:
            foes += 1
    return friends == 0 and foes >= 2


# ---------------------------------------------------------
# History: where has each color already lost stones?
# ---------------------------------------------------------

def points_where_captured(game):
    """{BLACK: set of points, WHITE: set of points} where that color's
    stones have been captured so far in this game. Found by replaying
    game.move_history from an empty board.
    (Positions built by hand, without a move history, have none.)"""
    return _replay_captures(game.size, tuple(game.move_history))


@lru_cache(maxsize=512)
def _replay_captures(size, history):
    # The answer depends only on the move list, so remember it: the
    # greedy agent asks the same question for every candidate move.
    lost = {BLACK: set(), WHITE: set()}
    replay = GoGame(size)
    for color, move in history:
        replay.current_player = color
        if move == "pass":
            replay.pass_turn()
            continue
        result = replay.play_move(*move)
        if result:
            lost[other_color(color)].update(result.captured)
    return {color: frozenset(points) for color, points in lost.items()}
