# =========================================================
# Which stones are dead? Estimate it by playing it out.
#
#   estimate_ownership(game, playouts=30)  -> share of playouts each color
#                                             ends up owning each point
#   score_with_dead_removed(game)          -> like game.score(), but stones
#                                             that are clearly dead are removed
#
# Why: game.score() counts every stone on the board as alive. A stone
# sitting helpless inside the opponent's territory still counts as a
# point for its owner, so an agent can think it's ahead when it isn't
# and pass too early. Real Go scoring removes dead stones first.
#
# How: from the current position, play many quick random games to the
# end. A stone whose point the OPPONENT owns at the end of nearly every
# game (80%+) can't be saved, so we treat it as dead.
# =========================================================

import random

from go_engine import BLACK, EMPTY, WHITE, other_color
from playout import random_playout

DEAD_THRESHOLD = 0.8       # opponent owns the point in 80%+ of playouts -> dead


def area_owners(game):
    """Owner of every point under area scoring: a stone belongs to its
    color; an empty region belongs to a color if only that color's
    stones border it; otherwise nobody (None).
    Returns a size x size grid."""
    size = game.size
    owners = [[None] * size for _ in range(size)]
    seen = set()
    for r in range(size):
        for c in range(size):
            value = game.board[r][c]
            if value != EMPTY:
                owners[r][c] = value
                continue
            if (r, c) in seen:
                continue
            # flood fill the empty region and note who borders it
            region, borders, stack = {(r, c)}, set(), [(r, c)]
            while stack:
                point = stack.pop()
                for nr, nc in game.neighbors[point]:
                    v = game.board[nr][nc]
                    if v == EMPTY and (nr, nc) not in region:
                        region.add((nr, nc))
                        stack.append((nr, nc))
                    elif v != EMPTY:
                        borders.add(v)
            seen |= region
            if len(borders) == 1:
                owner = borders.pop()
                for pr, pc in region:
                    owners[pr][pc] = owner
    return owners


def estimate_ownership(game, playouts=30, rng=None):
    """Play `playouts` random games from `game` (left unchanged) and
    return {BLACK: grid, WHITE: grid}, where grid[r][c] is the share
    (0.0 to 1.0) of games in which that color owned (r, c) at the end."""
    rng = rng or random
    size = game.size
    counts = {BLACK: [[0] * size for _ in range(size)],
              WHITE: [[0] * size for _ in range(size)]}
    for _ in range(playouts):
        sim = game.copy()
        # Forget an earlier pass: otherwise, right after the opponent
        # passed, one pass by a player with nothing to do would end the
        # practice game before the dead stones are actually captured.
        sim.consecutive_passes = 0
        random_playout(sim, rng)
        owners = area_owners(sim)
        for r in range(size):
            for c in range(size):
                if owners[r][c] is not None:
                    counts[owners[r][c]][r][c] += 1
    return {color: [[n / playouts for n in row] for row in grid]
            for color, grid in counts.items()}


def dead_stones(game, playouts=30, rng=None, threshold=DEAD_THRESHOLD):
    """Stones whose point the opponent owns in at least `threshold`
    of the random playouts. Returns a set of (row, col)."""
    share = estimate_ownership(game, playouts, rng)
    dead = set()
    for r in range(game.size):
        for c in range(game.size):
            stone = game.board[r][c]
            if stone != EMPTY and share[other_color(stone)][r][c] >= threshold:
                dead.add((r, c))
    return dead


def score_with_dead_removed(game, playouts=30, rng=None, threshold=DEAD_THRESHOLD):
    """game.score() after taking dead stones off the board, so their
    points go to the player who surrounds them. `game` is unchanged."""
    cleaned = game.copy()
    for r, c in dead_stones(game, playouts, rng, threshold):
        cleaned.board[r][c] = EMPTY
    return cleaned.score()
