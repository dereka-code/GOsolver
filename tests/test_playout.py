"""Heavy playouts, score-aware MCTS, and the new options that reach them
(tournament specs, GTP flags, GameSession)."""
import io
import random

import pytest

from go_engine import BLACK, WHITE, GoGame
from gtp import make_move_fn, serve
from mcts import SCORE_WEIGHT, mcts_decide, playout_value, search
from playout import _capture_move, _escape_move, _safe_random_move, heavy_playout, random_playout
from session import GameSession
from tests.test_mcts import BIG_ATARI
from tournament import make_player


# ---------- engine look-ahead helpers ----------

def test_try_move_counts_liberties_without_changing_the_game(board):
    g = board(["W", ".", "W"])
    key = g.board_key()
    result, libs = g.try_move(1, 0, BLACK)
    assert result and libs == 1 and g.board_key() == key
    result, libs = g.try_move(4, 4, BLACK, limit=2)
    assert libs == 2                                   # stops counting at 2
    result, libs = board([".W", "W"]).try_move(0, 0, BLACK)
    assert not result and result.reason == "suicide" and libs == 0


def test_liberties_up_to_stops_early(board):
    g = board(["", "", "", "", "BBBB"])
    assert len(g.liberties_up_to(4, 0, 2)) == 2
    assert len(g.liberties_up_to(4, 0, 100)) == 9


# ---------- heavy policy ----------

def test_heavy_captures_a_stone_that_walked_into_atari(board):
    g = board(["B", "W", "B"])                  # W (1,0) has one liberty, (1,1)
    g.move_history = [(WHITE, (1, 0))]
    assert _capture_move(g, BLACK) == (1, 1)


def test_heavy_captures_a_group_i_put_in_atari_last_turn(board):
    g = board(["B", "W", ".", "", "", "", "", "", "....W"])
    g.board[2][0] = BLACK                        # my previous move, at (2,0)
    g.move_history = [(BLACK, (2, 0)), (WHITE, (8, 4))]
    assert _capture_move(g, BLACK) == (1, 1)


def test_heavy_escapes_atari_by_extending(board):
    g = board(["W", "B", "W"])                  # W (2,0) just put B (1,0) in atari
    g.move_history = [(WHITE, (2, 0))]
    assert _escape_move(g, BLACK) == (1, 1)


def test_heavy_does_not_extend_into_a_dead_end(board):
    g = board([".W", "BW", "W"])                # extending to (0,0) would be suicide
    g.move_history = [(WHITE, (1, 1))]
    assert _escape_move(g, BLACK) is None


def test_heavy_random_moves_are_never_self_atari():
    g = GoGame()
    random_playout(g, random.Random(3), max_moves=60)   # a crowded position
    color = g.current_player
    points = [(r, c) for r in range(9) for c in range(9)]
    rng = random.Random(0)
    for _ in range(200):
        move = _safe_random_move(g, color, points, rng.random)
        assert move is not None
        assert not g.is_eye(*move, color)
        result, libs = g.try_move(*move, color)
        assert result and (libs >= 2 or result.captured)


def test_heavy_playout_finishes_with_a_winner():
    g = GoGame()
    assert heavy_playout(g, random.Random(0)) in (BLACK, WHITE)
    assert g.game_over() or len(g.move_history) == 200


# ---------- score-aware backup ----------

def test_playout_value_adds_a_small_margin_bonus():
    assert playout_value({BLACK: 50, WHITE: 30.5}, BLACK) == pytest.approx(1 + SCORE_WEIGHT * 19.5 / 40)
    assert playout_value({BLACK: 50, WHITE: 30.5}, WHITE) == pytest.approx(-SCORE_WEIGHT * 19.5 / 40)
    assert playout_value({BLACK: 80, WHITE: 1.5}, BLACK) == pytest.approx(1 + SCORE_WEIGHT)  # clamped
    # a narrow win is still worth far more than a narrow loss: winning comes first
    narrow_win = playout_value({BLACK: 41, WHITE: 40.5}, BLACK)
    narrow_loss = playout_value({BLACK: 40, WHITE: 40.5}, BLACK)
    assert narrow_win > 0.99 and narrow_loss < 0.01


def test_search_tracks_wins_and_values():
    root = search(GoGame(), playouts=80, rng=random.Random(0), policy="heavy")
    assert root.visits == 80
    for ch in root.children:
        assert 0 <= ch.wins <= ch.visits
        assert -SCORE_WEIGHT * ch.visits <= ch.value <= (1 + SCORE_WEIGHT) * ch.visits


def test_heavy_guided_mcts_captures_a_game_deciding_group(board):
    decision = mcts_decide(board(BIG_ATARI), BLACK, playouts=100, rng=random.Random(0),
                           prior="tactical", policy="heavy")
    assert decision.move == (3, 4)


def test_unknown_policy_raises():
    with pytest.raises(ValueError):
        search(GoGame(), playouts=5, policy="smart")


# ---------- options reach the agent ----------

def test_tournament_spec_with_policy():
    rng = random.Random(0)
    p = make_player("mcts:200:tactical:heavy", rng)
    assert (p.playouts, p.prior, p.policy, p.name) == (200, "tactical", "heavy", "mcts:200:tactical:heavy")
    pure_heavy = make_player("mcts:50::heavy", rng)
    assert pure_heavy.prior is None and pure_heavy.policy == "heavy"
    assert make_player("mcts:50:tactical", rng).policy == "random"
    with pytest.raises(ValueError):
        make_player("mcts:50:tactical:smart", rng)


def test_gtp_engine_with_prior_and_policy():
    choose = make_move_fn("mcts", "aggressive", 20, None, random.Random(0), "tactical", "heavy")
    out = io.StringIO()
    serve(choose, inp=io.StringIO("boardsize 9\nclear_board\ngenmove B\nquit\n"), out=out)
    answers = [a.strip() for a in out.getvalue().split("\n\n") if a.strip()]
    assert answers[2].startswith("= ") and answers[2] != "= pass"


def test_session_with_heavy_mcts():
    s = GameSession(BLACK, "tactical", seed=0, mcts_playouts=20, mcts_policy="heavy")
    assert s.human_move((4, 4))
    assert s.state()["agent_move"]["why"].startswith("MCTS")
    with pytest.raises(ValueError):
        GameSession(BLACK, mcts_playouts=20, mcts_policy="smart")
