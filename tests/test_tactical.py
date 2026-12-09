"""Round 1 reward rules ("tactical" strategy) and the shared helpers
in go_helpers.py."""
import json
from pathlib import Path

import pytest

from go_engine import BLACK, WHITE, GoGame
from go_helpers import gives_two_eyes, is_lone_stone, points_where_captured, two_eye_points
from reward import compute_reward
from strategies import STRATEGIES
from tests.test_reward import raw


def play_moves(moves):
    """A real game (with move history) from a list of (row, col)."""
    g = GoGame()
    for move in moves:
        assert g.play_move(*move), move
    return g


# ---------- aggressive and passive are unchanged ----------

def test_baseline_strategies_give_exactly_the_same_rewards_as_before():
    """tests/data/reward_snapshot.json was recorded with the reward code
    from before round 1: every point of 6 positions, both colors."""
    snapshot = json.loads((Path(__file__).parent / "data" / "reward_snapshot.json").read_text())
    for position in snapshot:
        g = GoGame()
        g.board = [list(row) for row in position["board"]]
        for key, (total, breakdown, reason) in position["rewards"].items():
            strategy, color, r, c = key.split()
            result = compute_reward(g, (int(r), int(c)), color, strategy)
            assert result.illegal_reason == reason, key
            if reason:
                continue
            assert result.total == total, key
            assert result.breakdown == breakdown, key


def test_tactical_starts_from_aggressive():
    aggressive, tactical = STRATEGIES["aggressive"]["rules"], STRATEGIES["tactical"]["rules"]
    for name, settings in aggressive.items():
        if name in ("two_eyes", "center"):
            continue
        assert tactical[name] == settings, name
    assert tactical["two_eyes"]["weight"] == 100
    assert tactical["center"]["until_move"] == 12


# ---------- center: until_move ----------

def test_center_turns_off_after_until_move():
    opening = [(0, c) for c in range(6)] + [(8, c) for c in range(6)]   # 12 moves
    g = play_moves(opening[:11])
    assert raw(g, (4, 4), "center", until_move=12) == 1.0
    g = play_moves(opening)
    assert raw(g, (4, 4), "center", until_move=12) == 0.0
    assert raw(g, (4, 4), "center") == 1.0               # no setting = always on


# ---------- self_atari ----------

def test_self_atari(board):
    g = board(["W", ".", "W"])                  # B at (1,0) keeps only (1,1)
    assert raw(g, (1, 0), "self_atari") == 1.0
    assert raw(g, (4, 4), "self_atari") == 0.0


def test_capturing_into_atari_is_not_self_atari(board):
    g = board([".BW.", "BW.W", ".BW."])          # ko shape: B (1,2) captures (1,1)
    assert raw(g, (1, 2), "self_atari") == 0.0


# ---------- losing_fight ----------

def test_losing_liberty_race(board):
    g = board([".W", ".W"])                      # W group has 4 liberties after B (1,0)
    assert raw(g, (1, 0), "losing_fight") == 1.0  # B has 2


def test_healthy_contact_is_not_a_losing_fight(board):
    g = board([".W", ".W"])
    assert raw(g, (2, 1), "losing_fight") == 0.0      # B keeps 3 liberties
    assert raw(board([".W", ".B"]), (0, 2), "losing_fight") == 0.0   # W left with 1
    assert raw(GoGame(), (0, 0), "losing_fight") == 0.0              # no enemy touched


def test_reentry_where_stones_died_is_a_losing_fight():
    # B (0,2) is captured by W (0,1), (0,3), (1,2)
    g = play_moves([(0, 2), (0, 1), (8, 8), (0, 3), (8, 7), (1, 2)])
    assert points_where_captured(g) == {BLACK: {(0, 2)}, WHITE: set()}
    # Now give B a healthy stone below, so the liberty-race test does
    # not fire: only the "re-entry" part of the rule can.
    g.board[1][2] = BLACK
    assert raw(g, (0, 2), "losing_fight") == 1.0


def test_same_shape_without_history_is_not_a_reentry(board):
    g = board([".W.W", "..B"])
    assert raw(g, (0, 2), "losing_fight") == 0.0


# ---------- block_eye ----------

def test_block_eye(board):
    g = board([".W..", "WWWW"])        # W at (0,3) would make the second eye
    assert two_eye_points(g, WHITE) == {(0, 3)}
    assert gives_two_eyes(g, (0, 3), WHITE)
    assert raw(g, (0, 3), "block_eye") == 1.0
    assert raw(g, (4, 4), "block_eye") == 0.0


# ---------- lone_stone ----------

def test_lone_stone(board):
    two_enemies = board(["", "", "", "", "..W...W"])
    assert is_lone_stone(two_enemies, (4, 4), BLACK)
    assert raw(two_enemies, (4, 4), "lone_stone") == 1.0
    with_friend = board(["", "", "....B", "", "..W...W"])
    assert raw(with_friend, (4, 4), "lone_stone") == 0.0
    one_enemy = board(["", "", "", "", "..W"])
    assert raw(one_enemy, (4, 4), "lone_stone") == 0.0


# ---------- atari_enemy ----------

def test_atari_enemy_counts_groups(board):
    assert raw(board([".W", ".B"]), (0, 2), "atari_enemy") == 1.0
    two = board(["", "", "....B", "...BW", "", "...BW", "....B"])
    assert raw(two, (4, 4), "atari_enemy") == 2.0
    assert raw(GoGame(), (4, 4), "atari_enemy") == 0.0


# ---------- own_liberties ----------

def test_own_liberties_is_capped(board):
    assert raw(GoGame(), (4, 4), "own_liberties") == 4.0
    assert raw(GoGame(), (0, 0), "own_liberties") == 2.0
    long_group = board(["", "", "", "", "BBBB"])
    assert raw(long_group, (4, 4), "own_liberties") == 4.0          # 11 liberties, capped
    assert raw(long_group, (4, 4), "own_liberties", cap=20) == 11.0


# ---------- the full strategy ----------

def test_tactical_avoids_self_atari_that_aggressive_likes(board):
    # B (1,1) touches W and the B stone at (1,0) (+60 liberty_connection),
    # but the joined group keeps only 1 liberty, at (1,2).
    g = board(["WW", "B.", "WW"])
    assert compute_reward(g, (1, 1), BLACK, "aggressive").total > 0
    assert compute_reward(g, (1, 1), BLACK, "tactical").total < 0


@pytest.mark.parametrize("rule", ["self_atari", "losing_fight", "block_eye", "lone_stone",
                                  "atari_enemy", "own_liberties"])
def test_new_rules_skip_passes(rule):
    config = {"rules": {rule: {"weight": 1}}}
    assert compute_reward(GoGame(), "pass", BLACK, config).breakdown == {}
