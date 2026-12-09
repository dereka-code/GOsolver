# =========================================================
# GTP (Go Text Protocol): the plain-text language Go programs use to
# talk to each other. KataGo, Leela Zero, GNU Go, Sabaki and GoGui
# all speak it.
#
# This file has two halves:
#   GTPClient  - drive an OUTSIDE engine (e.g. KataGo) from Python.
#                tournament.py uses it.
#   serve()    - make OUR bot speak GTP, so outside tools can play it:
#                    python3 gtp.py --agent mcts --playouts 400
#                    python3 gtp.py --agent mcts --playouts 200 --prior tactical --policy heavy
#                    python3 gtp.py --agent greedy --strategy passive
#
# GTP coordinates: columns are letters A..J WITHOUT "I", rows are
# numbered from the BOTTOM. Our (row, col) is 0-indexed from the TOP,
# so on 9x9: (0, 0) = "A9", (8, 8) = "J1", (4, 4) = "E5".
# =========================================================

import argparse
import random
import shlex
import subprocess
import sys

from go_engine import BLACK, WHITE, GoGame

COLUMNS = "ABCDEFGHJKLMNOPQRST"     # no "I", by GTP convention


def to_gtp(move, size):
    if move == "pass":
        return "pass"
    row, col = move
    return f"{COLUMNS[col]}{size - row}"


def from_gtp(text, size):
    text = text.strip().upper()
    if text in ("PASS", "RESIGN"):
        return text.lower()
    col = COLUMNS.index(text[0])
    row = size - int(text[1:])
    return (row, col)


def gtp_color(color):
    return "B" if color == BLACK else "W"


# ---------------------------------------------------------
# Client: talk to an outside engine
# ---------------------------------------------------------

class GTPError(RuntimeError):
    pass


class GTPClient:
    """Start an engine as a subprocess and send it GTP commands.

        engine = GTPClient("katago gtp -model model.bin.gz -config gtp.cfg")
        engine.send("boardsize 9")
        move = engine.send("genmove B")      # e.g. "E5"
    """

    def __init__(self, command):
        self.command = command
        self.proc = subprocess.Popen(
            shlex.split(command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,       # engines log a lot to stderr
            text=True,
            bufsize=1,
        )
        self.name = self.try_send("name") or command.split()[0]

    def send(self, command):
        """Send one command; return the answer text, or raise GTPError."""
        if self.proc.poll() is not None:
            raise GTPError(f"engine exited: {self.command}")
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()
        lines = []
        while True:
            line = self.proc.stdout.readline()
            if line == "":
                raise GTPError(f"engine closed its output after {command!r}")
            line = line.rstrip("\r\n")
            if line == "" and lines:
                break                         # a blank line ends every answer
            if line or lines:
                lines.append(line)
        answer = "\n".join(lines)
        if answer.startswith("?"):
            raise GTPError(f"{command!r} failed: {answer[1:].strip()}")
        return answer.lstrip("=").strip()

    def try_send(self, command):
        try:
            return self.send(command)
        except GTPError:
            return None

    def knows(self, command):
        return self.try_send(f"known_command {command}") == "true"

    def close(self):
        try:
            self.send("quit")
        except Exception:
            pass
        self.proc.kill()


def parse_final_score(text):
    """GTP final_score answers like 'B+3.5', 'W+12', '0'.
    Returns (winner, margin) with winner BLACK/WHITE/None."""
    text = (text or "").strip().upper()
    if not text or text == "0":
        return None, 0.0
    winner = BLACK if text[0] == "B" else WHITE
    try:
        margin = float(text[2:])
    except ValueError:
        margin = float("nan")            # e.g. "B+R" (resignation)
    return winner, margin


# ---------------------------------------------------------
# Server: make our bot speak GTP
# ---------------------------------------------------------

def make_move_fn(agent, strategy, playouts, time_limit, rng, prior=None, policy="random"):
    """Return choose(game, color) -> (row, col) or "pass" for our agents.
    prior/policy: MCTS only (reward strategy that guides it, playout policy)."""
    if agent == "greedy":
        from agent import choose_move
        return lambda g, c: choose_move(g, c, strategy, rng)
    if agent == "mcts":
        from mcts import mcts_decide
        return lambda g, c: mcts_decide(g, c, playouts, time_limit, rng,
                                        prior=prior, policy=policy).move
    raise ValueError(f"unknown agent {agent!r}")


def serve(choose, name="go-solver", inp=sys.stdin, out=sys.stdout):
    game = GoGame(superko=False)
    komi = game.komi

    def reply(ok, text=""):
        out.write(("= " if ok else "? ") + text + "\n\n")
        out.flush()

    commands = ["protocol_version", "name", "version", "known_command", "list_commands",
                "boardsize", "clear_board", "komi", "play", "genmove", "showboard",
                "final_score", "quit"]

    for raw in inp:
        parts = raw.split("#")[0].split()
        if not parts:
            continue
        if parts[0].isdigit():                # optional command id
            parts = parts[1:]
        cmd, args = parts[0].lower(), parts[1:]
        try:
            if cmd == "protocol_version":
                reply(True, "2")
            elif cmd == "name":
                reply(True, name)
            elif cmd == "version":
                reply(True, "1.0")
            elif cmd == "known_command":
                reply(True, "true" if args and args[0] in commands else "false")
            elif cmd == "list_commands":
                reply(True, "\n".join(commands))
            elif cmd == "boardsize":
                game = GoGame(size=int(args[0]), komi=komi, superko=False)
                reply(True)
            elif cmd == "clear_board":
                game = GoGame(size=game.size, komi=komi, superko=False)
                reply(True)
            elif cmd == "komi":
                komi = game.komi = float(args[0])
                reply(True)
            elif cmd == "play":
                color = BLACK if args[0].upper().startswith("B") else WHITE
                move = from_gtp(args[1], game.size)
                game.current_player = color
                if move == "pass":
                    game.pass_turn()
                    reply(True)
                else:
                    result = game.play_move(*move)
                    reply(bool(result), "" if result else f"illegal move ({result.reason})")
            elif cmd == "genmove":
                color = BLACK if args[0].upper().startswith("B") else WHITE
                game.current_player = color
                move = choose(game, color)
                if move == "pass":
                    game.pass_turn()
                else:
                    game.play_move(*move)
                reply(True, to_gtp(move, game.size))
            elif cmd == "showboard":
                rows = ["".join(r) for r in game.board]
                reply(True, "\n" + "\n".join(rows))
            elif cmd == "final_score":
                s = game.score()
                diff = s[BLACK] - s[WHITE]
                reply(True, "0" if diff == 0 else f"{'B' if diff > 0 else 'W'}+{abs(diff):g}")
            elif cmd == "quit":
                reply(True)
                return
            else:
                reply(False, "unknown command")
        except Exception as error:            # never crash the protocol
            reply(False, str(error))


def main():
    parser = argparse.ArgumentParser(description="Run the go-solver bot as a GTP engine.")
    parser.add_argument("--agent", choices=["greedy", "mcts"], default="mcts")
    parser.add_argument("--strategy", default="aggressive", help="greedy agent's strategy")
    parser.add_argument("--playouts", type=int, default=400, help="MCTS playouts per move")
    parser.add_argument("--time", type=float, default=None, help="MCTS seconds per move (overrides --playouts)")
    parser.add_argument("--prior", default="tactical",
                        help="MCTS: reward strategy that guides the search ('none' = pure MCTS)")
    parser.add_argument("--policy", choices=["random", "heavy"], default="random",
                        help="MCTS: how practice games are played")
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()
    prior = None if args.prior == "none" else args.prior
    choose = make_move_fn(args.agent, args.strategy, args.playouts, args.time,
                          random.Random(args.seed), prior, args.policy)
    serve(choose, name=f"go-solver-{args.agent}")


if __name__ == "__main__":
    main()
