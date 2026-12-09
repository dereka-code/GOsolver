# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Goal

Build a 9x9 Go solver that **beats a random player** (computational economics class project), and let the user play against it through a front end. Strength comes from layering scoring on top of the rules engine. Done so far:
- The "aggressive" and "passive" reward strategies, and a greedy agent that won 79/80 games against random.
- The "tactical" strategy (round 1): aggressive plus survival rules (self-atari, losing fights, eye blocking, lone stones). Greedy tactical beat greedy aggressive 20/20.
- Monte Carlo Tree Search (`mcts.py`): pure, or guided by a reward strategy; random or "heavy" practice games; score-aware backup.
- A tournament runner (`tournament.py`) that can also play outside GTP engines such as KataGo or GNU Go.

Still to come: territory/influence evaluation (see Next steps). The yardstick for every change is win rate in `tournament.py` matches, against random, against the greedy agent, and against weakened outside engines.

## Setup

- Code lives in plain modules, layered bottom to top:
  - `go_engine.py`: the rules.
  - `go_helpers.py`: shape helpers shared by `reward.py` and `analyze_games.py` (two-eye points, lone stones, where stones were captured).
  - `reward.py` + `strategies.py`: move scoring and its weights config.
  - `playout.py`: practice games to the end (`random_playout`, `heavy_playout`).
  - `ownership.py`: who owns each point, estimated from playouts; `score_with_dead_removed`.
  - `agent.py`: the greedy `choose_move`.
  - `mcts.py`: MCTS agent (`mcts_decide`).
  - `gtp.py`: GTP client (drives outside engines) and server (makes our bot a GTP engine).
  - `tournament.py`: automated matches and round robins with win rates, confidence intervals and Elo.
  - `session.py`: one human-vs-agent game.
  - `play.py`: terminal front end.
  - `server.py` + `web/index.html`: browser front end.
  - `bench.py`: speed benchmark (playouts/sec, seconds per move).

  `GOsolver.ipynb` holds notes and driver cells and imports the modules. Everything uses the standard library only, plus pytest for tests.
- pytest is installed in a project venv: `.venv/` (created with `python3 -m venv .venv && .venv/bin/pip install pytest`). Jupyter is not installed locally.
- In Colab the notebook's first code cell `git clone`s `https://github.com/dereka-code/GOsolver.git`, so module changes must be pushed before Colab sees them.
- Edit notebook cells with the NotebookEdit tool. The cells have no ids, so check placement afterwards by listing cells with `json`.

## How to run things

```bash
.venv/bin/pytest                                  # all tests (pytest.ini sets pythonpath=. and testpaths=tests)
.venv/bin/pytest tests/test_reward.py -k capture  # a single test or group

python3 play.py [--color W] [--strategy aggressive] [--seed 1]   # play the agent in the terminal
python3 play.py --mcts 400 [--pure] [--policy heavy]            # play the MCTS agent (guided by --strategy unless --pure)
python3 server.py [--port 8000] [--mcts 400] [--policy heavy]    # play in the browser at http://localhost:8000

python3 tournament.py greedy mcts:400:aggressive --games 20      # one match
python3 tournament.py mcts:200:tactical:heavy mcts:200:aggressive --games 10   # MCTS with heavy playouts
python3 tournament.py random greedy mcts:200 --games 10 --sgf games --csv results.csv   # round robin
python3 gtp.py --agent mcts --playouts 400 [--prior tactical] [--policy heavy]  # our bot as a GTP engine (Sabaki, GoGui, ...)
python3 bench.py [--quick]                                       # speed benchmark
```

Speed on this Mac after round 1 (`bench.py`): random playouts about 1200/s from the empty board, 1700/s at move 40; one `mcts:200:tactical` move takes about 0.2 s (`:heavy` 0.27 s); a greedy move takes about 1 ms. A 10-game MCTS-vs-MCTS match takes about 5 minutes. The full test suite takes about 25 s (20 s of it is the engine equivalence test).

`play.py` takes `row col`, `pass`, `hint` or `quit` and can be smoke-tested by piping input: `printf '4 4\nquit\n' | python3 play.py --seed 1`. To test the server, start it in the background on a spare port, `curl` the API, then `pkill -f "server.py --port <port>"`.

Run the notebook's code cells headlessly (no Jupyter needed):

```bash
.venv/bin/python -c "
import json
nb = json.load(open('GOsolver.ipynb'))
code = [''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code']
exec('\n'.join(code[0:3] + [code[4]]))
"
```

`code[i]` indexes **code cells only**: `0` import modules, `1` notebook rule tests, `2` random playouts (~190 games/sec), `3` interactive hand play (calls `input()`; never run it headlessly), `4` reward breakdown demo, `5` Phase 2 notes stub, `6` MCTS pure vs guided demo (~10 s). Update this list when adding code cells.

## What's in the notebook

| Cell(s) | Type | Contents |
|---|---|---|
| 0–5 | markdown | Strategy notes: heatmap/influence ideas, board symmetry, Connect 4 reward-function lecture, the "Aggressive" 9x9 strategy |
| 6 | markdown | The original reward-function spec |
| 7 | markdown | Changelog for the engine rewrite |
| 8 | code | Imports `go_engine` (cloning the repo first in Colab) |
| 9 | code | Rule tests (plain `assert`s; duplicated as pytest in `tests/test_engine.py`) |
| 10 | code | `random_playout` + 200 random games: the random baseline and a speed check |
| 11 | code | Interactive hand play |
| 12–13 | markdown + code | Reward function summary + breakdown for three example moves |
| 14 | code | "Phase 2: Solver" (notes only) |
| 15–16 | markdown + code | Phase 3: MCTS explanation, tournament command, and a pure-vs-guided demo on a capture position |

## How it works

### Engine (`go_engine.py`)
- Board is `self.board[row][col]` holding `"."`, `"B"`, `"W"` (`EMPTY`, `BLACK`, `WHITE`). Coordinates are 0-indexed `(row, col)` tuples. Default 9x9, komi 7.5, Black moves first.
- Neighbor and diagonal tables are precomputed once per game. `get_group_and_liberties` gets a group and its liberties in one flood fill; `liberties_up_to(row, col, limit)` stops after `limit` liberties (use `limit=2` for "in atari or not"). Use these in hot paths.
- `try_move(row, col, player, limit)` looks one move ahead without changing the game and returns `(MoveResult, liberties of the new group)`.
- `play_move(row, col)` returns a `MoveResult`: truthy if legal, `.reason` for illegal moves (`"suicide"`, `"ko"`, `"point already occupied"`, `"outside the board"`), and `.captured` listing captured stones. Illegal moves are undone in place.
- Ko (simple, the default): `ko_point` is set only when a move captures exactly one stone and the capturing stone stands alone with that point as its only liberty; `ko_player` may not retake there with a single-stone capture. This gives the same answers as comparing whole boards. `GoGame(superko=True)` instead compares board strings (`previous_state` and `history`). `copy()` shares `history` unless superko is on.
- `_apply_move` uses an early-exit liberty search for captures and skips the suicide check when the new stone has an empty neighbor. **Any engine change must keep `tests/test_engine_equivalence.py` passing**: it plays 300 random games against the frozen pre-speed-up engine in `tests/reference_engine.py` (never edit that file).
- Helpers: `copy()`, `is_legal()`, `legal_moves()`, `is_in_atari`, `groups_in_atari`, `is_eye`, `count_eyes`, `has_two_eyes`, `all_groups()`, `get_group`, `get_liberties`.
- `pass_turn()`; two passes end the game. `score()` / `winner()` use area scoring plus komi.
- The engine never prints; keep output in `print_board()` and driver cells.

### Reward (`reward.py` + `strategies.py`)
- `compute_reward(board, move, color, strategy="aggressive")`:
  - `board` is a `GoGame` and is never mutated (the function works on a `copy()` with `current_player = color`, so either color can be scored).
  - `move` is `(row, col)` or `"pass"`/`None`.
  - `strategy` is a name in `STRATEGIES` or a config dict.
- It returns a `RewardResult` with `.total`, `.breakdown` (rule name → weighted value), `.illegal_reason`, and `.legal`. It also unpacks: `total, breakdown = compute_reward(...)`.
- Illegal moves return the strategy's `"illegal_move"` value (default `-inf`) with an empty breakdown and a reason.
- Rules are small functions registered with `@rule("name")`. Each takes `(ctx, params)`, where `ctx` is a `MoveContext` with `before`, `after`, `point`, `color`, and `result`, and returns a **raw** value (a count or 1.0/0.0). `compute_reward` multiplies by `weight`. `params` is that rule's config entry, so extra keys like `include_corners` act as per-rule settings.
- Rules skip passes unless registered with `on_pass=True` (only `terminal`). Disabled rules and rules missing from a strategy are left out of the breakdown. Unknown rule or strategy names raise `ValueError`.
- **To add a rule:** write a function in `reward.py` with `@rule("name")`, add `"name": {"enabled": True, "weight": ...}` to a strategy, and add a test. **To add a strategy:** copy a block in `strategies.py`. Weights only ever change in `strategies.py`.

### Agent (`agent.py`)
- `rank_moves(game, color, strategy, rng)` scores every **candidate** move (legal and not filling one of `color`'s own eyes), shuffling before a stable sort so ties break randomly. It returns `(move, RewardResult)` pairs, best first.
- `decide(...)` returns a `Decision(move, reward, why)`. It passes only if the opponent just passed and `color` is ahead (which ends the game as a win), or if no candidates remain. "Ahead" (`leading()`) uses `ownership.score_with_dead_removed`: 30 random playouts, and a stone is dead if the opponent owns its point in 80%+ of them. Empty points still count only if fully enclosed, so the bot can pass early while big areas are open (see findings). Otherwise it plays the top-ranked move. `choose_move(...)` is just `decide(...).move`.
- `play(game, move)` applies `(row, col)` or `"pass"` for the current player.

### MCTS (`mcts.py`)
- `mcts_decide(game, color, playouts=400, time_limit=None, rng=None, prior=None, policy="random")` returns a `Decision` (move + `why`). It uses the same pass rule as the greedy agent.
- `search(...)` returns the root `Node`. `top_moves(root, n)` gives `(move, visits, win_rate)` for debugging.
- UCT: select by UCB (`EXPLORATION = 1.4`), expand one move, play a practice game to the end, back up the result. The final move is the most-visited child.
- Practice games (`playout.py`, capped at 200 moves, never fill own eyes):
  - `policy="random"`: uniformly random moves.
  - `policy="heavy"`: capture a group in atari, else extend a group out of atari (if that gives 2+ liberties), else a random move that isn't self-atari (pass if none). It only looks for ataris near the last two moves, to stay fast: about 1.8x the cost of a random playout.
- **Score-aware backup:** each node adds `win (1/0) + SCORE_WEIGHT * clamp(margin / SCORE_SCALE, -1, 1)` to `node.value` (`SCORE_WEIGHT = 0.1`, `SCORE_SCALE = 40`). UCB uses `value / visits`; `node.wins` keeps the plain win count for reports.
- Tree moves are empty, non-own-eye points; legality is checked only on expansion. Pass is offered when nothing else is left, or right after the opponent passed.
- `prior="<strategy>"` turns on guidance from the reward function:
  - A node scores its moves with `compute_reward` and rescales them to 0..1. This happens on the node's **second** visit (`untried is None` until then), because most leaves are never revisited.
  - **Progressive bias:** UCB gets `PRIOR_WEIGHT * prior / (1 + visits)`.
  - **Progressive widening:** a node with N visits holds at most `1 + WIDENING * sqrt(N)` children, expanded best-first.
- Findings: pure MCTS at 200 playouts lost 0/4 to greedy. It needs about 1000 playouts to find a 27-stone capture that guided MCTS finds in 100 (see `tests/test_mcts.py`).

### GTP and tournaments (`gtp.py`, `tournament.py`)
- GTP coordinates: letters without "I", rows numbered from the bottom. `to_gtp((4, 4), 9) == "E5"`, `(0, 0) == "A9"`.
- `GTPClient(command)` runs an engine subprocess. `send()` returns the answer or raises `GTPError`.
- `serve(choose)` runs our bot as a GTP engine on stdin/stdout. Its game uses simple ko, like KataGo's "chinese" rules and GNU Go.
- Player specs for `tournament.py`:
  - `random`
  - `greedy[:strategy]`
  - `mcts[:N]` or `mcts:Ns`
  - `mcts:N:strategy` (guided), `mcts:N:strategy:policy` (`random` or `heavy`); `mcts:N::heavy` is pure MCTS with heavy playouts
  - `gtp:<command>`
  - An optional `label=` prefix names the player.
- Colors alternate every game.
- With an outside engine in the game:
  - Our side uses simple ko. KataGo's "chinese" rules are koSIMPLE. Using superko here made us reject legal KataGo moves and score them as KataGo losses (fixed 2026-12-09).
  - KataGo is sent `kata-set-rules chinese`.
  - The result comes from the engine's `final_score`, which removes dead stones properly. GNU Go's margins include prisoners (some exceed 88.5, impossible with area scoring), so a GNU Go margin is not an area count.
  - An illegal move by our bot loses the game. A move by an outside engine that our rules reject voids the game, and so does a move the engine rejects.
- Output:
  - Per-game lines.
  - A summary with Wilson 95% CI and an Elo difference (win rate capped to 1–99%).
  - Average seconds per move.
  - Optional `--sgf DIR` and `--csv FILE`.

### Front ends (`session.py`, `play.py`, `server.py`, `web/index.html`)
- `GameSession(human_color, strategy, seed, mcts_playouts=0, mcts_guided=True, mcts_policy="random")` owns one `GoGame`. `mcts_playouts > 0` switches the agent to MCTS. In that case the state's `agent_move.breakdown` is empty and `why` holds the MCTS stats.
  - `human_move(move)` applies the human's move, then the agent's reply. It returns False and sets `.message` for an illegal move, a move out of turn, or a move after the game is over.
  - The agent opens if the human plays White.
  - `hints()` gives the agent's top 3 moves for the human.
  - `state()` is a JSON-ready dict: board, turn, captures, last move, the agent's move with its reward breakdown, score and winner.
  - **End of game:** `state()["final"]` is `ownership.final_count()`: dead stones estimated from 100 random playouts and removed, an owner grid, stones/territory/komi, and area totals (which decide `winner` and `score`). It also has the territory-scoring (Japanese) count for comparison. It is computed once per game and is `None` while the game is running; during the game `score` is the plain `game.score()`. The web page draws territory squares and fades dead stones in a "Final count" panel; `play.py` prints a map (`x`/`o` dead, `b`/`w` territory).
  - `tournament.py` still decides our-vs-our games with plain `game.winner()` (no dead-stone removal).

  **Both front ends go through `GameSession`**, so put game-flow changes there, not in the UIs.
- `server.py` uses only `http.server`, listens on 127.0.0.1, and keeps one global session behind a lock. Endpoints:
  - `GET /` serves the page.
  - `GET /api/state` returns the game state.
  - `POST /api/new {color, strategy}` starts a new game.
  - `POST /api/move {row, col}` or `{pass: true}` plays a move.
  - `GET /api/hint` returns the hints.

  Every POST returns `state()` plus a `strategies` list.
- `web/index.html` is a single file with inline CSS and JS:
  - The SVG board is drawn from `state.board`, with hover ghost stones, a last-move ring and numbered hint markers.
  - A side panel shows the status, the score, the agent's breakdown and a new-game form.
  - Colors are CSS variables on `:root`, with a dark-mode override.
- Headless Chrome (`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome --headless=new --screenshot=...`) works for visual checks. Its viewport can't go below 500px, so a narrower `--window-size` crops the screenshot instead of narrowing the layout.

### Tests
- `tests/conftest.py` provides a `board` fixture: `board(rows, to_move=BLACK)` builds a game from strings. Missing rows and columns are empty, so small corner positions need only a few short strings.
- `tests/test_agent.py` covers the agent and `GameSession`, including a seeded 6-game "beats random" check (needs at least 5 wins).
- `tests/test_reward.py` has a `raw(game, move, rule, color=BLACK, **params)` helper that runs a single rule at weight 1, to check raw values in isolation.
- `tests/test_tactical.py`: the round-1 rules. It also checks every reward of `aggressive` and `passive` against `tests/data/reward_snapshot.json`, recorded before round 1, so those baselines can't drift.
- `tests/test_ownership.py`: dead-stone estimate and the pass decision. `tests/test_playout.py`: heavy playouts, score-aware backup, and the policy options in tournament/GTP/session.
- `tests/test_engine_equivalence.py` + `tests/reference_engine.py`: see Engine.

## Strategies

`strategies.py` also has **"passive"**, written by the user. It is the same as aggressive except `capture` 50 and `two_eyes` 100. **Never change `aggressive` or `passive`**: they are the baselines (a snapshot test enforces it). The user's ideas for new rules are listed as comments in `reward.py`:
- reward own liberties (done: `own_liberties`)
- reduce opponent liberties
- penalize (or maybe reward) self-atari (done: `self_atari`)
- reward putting the opponent in atari (done: `atari_enemy`)

## "Tactical" strategy (round 1)

`aggressive` plus these changes. Each weight targets a number in `reports/2026-12-09-baseline/ANALYSIS.md`.

| Rule | Raw value | Weight |
|---|---|---|
| `center` | as aggressive, but with `until_move: 12` (0 after 12 moves, passes included) | 10 |
| `two_eyes` | as aggressive | 100 (was 30) |
| `self_atari` | 1 if the new group has exactly 1 liberty and the move captured nothing | −120 |
| `losing_fight` | 1 if (a) nothing captured, new group ≤ 2 liberties and fewer than **every** enemy group it touches (needs at least one), or (b) this color was captured on this point before (replays `move_history`, cached) and 3+ of its sides are enemy stones or edge (on the board after the move) | −80 |
| `block_eye` | 1 if the opponent could play here to give a group two eyes (`go_helpers.gives_two_eyes`) | +90 |
| `lone_stone` | 1 if no friendly stone within Manhattan distance 2 and 2+ enemy stones are (before the move) | −40 |
| `atari_enemy` | number of touching enemy groups left with exactly 1 liberty | +40 |
| `own_liberties` | liberties of the new group, capped at `cap` (4) | +5 |

- `block_eye` (+90) on a point that is also self-atari (−120) nets negative, so greedy rarely takes eye points inside the opponent's shape.

## "Aggressive" strategy (decisions settled with the user)

| Rule | Raw value | Weight |
|---|---|---|
| `center` | 1.0 at (4,4) → 0.0 at corners (Manhattan) | 10 |
| `capture` | stones captured | 100 |
| `liberty_connection` | 1 if the move touches an enemy stone **and** an own stone (checked on the board before the move) | 60 |
| `two_eyes` | 1 if the new stone's group now has two eyes and no group it joined already had them | 30 |
| `corner` | 1 on corner points | −50 |
| `edge` | 1 on edge points; corners excluded (`include_corners: False`) | −20 |
| `terminal` | +1 win / −1 loss on the game-ending pass (win/loss hook) | 1000, **disabled** |

- Captures rank above liberty+connection: one stone (100) beats 60. A capture next to an own stone earns both.
- Corners get only the corner penalty, not the edge penalty too.
- Eye detection is the engine's single-point heuristic, so `two_eyes` misses bigger multi-point eyes.

## Progress reports (`make_report.py`) and the checkpoint workflow

- Each experiment goes into its own folder, so checkpoints don't mix:
  `tournament.py ... --csv runs/<label>/results.csv --sgf runs/<label>/games`
- Then `.venv/bin/python make_report.py --label <label> --results runs/<label>/results.csv --games "runs/<label>/games/*.sgf"`.
- It writes PNG charts plus `summary.md` into `reports/<date>-<label>/`, appends rows to `reports/progress.csv`, and redraws `reports/progress.png`.
- It needs matplotlib, which is in the venv (`.venv/bin/pip install -r requirements.txt`), not in the system `python3`.
- The baseline checkpoint is `reports/2026-12-09-baseline/`. It uses the top-level results.csv and games/; its write-up is in `ANALYSIS.md`.
- `reports/CLAUDE_CODE_PROMPT.md` is the round-1 improvement plan.
- Matchups are keyed (our strongest agent, opponent). Ties are broken by name, so colors don't split one matchup into two.
- The mistake charts use the largest matchup between two of our own agents.
- Two variants of the same agent get different colors.

## Game analysis (`analyze_games.py`)

`python3 analyze_games.py "games/*.sgf" [--examples]` replays SGFs. `analyze_files(patterns)` returns `(stats, events, games)` for `make_report.py`. It counts, per player:
- wasted stones (stones later captured)
- re-entries that died again (moves on points where that color was already captured, captured again)
- self-atari, and how often it was punished on the next turn
- center replays and self-atari on the center
- lone stones (no friend within Manhattan distance 2, 2+ enemies within it) and how many died
- eye chances missed and eye denials missed, using single-point real eyes only. Strong engines "miss" many eye chances because big territories have no single-point eyes, so read this column only for our bots.

Findings from the 2026-12-09 games:
- MCTS 200 aggressive vs greedy: MCTS won 8/10 (95% CI 49–94%). White won 7/10.
- Greedy: 75 self-ataris (58 captured next turn), 45 re-entries that died, and 31 of 31 lone stones captured.
- MCTS: 32 self-ataris, 33 re-entries, and 28 of 33 lone stones captured. Against KataGo it lost 498 of 547 stones.
- `games/*_vs_kata_*.sgf` were rebuilt from the KataGo GTP log. Games 4 and 5 are void (the ko-rule bug); their rows in results.csv are marked void.
- Profile of one guided MCTS move (move 40, 200 playouts, 4.3 s): 75% `get_group_and_liberties`, ~10% `board_key`, ~23% reward priors. The chosen move had only 9 playouts.

Findings from round 1 (`reports/2026-12-09-round1/ANALYSIS.md`, games in `runs/round1/`):
- greedy:tactical beat greedy:aggressive 20/20 (95% CI 84–100%). Per 100 moves: self-atari 0.8, re-entries that died 0.7, stones lost 5.3.
- mcts:200:tactical:heavy beat mcts:200:aggressive 9/10 (60–98%).
- Against GNU Go level 1: greedy:tactical 0/20, average loss 66 points (baseline 95.8). mcts:200:tactical:heavy 0/10, average loss 60.4, closest B+3.5 (MCTS as White). The losses are territory, not stones: 8–11 stones lost per game.
- Early passes: in 2 of 20 greedy games our bot passed back with 30+ open points, because `leading()` counts empty points only when enclosed.
- Greedy self-ataris against GNU Go (9.3 per 100) all came at move 60+, when every move scored below 0. Greedy never passes by choice.
- `block_eye` (+90) loses to `self_atari` (−120) on eye points inside the opponent's shape, so eye denials are often skipped (14.4/100 greedy, 28.8/100 MCTS against GNU Go).
- `make_report.py` breaks ties alphabetically, so our-vs-our matchups are charted from the old agent's side (aggressive < tactical).

## Next steps

From the round-1 analysis, in order:
1. Count territory when deciding to pass: score each point (stones **and** empty points) by its playout ownership instead of `score_with_dead_removed`.
2. Spend the speed-up: try `mcts:800:tactical:heavy` (about 1.1 s per move) for 20 games against `gtp:gnugo --mode gtp --level 1`.
3. A territory/influence rule (the notebook's heatmap idea), or playout ownership as an MCTS prior.

Also open:
- Let `block_eye` beat `self_atari` when the move takes the last eye point of a group that isn't alive yet.
- Tune `PRIOR_WEIGHT`, `WIDENING` and `SCORE_WEIGHT`.
- Board symmetry (cell 3 notes) to cut the search.
- KataGo benchmark: `brew install katago` plus a network from katagotraining.org, then `gtp:katago gtp -model <net> -config <cfg> -override-config maxVisits=1`. Full-strength engines win 100%, which tells you nothing.
- New strategies in `strategies.py` show up automatically in the web page's dropdown, `play.py --strategy` and `mcts:N:<strategy>`.
