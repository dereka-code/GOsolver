import io
import random
import time

from go_engine import BLACK, WHITE, GoGame
from gtp import from_gtp, parse_final_score, serve, to_gtp
from mcts import mcts_decide, random_playout, search, top_moves
from tournament import RandomPlayer, elo_difference, make_player, play_game, to_sgf, wilson_interval


# ---------- MCTS ----------

# 27 White stones on rows 0-2 with one liberty left at (3, 4).
# Capturing there wins the game; otherwise White connects to (4, 4) and escapes.
BIG_ATARI = ["WWWWWWWWW", "WWWWWWWWW", "WWWWWWWWW", "BBBB.BBBB", "....W...."]


def test_pure_mcts_captures_a_game_deciding_group(board):
    # Pure MCTS needs ~1000 playouts here (at 300 it can't tell moves apart yet).
    g = board(BIG_ATARI)
    assert mcts_decide(g, BLACK, playouts=1000, rng=random.Random(0)).move == (3, 4)


def test_guided_mcts_captures_a_game_deciding_group(board):
    # Guided by the reward function, 100 playouts are enough.
    g = board(BIG_ATARI)
    decision = mcts_decide(g, BLACK, playouts=100, rng=random.Random(0), prior="aggressive")
    assert decision.move == (3, 4)


def test_guided_search_focuses_on_fewer_moves():
    pure = search(GoGame(), playouts=200, rng=random.Random(0))
    guided = search(GoGame(), playouts=200, rng=random.Random(0), prior="aggressive")
    assert len(guided.children) < len(pure.children)


def test_search_does_not_change_the_game(board):
    g = board(["W", "BB"])
    key = g.board_key()
    search(g, playouts=50, rng=random.Random(0))
    assert g.board_key() == key and g.current_player == BLACK and not g.move_history


def test_never_fills_own_eye(board):
    g = board([".B.B", "BBBB"])
    root = search(g, playouts=100, rng=random.Random(0))
    assert all(ch.move not in [(0, 0), (0, 2)] for ch in root.children)


def test_passes_when_opponent_passed_and_ahead(board):
    g = board(["BBB", "BBB", "BBB"], to_move=WHITE)
    g.pass_turn()
    assert mcts_decide(g, BLACK, playouts=10).move == "pass"


def test_time_limit_is_respected():
    start = time.time()
    mcts_decide(GoGame(), BLACK, time_limit=0.5, rng=random.Random(0))
    assert time.time() - start < 1.5


def test_stats_add_up():
    root = search(GoGame(), playouts=120, rng=random.Random(1))
    assert root.visits == 120 and sum(ch.visits for ch in root.children) == 120
    assert len(top_moves(root, 3)) == 3


def test_random_playout_finishes_with_a_winner():
    assert random_playout(GoGame(), random.Random(0)) in (BLACK, WHITE)


# ---------- GTP ----------

def test_gtp_coordinates_round_trip():
    assert to_gtp((0, 0), 9) == "A9" and to_gtp((8, 8), 9) == "J1" and to_gtp((4, 4), 9) == "E5"
    for move in [(0, 0), (3, 7), (8, 8), "pass"]:
        assert from_gtp(to_gtp(move, 9), 9) == move


def test_parse_final_score():
    assert parse_final_score("B+3.5") == (BLACK, 3.5)
    assert parse_final_score("W+12") == (WHITE, 12.0)
    assert parse_final_score("0") == (None, 0.0)


def test_gtp_server_answers_commands():
    commands = "boardsize 9\nclear_board\nplay B E5\ngenmove W\nfinal_score\nbogus\nquit\n"
    out = io.StringIO()
    serve(lambda g, c: (0, 0), inp=io.StringIO(commands), out=out)
    answers = [a.strip() for a in out.getvalue().split("\n\n") if a.strip()]
    assert answers[3] == "= A9"            # our "engine" always plays (0, 0)
    assert answers[4].startswith("= W+")    # one Black stone vs komi 7.5... plus territory
    assert answers[5].startswith("?")      # unknown command


# ---------- tournament ----------

def test_wilson_interval_and_elo():
    lo, hi = wilson_interval(8, 10)
    assert 0.4 < lo < 0.8 < hi <= 1.0
    assert elo_difference(0.5) == 0 and elo_difference(0.75) > 0 > elo_difference(0.25)


def test_player_specs():
    rng = random.Random(0)
    assert make_player("random", rng).name == "random"
    assert make_player("greedy:passive", rng).strategy == "passive"
    assert make_player("mcts:2s", rng).time_limit == 2.0
    assert make_player("fast=mcts:50", rng).name == "fast"
    guided = make_player("mcts:300:passive", rng)
    assert guided.playouts == 300 and guided.prior == "passive"


def test_random_game_finishes_and_exports_sgf():
    rng = random.Random(0)
    result = play_game(RandomPlayer("a", rng), RandomPlayer("b", rng))
    assert result["winner"] in (BLACK, WHITE) and result["moves"] > 0
    sgf = to_sgf(result, "a", "b")
    assert sgf.startswith("(;GM[1]") and "SZ[9]" in sgf
