# =========================================================
# Reward function for scoring candidate moves
#
#   compute_reward(board, move, color, strategy) -> RewardResult
#
# Each rule is a small function that returns a RAW value
# (a count, or 1.0 / 0.0). compute_reward multiplies it by the
# weight from strategies.py and records it in the breakdown.
# Rules never change the real game: they look at copies.
# =========================================================

from dataclasses import dataclass, field

from go_engine import GoGame, MoveResult, other_color
from go_helpers import gives_two_eyes, is_lone_stone, points_where_captured
from strategies import STRATEGIES


@dataclass
class MoveContext:
    """Everything a rule may need about one candidate move."""
    before: GoGame          # board before the move (do not modify)
    after: GoGame           # board after the move
    point: tuple            # (row, col), or None for a pass
    color: str              # who is moving
    result: MoveResult      # captured stones etc. (None for a pass)


@dataclass
class RewardResult:
    """Total reward plus the weighted value of each rule.
    Unpacks like a pair:  total, breakdown = compute_reward(...)"""
    total: float
    breakdown: dict = field(default_factory=dict)
    illegal_reason: str = ""      # set when the move is illegal

    @property
    def legal(self):
        return not self.illegal_reason

    def __iter__(self):
        return iter((self.total, self.breakdown))


# ---------------------------------------------------------
# Rule registry
# ---------------------------------------------------------

RULES = {}        # name -> (function, applies_to_passes)


def rule(name, on_pass=False):
    """Register a rule under `name` (the key used in strategies.py).
    Rules about the stone's position skip passes unless on_pass=True."""
    def register(func):
        RULES[name] = (func, on_pass)
        return func
    return register


#---------------------------------------------------------
#Suggestions for new rules
#---------------------------------------------------------
#1. There should be a rule that rewards moves that increase the number of liberties of the player's own groups.
#2. There should be a rule that rewards moves that reduce the number of liberties of the opponent's groups.
#3. There should be a rule that penalizes moves that create "atari" situations for the player's own groups (i.e., putting them in danger of being captured).
#3.5 think about the possiblity of making rule 3 a positive reward
#4. There should be a rule that rewards moves that create "atari" situations for the opponent's groups (i.e., putting them in danger of being captured).

#Possible problems with two_eyes rule is that it multiple moves that create this. Also it may not
# take into account that the eyes are not safe if it isn't connected eyes.

# ---------------------------------------------------------
# Rules for the "aggressive" strategy
# ---------------------------------------------------------

@rule("center")
def center_bonus(ctx, params):
    """1.0 at the center point, shrinking linearly to 0.0 in the corners
    (Manhattan distance).
    Optional setting "until_move": N -> the pull to the center only
    matters in the opening, so after N moves the rule returns 0."""
    until = params.get("until_move")
    if until is not None and len(ctx.before.move_history) >= until:
        return 0.0
    row, col = ctx.point
    mid = (ctx.before.size - 1) / 2
    max_distance = 2 * mid
    return 1.0 - (abs(row - mid) + abs(col - mid)) / max_distance


@rule("capture")
def stones_captured(ctx, params):
    return float(len(ctx.result.captured))


@rule("liberty_connection")
def liberty_and_connection(ctx, params):
    """1.0 if the move takes a liberty from an enemy group while
    touching one of my own stones. Looks at the board BEFORE the move."""
    enemy = other_color(ctx.color)
    neighbors = [ctx.before.board[r][c] for r, c in ctx.before.neighbors[ctx.point]]
    return 1.0 if enemy in neighbors and ctx.color in neighbors else 0.0


@rule("two_eyes")
def makes_two_eyes(ctx, params):
    """1.0 if the group containing the new stone now has two eyes and
    none of the groups it joined already did."""
    row, col = ctx.point
    if not ctx.after.has_two_eyes(ctx.after.get_group(row, col)):
        return 0.0
    for r, c in ctx.before.neighbors[ctx.point]:
        if ctx.before.board[r][c] == ctx.color and ctx.before.has_two_eyes(ctx.before.get_group(r, c)):
            return 0.0
    return 1.0


def _edge_count(point, size):
    """How many board edges this point touches (0 inside, 1 on an edge, 2 in a corner)."""
    row, col = point
    return (row in (0, size - 1)) + (col in (0, size - 1))


@rule("corner")
def corner_move(ctx, params):
    return 1.0 if _edge_count(ctx.point, ctx.before.size) == 2 else 0.0


@rule("edge")
def edge_move(ctx, params):
    edges = _edge_count(ctx.point, ctx.before.size)
    if edges == 2 and not params.get("include_corners", False):
        return 0.0
    return 1.0 if edges else 0.0


# ---------------------------------------------------------
# Rules for the "tactical" strategy (round 1)
# They look at liberties after the move, so the agent can tell
# a stone that will survive from one that is about to be captured.
# ---------------------------------------------------------

def _new_group(ctx):
    """(stones, liberties) of the group the new stone belongs to, after the move."""
    return ctx.after.get_group_and_liberties(*ctx.point)


def _touching_enemy_groups(ctx):
    """Enemy groups next to the new stone after the move, each listed once,
    as (stones, liberties) pairs."""
    enemy = other_color(ctx.color)
    groups, seen = [], set()
    for r, c in ctx.after.neighbors[ctx.point]:
        if ctx.after.board[r][c] == enemy and (r, c) not in seen:
            stones, libs = ctx.after.get_group_and_liberties(r, c)
            seen |= stones
            groups.append((stones, libs))
    return groups


@rule("self_atari")
def self_atari(ctx, params):
    """1.0 if the move leaves its own group with a single liberty and
    captured nothing: the opponent can capture it on the very next turn.
    (A move that captures is allowed to end up in atari: that's how
    you take a ko or win a capturing race.)"""
    if ctx.result.captured:
        return 0.0
    _, libs = _new_group(ctx)
    return 1.0 if len(libs) == 1 else 0.0


@rule("losing_fight")
def losing_fight(ctx, params):
    """1.0 if the move starts a fight it will lose. Two cases:

    1. Losing a liberty race: the move captured nothing, the new group
       has 2 liberties or fewer, and it has fewer liberties than every
       enemy group it touches. The enemy can keep taking liberties and
       will capture first.
    2. Re-entering lost ground: my stones were already captured on this
       point earlier in the game, and 3 or more of its 4 sides are enemy
       stones or the board edge. Playing here again usually just feeds
       the opponent another prisoner."""
    if not ctx.result.captured:
        _, libs = _new_group(ctx)
        enemies = _touching_enemy_groups(ctx)
        if len(libs) <= 2 and enemies and all(len(libs) < len(e_libs) for _, e_libs in enemies):
            return 1.0

    enemy = other_color(ctx.color)
    sides = ctx.after.neighbors[ctx.point]
    closed = (4 - len(sides)) + sum(1 for r, c in sides if ctx.after.board[r][c] == enemy)
    if closed >= 3 and ctx.point in points_where_captured(ctx.before)[ctx.color]:
        return 1.0
    return 0.0


@rule("block_eye")
def block_eye(ctx, params):
    """1.0 if the OPPONENT could have played this point to give one of
    its groups two eyes. Taking that point first keeps their group
    killable (the "vital point")."""
    return 1.0 if gives_two_eyes(ctx.before, ctx.point, other_color(ctx.color)) else 0.0


@rule("lone_stone")
def lone_stone(ctx, params):
    """1.0 if no friendly stone is within 2 steps (Manhattan distance)
    but at least 2 enemy stones are. Same definition as analyze_games.py."""
    return 1.0 if is_lone_stone(ctx.before, ctx.point, ctx.color) else 0.0


@rule("atari_enemy")
def atari_enemy(ctx, params):
    """Number of enemy groups this move leaves with exactly 1 liberty
    (puts in atari). Each one is a threat the opponent must answer.
    Only groups touching the new stone can lose a liberty, and those
    all had 2+ liberties before (a group with 1 would have been captured)."""
    return float(sum(1 for _, libs in _touching_enemy_groups(ctx) if len(libs) == 1))


@rule("own_liberties")
def own_liberties(ctx, params):
    """Liberties of the new stone's group after the move, capped at
    "cap" (default 4) so this stays a small tie-breaker toward healthy
    shapes instead of rewarding huge groups."""
    _, libs = _new_group(ctx)
    return float(min(len(libs), params.get("cap", 4)))


@rule("terminal", on_pass=True)
def final_result(ctx, params):
    """Win/loss hook: +1 if `color` wins, -1 if it loses, 0 while the
    game is still going. Replace the body to reward score margin etc."""
    if not ctx.after.game_over():
        return 0.0
    return 1.0 if ctx.after.winner() == ctx.color else -1.0


# ---------------------------------------------------------
# Main entry point
# ---------------------------------------------------------

def get_strategy(strategy):
    """Accept a strategy name from STRATEGIES or a config dict."""
    if isinstance(strategy, dict):
        config = strategy
    elif strategy in STRATEGIES:
        config = STRATEGIES[strategy]
    else:
        raise ValueError(f"unknown strategy {strategy!r}; known: {sorted(STRATEGIES)}")

    unknown = set(config["rules"]) - set(RULES)
    if unknown:
        raise ValueError(f"strategy uses unknown rules {sorted(unknown)}; known: {sorted(RULES)}")
    return config


def compute_reward(board, move, color, strategy="aggressive"):
    """Score `move` for `color` on `board` (a GoGame, left unchanged).

    move: (row, col), or "pass" / None.
    Returns a RewardResult; illegal moves get the strategy's
    "illegal_move" reward and illegal_reason says why.
    """
    config = get_strategy(strategy)

    after = board.copy()
    after.current_player = color
    if move is None or move == "pass":
        point, result = None, None
        after.pass_turn()
    else:
        point = tuple(move)
        result = after.play_move(*point)
        if not result:
            return RewardResult(config.get("illegal_move", float("-inf")), {}, result.reason)

    ctx = MoveContext(board, after, point, color, result)
    breakdown = {}
    for name, settings in config["rules"].items():
        if not settings.get("enabled", True):
            continue
        func, on_pass = RULES[name]
        if point is None and not on_pass:
            continue
        # "+ 0.0" turns -0.0 (negative weight x 0) into a plain 0.0
        breakdown[name] = settings["weight"] * func(ctx, settings) + 0.0

    return RewardResult(sum(breakdown.values()), breakdown)


def format_breakdown(move, reward):
    """Readable one-move summary for debugging weights."""
    if not reward.legal:
        return f"{move}: ILLEGAL ({reward.illegal_reason}) -> {reward.total}"
    lines = [f"{move}: total {reward.total:+.2f}"]
    for name, value in reward.breakdown.items():
        lines.append(f"    {name:<20} {value:+8.2f}")
    return "\n".join(lines)
