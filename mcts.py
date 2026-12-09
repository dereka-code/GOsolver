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
#                 of the game (never filling their own eyes), or with
#                 policy="heavy" slightly smarter ones (see playout.py).
#   4. BACKUP:    walk back up the path and record who won in every
#                 node we passed through. The value backed up is
#                 1 for a win (0 for a loss) plus a small bonus or
#                 penalty for the score margin (SCORE_WEIGHT below).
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
from go_engine import BLACK, EMPTY, WHITE, other_color
from playout import MAX_PLAYOUT_MOVES, PLAYOUT_POLICIES, random_playout   # noqa: F401 (re-exported)
from reward import compute_reward

EXPLORATION = 1.4          # the "C" in UCB. Higher = explore more.
PRIOR_WEIGHT = 2.0         # how much the reward-function bonus counts
SCORE_WEIGHT = 0.1         # how much the score margin counts next to win/loss.
                           # Without it, once a game is decided every move
                           # looks the same, so throwing stones away costs
                           # nothing. Kept small so winning always comes first.
SCORE_SCALE = 40           # a margin of 40+ points counts as the full bonus
WIDENING = 2.0             # with a prior: a position with N visits looks at
                           # only its top 1 + WIDENING*sqrt(N) moves


class Node:
    """One position in the search tree, reached by playing `move`."""

    def __init__(self, move, parent, just_moved, untried, priors=None, prior=0.0):
        self.move = move                # (row, col) or "pass" that led here
        self.parent = parent
        self.just_moved = just_moved    # color that played `move`
        self.children = []
        self.untried = untried          # moves not expanded yet (best last);
                                        # None = not worked out yet (see search)
        self.priors = priors or {}      # move -> 0..1 score from the reward function
        self.prior = prior              # this node's own 0..1 score
        self.visits = 0
        self.wins = 0                   # playouts won by `just_moved`
        self.value = 0.0                # wins + score bonus, used to pick moves

    def ucb_child(self, c, prior_weight=PRIOR_WEIGHT):
        """Child with the highest score:
            win rate
          + c * sqrt(ln(parent visits) / child visits)     (explore)
          + prior_weight * prior / (1 + child visits)       (reward bonus, fades)"""
        log_n = math.log(self.visits)
        return max(
            self.children,
            key=lambda ch: ch.value / ch.visits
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


def playout_value(score, color):
    """What one finished practice game is worth to `color`:
    1 for a win (0 for a loss) + SCORE_WEIGHT * margin/SCORE_SCALE,
    with the margin term clamped to -1..1."""
    winner = BLACK if score[BLACK] > score[WHITE] else WHITE   # same rule as GoGame.winner()
    margin = score[color] - score[other_color(color)]
    bonus = max(-1.0, min(1.0, margin / SCORE_SCALE))
    return (1.0 if color == winner else 0.0) + SCORE_WEIGHT * bonus


def search(game, playouts=400, time_limit=None, rng=None, c=EXPLORATION, prior=None,
           policy="random"):
    """Run MCTS from `game` (left unchanged) for the player to move.
    Stops after `playouts` playouts, or after `time_limit` seconds if given.
    prior: a strategy name to guide the search with the reward function.
    policy: how practice games are played, "random" or "heavy".
    Returns the root Node, whose children hold the statistics."""
    rng = rng or random
    if policy not in PLAYOUT_POLICIES:
        raise ValueError(f"unknown playout policy {policy!r}; known: {sorted(PLAYOUT_POLICIES)}")
    play_out = PLAYOUT_POLICIES[policy]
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
        # A node's own move list (and its reward priors, the expensive
        # part) is worked out the first time the search comes back to
        # it, not when it is created: most new nodes are leaves that
        # are never visited again, so their moves are never needed.
        if node.untried is None:
            node.untried, node.priors = tree_moves(sim, rng, prior)
        while can_expand(node, widen) and not sim.game_over():
            move = node.untried.pop()
            mover = sim.current_player
            if move != "pass" and not sim.play_move(*move):
                continue                    # illegal here (suicide/ko): drop it
            if move == "pass":
                sim.pass_turn()
            untried = [] if sim.game_over() else None       # filled in on the next visit
            child = Node(move, node, mover, untried, prior=node.priors.get(move, 0.0))
            node.children.append(child)
            node = child
            break

        # 3. SIMULATE
        play_out(sim, rng)
        score = sim.score()
        winner = BLACK if score[BLACK] > score[WHITE] else WHITE
        values = {BLACK: playout_value(score, BLACK), WHITE: playout_value(score, WHITE)}

        # 4. BACKUP: each node counts the result from the side of the
        #    player who made its move
        while node is not None:
            node.visits += 1
            node.value += values[node.just_moved]
            if node.just_moved == winner:
                node.wins += 1
            node = node.parent
        done += 1

    return root


def mcts_decide(game, color, playouts=400, time_limit=None, rng=None, c=EXPLORATION, prior=None,
                policy="random"):
    """Pick a move for `color` with MCTS. Same pass rule as the greedy
    agent: if the opponent just passed and I'm ahead, pass and win."""
    last = game.move_history[-1] if game.move_history else None
    if last == (other_color(color), "pass") and leading(game, color, rng):
        return Decision("pass", why="opponent passed and I'm ahead")

    if game.current_player != color:
        game = game.copy()
        game.current_player = color

    root = search(game, playouts, time_limit, rng, c, prior, policy)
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
