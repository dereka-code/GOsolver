# Prompt for Claude Code: improve the Go agents (round 1)

Paste everything below the line into Claude Code in VS Code, with the `go-solver` folder open.

---

You are improving my 9x9 Go agents (a greedy reward agent and MCTS). This is a computational economics class project, and I'm a beginner programmer, so keep the code readable with short comments that explain the Go idea behind each piece.

## Read these first
1. `CLAUDE.md`: architecture, conventions, how to run things. Follow it.
2. `reports/2026-12-09-baseline/ANALYSIS.md` and `summary.md`: the measured problems this task fixes. Every change below is tied to a number there.
3. `reward.py`, `strategies.py`, `agent.py`, `mcts.py`, `go_engine.py`, `analyze_games.py`, `tournament.py`.

Before writing code, give me a short plan: the files you will touch and the order. Then wait for my OK.

## Ground rules
- **Do not change** the `aggressive` or `passive` entries in `strategies.py`. They are the baseline I compare against. Put all new rules in a **new strategy named `tactical`**: start as a copy of `aggressive`, then add the new rules.
- New rules follow the existing pattern: a function in `reward.py` registered with `@rule("name")` that returns a raw value, with its weight in `strategies.py`. No weights in code.
- Prefer computing each rule from `ctx.before` / `ctx.after` / `ctx.result`. If a rule needs game history, read it from `game.move_history`. Don't add hidden global state.
- Every new rule and engine change gets pytest tests with small hand-built positions (see `tests/conftest.py` for the `board` fixture).
- `.venv/bin/pytest` must pass after every phase. Never weaken or delete an existing test to make it pass.
- Keep the code beginner-readable. No numpy, no C extensions, no new dependencies except what's in `requirements.txt`.
- Work in the phases below. After each phase:
  - run the tests
  - show me a short summary
  - commit with a clear message
  - don't push; I'll push.

## Phase 1: new reward rules (fixes for the greedy agent)
Baseline numbers are per 100 moves, from the MCTS-vs-greedy games.

| Rule | Raw value | Starting weight in `tactical` | Fixes |
|---|---|---|---|
| `self_atari` | 1 if, after the move, the new stone's group has exactly 1 liberty and the move captured nothing | -120 | greedy self-atari 15.6/100, 77% captured next turn |
| `losing_fight` | 1 if the move captured nothing, the new group has ≤ 2 liberties, and it has fewer liberties than every enemy group it touches. Also 1 if the point is one where this color's stones were captured earlier (replay `move_history`) and at least 3 of its 4 neighbors are enemy stones or the edge. | -80 | re-entries 9.3/100, stones lost 31.7/100 |
| `block_eye` | 1 if the opponent could play this point to give one of its groups two eyes. Reuse or move the `two_eye_points` logic from `analyze_games.py` into a shared helper. Don't duplicate it. | +90 | eye denials missed 7.9/100 |
| `two_eyes` | existing rule: raise its weight in `tactical` only | +100 (was 30) | eye chances missed |
| `lone_stone` | 1 if no friendly stone is within Manhattan distance 2 and at least 2 enemy stones are. Same definition as `analyze_games.py`: share one helper. | -40 | lone stones 6.4/100, all of them died |
| `atari_enemy` | number of enemy groups left with exactly 1 liberty by this move (my idea #4) | +40 | turns contact into threats |
| `own_liberties` | liberties of the new stone's group after the move, capped at 4 (my idea #1) | +5 | prefers healthy shapes |
| `center` | existing rule. Add an optional setting `until_move`: after that many moves the rule returns 0. `aggressive` and `passive` must behave exactly as before (no setting = always on). | `until_move: 12` in `tactical` | center pull |

Also fix the **pass decision** in `agent.py`. `leading()` uses `game.score()`, which counts dead stones as alive.
- Add an `estimate_ownership(game, playouts=30, rng=None)` helper. Put it in `mcts.py` next to `random_playout`, or in a small new module.
- It averages the final owner of each point over many quick random playouts.
- Add a `score_with_dead_removed()` that treats a stone as dead if the opponent owns its point in ≥ 80% of playouts.
- Use it in `leading()` for both agents.
- Test it on a position with an obviously dead stone inside a living group's territory.

Check with `python3 tournament.py greedy:tactical greedy:aggressive --games 20 --seed 1` (fast, about 1 second per game). I expect `tactical` to win clearly. Tell me the win rate and the 95% range. If `tactical` loses, look at its games with `analyze_games.py --examples` before you change any weights, and explain what you see.

## Phase 2: engine speed (helps MCTS directly)
In a profile of one guided-MCTS move at move 40 (200 playouts, 4.3 s), 75% of the time was in `get_group_and_liberties` (about 86,000 calls), about 10% was `board_key()` string building for the ko check, and about 23% was reward priors copying the game.

1. Write `bench.py`: playouts per second from the empty board and from a midgame position. Load move 40 of `games/greedy-aggressive_vs_mcts-200-aggressive_002.sgf` with `analyze_games.read_sgf`. Also time one greedy move and one `mcts:200:tactical` move. Record the before numbers in your summary.
2. Speed up `GoGame._apply_move` without changing behavior:
   - Skip the suicide flood fill when the new stone has an empty neighbor.
   - For enemy neighbors, use an early-exit liberty search that stops at the first liberty, instead of building the whole liberty set.
   - Simple ko: instead of building `board_key()` twice per move, track a `ko_point`. It is set only when a move captures exactly one stone and the new stone is a single stone with exactly one liberty. Keep `board_key()` and the full history path when `superko=True`.
3. **Prove behavior is unchanged.**
   - Copy the current `GoGame` into `tests/reference_engine.py` before editing.
   - Add a test that plays at least 300 random games with the same seed in both engines and checks that board, captures, legality of every point, and the winner match after every move.
4. Make reward priors in MCTS cheaper. For example, compute the reward once per node for the top-ranked moves only. Avoid copying the whole game for every candidate if a cheaper path is easy and readable.
5. Re-run `bench.py`. Target: **at least 2× playouts per second**. Report before and after.

## Phase 3: smarter MCTS
1. **Practice-game policy option** `playout_policy="random" | "heavy"`. Heavy means:
   - capture an enemy group in atari if possible
   - otherwise save my own group in atari by extending, if that gives it 2 or more liberties
   - otherwise play a random move that is not self-atari and doesn't fill my own eye.

   Keep it fast: if heavy is more than 3× slower per playout than random, tell me.
2. **Score-aware results.** Backup value = `win (1/0) + SCORE_WEIGHT * clamp(margin / 40, -1, 1)`, with `SCORE_WEIGHT = 0.1` at the top of `mcts.py`. That way throwing stones away costs something even in decided games.
3. Plumb the new options through:
   - `mcts_decide`
   - `tournament.py` player spec `mcts:N[:strategy[:policy]]`, e.g. `mcts:200:tactical:heavy`
   - `gtp.py` (`--prior`, `--policy`)
   - `play.py` / `server.py` if it's simple
   - tests for each.
4. Use the `tactical` strategy as the MCTS prior.

## Phase 4: measure (one checkpoint)
Run these into a fresh folder so the baseline stays separate:
```
mkdir -p runs/round1
python3 tournament.py greedy:tactical greedy:aggressive --games 20 --seed 1 --csv runs/round1/results.csv --sgf runs/round1/games
python3 tournament.py mcts:200:tactical:heavy mcts:200:aggressive --games 10 --seed 1 --csv runs/round1/results.csv --sgf runs/round1/games
python3 tournament.py greedy:tactical "gnugo=gtp:gnugo --mode gtp --level 1" --games 20 --seed 1 --csv runs/round1/results.csv --sgf runs/round1/games
python3 tournament.py mcts:200:tactical:heavy "gnugo=gtp:gnugo --mode gtp --level 1" --games 10 --seed 1 --csv runs/round1/results.csv --sgf runs/round1/games
python3 make_report.py --label round1 --results runs/round1/results.csv --games "runs/round1/games/*.sgf"
```
- MCTS games take minutes each. Run the long ones in the background and tell me roughly how long they'll take.
- Then write `reports/<date>-round1/ANALYSIS.md` in the same style as the baseline:
  - each baseline problem, the new number, and whether it improved
  - what got worse
  - the next 3 changes you'd make.
- Update `CLAUDE.md` with the new rules, settings and findings.

## Success criteria
- [ ] All tests pass, including the reference-engine equality test.
- [ ] `aggressive` and `passive` produce exactly the same rewards as before (add a test comparing a few positions).
- [ ] `greedy:tactical` beats `greedy:aggressive` with the lower end of the 95% range above 50% over 20 games.
- [ ] Greedy self-atari falls from 15.6 to under 5 per 100 moves. Re-entries that died fall from 9.3 to under 4.
- [ ] MCTS playouts per second at least doubled (from `bench.py`).
- [ ] At least one win against GNU Go level 1 for any agent. If not, explain what the games show.

If a target looks unreachable, or a rule makes things worse, stop and tell me with numbers rather than tuning weights blindly.
