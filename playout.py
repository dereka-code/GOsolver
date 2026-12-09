# =========================================================
# Quick "practice games" played to the end from a position.
# MCTS uses them to judge moves, and ownership.py uses them to
# guess which stones are dead.
#
#   random_playout(game, rng)  -> winner ("B" or "W"); changes `game`
# =========================================================

from go_engine import EMPTY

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
