# =========================================================
# One human-vs-agent game. Shared by play.py (terminal) and
# server.py (web page) so both front ends behave the same.
# =========================================================

import random

from agent import decide, play, rank_moves
from go_engine import BLACK, WHITE, GoGame, other_color
from strategies import STRATEGIES


class GameSession:
    def __init__(self, human_color=BLACK, strategy="aggressive", seed=None,
                 mcts_playouts=0, mcts_guided=True, mcts_policy="random"):
        """mcts_playouts=0 -> the greedy agent. Above 0 -> MCTS with that many
        playouts per move, guided by `strategy` unless mcts_guided=False,
        with "random" or "heavy" practice games (mcts_policy)."""
        if human_color not in (BLACK, WHITE):
            raise ValueError(f"human_color must be {BLACK!r} or {WHITE!r}")
        if strategy not in STRATEGIES:
            raise ValueError(f"unknown strategy {strategy!r}; known: {sorted(STRATEGIES)}")
        from playout import PLAYOUT_POLICIES
        if mcts_policy not in PLAYOUT_POLICIES:
            raise ValueError(f"unknown MCTS policy {mcts_policy!r}; known: {sorted(PLAYOUT_POLICIES)}")
        self.game = GoGame()
        self.human = human_color
        self.agent = other_color(human_color)
        self.strategy = strategy
        self.mcts_playouts = mcts_playouts
        self.mcts_guided = mcts_guided
        self.mcts_policy = mcts_policy
        self.rng = random.Random(seed)
        self.last_decision = None     # the agent's most recent Decision
        self._final = None            # end-of-game count, worked out once
        self.message = ""
        self.agent_turn()             # agent opens if the human chose White

    def is_human_turn(self):
        return not self.game.game_over() and self.game.current_player == self.human

    def human_move(self, move):
        """Play the human's (row, col) or "pass", then the agent's reply.
        Returns True if the move was accepted; otherwise self.message says why."""
        if self.game.game_over():
            self.message = "The game is over."
            return False
        if not self.is_human_turn():
            self.message = "It's not your turn."
            return False

        result = play(self.game, move)
        if move != "pass" and not result:
            self.message = f"Illegal move: {result.reason}."
            return False

        captured = len(result.captured) if result else 0
        self.message = f"You captured {captured} stone(s)." if captured else ""
        self.agent_turn()
        return True

    def agent_turn(self):
        if self.game.game_over() or self.game.current_player != self.agent:
            return
        if self.mcts_playouts:
            from mcts import mcts_decide
            prior = self.strategy if self.mcts_guided else None
            decision = mcts_decide(self.game, self.agent, self.mcts_playouts,
                                   rng=self.rng, prior=prior, policy=self.mcts_policy)
        else:
            decision = decide(self.game, self.agent, self.strategy, self.rng)
        play(self.game, decision.move)
        self.last_decision = decision

    def hints(self, n=3):
        """The agent's top-n moves for the human's position, for a 'hint' button."""
        return rank_moves(self.game, self.human, self.strategy, self.rng)[:n]

    def final_count(self):
        """The end-of-game count with dead stones removed (see
        ownership.final_count), or None while the game is still going."""
        if not self.game.game_over():
            return None
        if self._final is None:
            from ownership import final_count
            self._final = final_count(self.game, rng=self.rng)
        return self._final

    def state(self):
        """Everything a front end needs to draw the game, as plain JSON-ready data."""
        game = self.game
        last = game.move_history[-1] if game.move_history else None
        decision = self.last_decision
        state = {
            "size": game.size,
            "board": [row[:] for row in game.board],
            "human": self.human,
            "agent": self.agent,
            "strategy": self.strategy,
            "current_player": game.current_player,
            "your_turn": self.is_human_turn(),
            "captures": dict(game.captures),
            "last_move": {"color": last[0], "move": last[1]} if last else None,
            "agent_move": None,
            "message": self.message,
            "game_over": game.game_over(),
            # During the game: a plain count of what is on the board now.
            # After it: the real count, dead stones removed (see "final").
            "score": game.score(),
            "winner": None,
            "final": self.final_count(),
            "move_number": len(game.move_history),
        }
        if state["final"]:
            state["score"] = state["final"]["area_total"]
            state["winner"] = state["final"]["winner"]
        if decision:
            state["agent_move"] = {
                "move": decision.move,
                "why": decision.why,
                "total": decision.reward.total if decision.reward else None,
                "breakdown": decision.reward.breakdown if decision.reward else {},
            }
        return state
