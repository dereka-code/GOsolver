# =========================================================
# Monte Carlo Tree Search (MCTS) agent, the simple "UCT" version.
#
#   mcts_decide(game, color, playouts=400)      -> Decision
#   mcts_decide(game, color, time_limit=2.0)    -> Decision
#
# How it works (one "playout" = one trip through these 4 steps):
#   1. SELECT:    start at the current position and walk down the tree,
#                 always taking the child with the best UCB score
#                 (good win rate + a bonus for moves we've barely tried).
#   2. EXPAND:    at the first position that still has untried moves,
#                 try one of them and add it to the tree.
#   3. SIMULATE:  from there, both sides play RANDOM moves to the end
#                 of the game (never filling their own eyes).
#   4. BACKUP:    walk back up the path and record who won in every
#                 node we passed through.
# After all playouts, play the move that was visited most often.
#
# Two flavors:
#   prior=None          pure MCTS: no Go knowledge besides the rules.
#   prior="aggressive"  your reward function (any strategy name) ranks
#                       the moves at each new position. MCTS tries the
#                       best-ranked moves first and gives them a bonus
#                       that fades as real playout results come in
#                       ("progressive bias"). It also looks at only the
#                       top-ranked moves at first and widens the list
#                       as visits grow ("progressive widening").
#                       Much stronger at low
#                       playout counts, because it stops wasting
#                       playouts on obviously bad moves.
# =========================================================

import math
import random
import time

from agent import Decision, leading
from go_engine import EMPTY, other_color
from reward import compute_reward

EXPLORATION = 1.4          # the "C" in UCB. Higher = explore more.
PRIOR_WEIGHT = 2.0         # how much the reward-function bonus counts
WIDENING = 2.0             # with a prior: a position with N visits looks at
                           # only its top 1 + WIDENING*sqrt(N) moves
MAX_PLAYOUT_MOVES = 200    # safety cap so a random game always ends


class Node:
    """One position in the search tree, reached by playing `move`."""

    def __init__(self, move, parent, just_moved, untried, priors=None, prior=0.0):
        self.move = move                # (row, col) or "pass" that led here
        self.parent = parent
        self.just_moved = just_moved    # color that played `move`
        self.children = []
        self.untried = untried          # moves not expanded yet (best last)
        self.priors = priors or {}      # move -> 0..1 score from the reward function
        self.prior = prior              # this node's own 0..1 score
        self.visits = 0
        self.wins = 0.0                 # wins for `just_moved`

    def ucb_child(self, c, prior_weight=PRIOR_WEIGHT):
        """Child with the highest score:
            win rate
          + c * sqrt(ln(parent visits) / child visits)     (explore)
          + prior_weight * prior / (1 + child visits)       (reward bonus, fades)"""
        log_n = math.log(self.visits)
        return max(
            self.children,
            key=lambda ch: ch.wins / ch.visits
            + c * math.sqrt(log_n / ch.visits)
            + prior_weight * ch.prior / (1 + ch.visits),
        )


def tree_moves(game, rng, prior=None):
    """Moves the tree considers for the player to move: empty points
    that aren't their own eye. (Legality is checked later, when a move
    is actually expanded; that is much cheaper than checking all of
    them up front.) Passing is added when the board offers nothing,
    or right after the opponent passed, so the search can discover
    that ending the game wins."""
    color = game.current_player
    board = game.board
    moves = [
        (r, c)
        for r in range(game.size)
        for c in range(game.size)
        if board[r][c] == EMPTY and not game.is_eye(r, c, color)
    ]
    last = game.move_history[-1] if game.move_history else None
    if not moves or (last and last[1] == "pass"):
        moves.append("pass")
    rng.shuffle(moves)
    if not prior:
        return moves, {}

    # Score each move with the reward function, then rescale to 0..1.
    color_scores = {}
    for move in moves:
        if move == "pass":
            continue
        reward = compute_reward(game, move, color, prior)
        if reward.legal:
            color_scores[move] = reward.total
    if not color_scores:
        return moves, {}
    low, high = min(color_scores.values()), max(color_scores.values())
    spread = (high - low) or 1.0
    priors = {m: (v - low) / spread for m, v in color_scores.items()}
    moves = [m for m in moves if m == "pass" or m in priors]     # drop illegal moves
    moves.sort(key=lambda m: priors.get(m, 0.0))                 # best last: pop() takes it
    return moves, priors


def can_expand(node, widen):
    """Should this node add a new child now? Pure MCTS: whenever it has
    untried moves. With a prior: only while it has fewer children than
    its visit count allows, so playouts concentrate on the best moves."""
    if not node.untried:
        return False
    if not widen:
        return True
    return len(node.children) < 1 + int(WIDENING * math.sqrt(node.visits))


def apply(game, move):
    if move == "pass":
        game.pass_turn()
    else:
        game.play_move(*move)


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


def search(game, playouts=400, time_limit=None, rng=None, c=EXPLORATION, prior=None):
    """Run MCTS from `game` (left unchanged) for the player to move.
    Stops after `playouts` playouts, or after `time_limit` seconds if given.
    prior: a strategy name to guide the search with the reward function.
    Returns the root Node, whose children hold the statistics."""
    rng = rng or random
    root_game = game.copy()
    root = Node(None, None, other_color(game.current_player), *tree_moves(root_game, rng, prior))

    widen = bool(prior)
    deadline = time.time() + time_limit if time_limit else None
    done = 0
    while (done < playouts) if deadline is None else (time.time() < deadline):
        node, sim = root, root_game.copy()

        # 1. SELECT
        while node.children and not can_expand(node, widen):
            node = node.ucb_child(c)
            apply(sim, node.move)

        # 2. EXPAND
        while can_expand(node, widen) and not sim.game_over():
            move = node.untried.pop()
            mover = sim.current_player
            if move != "pass" and not sim.play_move(*move):
                continue                    # illegal here (suicide/ko): drop it
            if move == "pass":
                sim.pass_turn()
            untried, priors = ([], {}) if sim.game_over() else tree_moves(sim, rng, prior)
            child = Node(move, node, mover, untried, priors, node.priors.get(move, 0.0))
            node.children.append(child)
            node = child
            break

        # 3. SIMULATE
        winner = random_playout(sim, rng)

        # 4. BACKUP
        while node is not None:
            node.visits += 1
            if node.just_moved == winner:
                node.wins += 1
            node = node.parent
        done += 1

    return root


def mcts_decide(game, color, playouts=400, time_limit=None, rng=None, c=EXPLORATION, prior=None):
    """Pick a move for `color` with MCTS. Same pass rule as the greedy
    agent: if the opponent just passed and I'm ahead, pass and win."""
    last = game.move_history[-1] if game.move_history else None
    if last == (other_color(color), "pass") and leading(game, color):
        return Decision("pass", why="opponent passed and I'm ahead")

    if game.current_player != color:
        game = game.copy()
        game.current_player = color

    root = search(game, playouts, time_limit, rng, c, prior)
    if not root.children:
        return Decision("pass", why="no useful moves left")

    best = max(root.children, key=lambda ch: ch.visits)
    rate = best.wins / best.visits
    return Decision(best.move, why=f"MCTS: won {rate:.0%} of {best.visits} playouts "
                                   f"({root.visits} total)")


def top_moves(root, n=5):
    """The n most-visited moves as (move, visits, win rate), for debugging."""
    kids = sorted(root.children, key=lambda ch: ch.visits, reverse=True)[:n]
    return [(ch.move, ch.visits, ch.wins / ch.visits) for ch in kids]
