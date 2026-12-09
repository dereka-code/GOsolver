"""Dead-stone estimate (ownership.py) and the pass decision that uses it."""
import random

from agent import decide, leading
from go_engine import BLACK, WHITE
from ownership import dead_stones, estimate_ownership, score_with_dead_removed

# Both sides are alive with three real eyes each. The black stone at
# (6,7) sits inside White's area with one liberty: it is dead.
DEAD_STONE_ROWS = [
    "BBBBWWWWW",
    "B.BBW.WWW",
    "BBBBWWWWW",
    "BBBBWWW.W",
    "B.BBWWWWW",
    "BBBBWWWWW",
    "BBBBWW.BW",
    "B.BBWWWWW",
    "BBBBW.WWW",
]


def test_ownership_finds_the_dead_stone(board):
    g = board(DEAD_STONE_ROWS)
    share = estimate_ownership(g, playouts=20, rng=random.Random(0))
    assert share[WHITE][6][7] >= 0.8
    assert share[BLACK][0][0] == 1.0 and share[WHITE][0][8] == 1.0
    assert dead_stones(g, playouts=20, rng=random.Random(0)) == {(6, 7)}


def test_score_with_dead_removed_gives_the_point_to_the_owner(board):
    g = board(DEAD_STONE_ROWS)
    plain = g.score()
    fixed = score_with_dead_removed(g, playouts=20, rng=random.Random(0))
    assert fixed[BLACK] == plain[BLACK] - 1            # the dead stone
    assert fixed[WHITE] == plain[WHITE] + 2            # its point + the empty point next to it
    assert ["".join(row) for row in g.board] == DEAD_STONE_ROWS   # game unchanged


def test_agent_does_not_pass_on_a_lead_made_of_dead_stones(board):
    g = board(DEAD_STONE_ROWS, to_move=WHITE)
    plain = g.score()
    # komi chosen so Black is 1 point ahead counting the dead stone,
    # and 1 point behind once it is removed
    g.komi = plain[BLACK] - (plain[WHITE] - g.komi) - 1
    assert g.score()[BLACK] > g.score()[WHITE]
    g.pass_turn()
    assert not leading(g, BLACK, random.Random(0))
    assert "ahead" not in decide(g, BLACK, rng=random.Random(0)).why


def test_final_count_removes_dead_stones_and_shows_the_parts(board):
    from ownership import final_count
    g = board(DEAD_STONE_ROWS)
    g.captures = {BLACK: 2, WHITE: 3}
    f = final_count(g, playouts=20, rng=random.Random(0))
    assert f["dead"] == [[6, 7]]
    assert f["owners"][6][7] == WHITE and f["owners"][6][6] == WHITE and f["owners"][1][1] == BLACK
    assert f["stones"] == {BLACK: 33, WHITE: 40}
    assert f["territory"] == {BLACK: 3, WHITE: 5}            # 3 eyes + the dead stone's 2 points
    assert f["area_total"] == {BLACK: 36, WHITE: 52.5} and f["winner"] == WHITE
    assert f["prisoners"] == {BLACK: 2, WHITE: 3 + 1}        # captures + opponent's dead stones
    assert f["territory_total"] == {BLACK: 5, WHITE: 16.5} and f["territory_winner"] == WHITE


def test_session_reports_the_final_count_only_when_the_game_is_over():
    import json
    from session import GameSession
    s = GameSession(BLACK, seed=0)
    assert s.state()["final"] is None and s.state()["winner"] is None
    s.game.board = [list(row) for row in DEAD_STONE_ROWS]
    s.game.pass_turn(); s.game.pass_turn()
    state = s.state()
    assert state["final"]["dead"] == [[6, 7]]
    assert state["score"] == state["final"]["area_total"] and state["winner"] == WHITE
    assert s.state()["final"] is state["final"]               # worked out once
    json.dumps(state)
