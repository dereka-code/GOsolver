"""The sped-up engine (go_engine.py) must play by exactly the same rules
as the frozen pre-speed-up copy (tests/reference_engine.py).

Both engines play the same 300 random games. After every move we check
that the boards, captures, whose turn it is, the legality of every
point (for both colors) and the score/winner all agree."""
import random

import pytest

from go_engine import EMPTY, GoGame
from tests.reference_engine import GoGame as ReferenceGame

GAMES = 300
SIZES = (5, 7, 9)         # small boards make many more captures and kos per move


def legality(game):
    """For both colors: the reason every empty point is illegal ("" if legal)."""
    out = {}
    for player in ("B", "W"):
        for r in range(game.size):
            for c in range(game.size):
                if game.board[r][c] == EMPTY:
                    result, _ = game._apply_move(r, c, player)
                    if result:          # undo, like is_legal does
                        game.board[r][c] = EMPTY
                        for sr, sc in result.captured:
                            game.board[sr][sc] = "W" if player == "B" else "B"
                    out[player, r, c] = result.reason
    return out


def same_state(new, ref):
    assert new.board == ref.board
    assert new.captures == ref.captures
    assert new.current_player == ref.current_player
    assert new.consecutive_passes == ref.consecutive_passes
    assert new.move_history == ref.move_history
    assert new.score() == ref.score()
    assert new.winner() == ref.winner()


@pytest.mark.parametrize("superko", [False, True])
def test_new_engine_matches_reference_engine(superko):
    rng = random.Random(12345 + superko)
    ko_rejections = captures = 0
    for game_number in range(GAMES // 2):
        size = SIZES[game_number % len(SIZES)]
        new, ref = GoGame(size, superko=superko), ReferenceGame(size, superko=superko)
        for _ in range(2 * size * size):
            if ref.game_over():
                break
            legal_new, legal_ref = legality(new), legality(ref)
            assert legal_new == legal_ref
            ko_rejections += sum(1 for reason in legal_ref.values() if reason == "ko")

            color = ref.current_player
            # Mostly non-eye moves (like a playout), sometimes any legal
            # move (fills eyes -> more captures), sometimes a pass.
            moves = [(c, r, k) for (c, r, k), reason in legal_ref.items() if c == color and not reason]
            non_eye = [m for m in moves if not ref.is_eye(m[1], m[2], color)]
            roll = rng.random()
            if roll < 0.03 or not moves:
                new.pass_turn()
                ref.pass_turn()
            else:
                pool = moves if roll < 0.15 or not non_eye else non_eye
                _, r, c = pool[int(rng.random() * len(pool))]
                result_new, result_ref = new.play_move(r, c), ref.play_move(r, c)
                assert bool(result_new) and bool(result_ref)
                assert sorted(result_new.captured) == sorted(result_ref.captured)
                captures += len(result_ref.captured)

            same_state(new, ref)
            # copies must behave the same as well
            if rng.random() < 0.05:
                new, ref = new.copy(), ref.copy()

    # make sure the games actually exercised captures and ko
    assert captures > 1000
    assert ko_rejections > 50
