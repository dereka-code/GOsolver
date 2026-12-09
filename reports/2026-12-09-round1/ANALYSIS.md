# Round 1 analysis – 2026-12-09

**Data:** `runs/round1/results.csv` (60 games, none void), with move records for all 60 in `runs/round1/games/`. Exact numbers are in `summary.md`.

| Matchup | Games |
|---|---|
| greedy:tactical vs greedy:aggressive | 20 |
| mcts:200:tactical:heavy vs mcts:200:aggressive | 10 |
| greedy:tactical vs GNU Go level 1 | 20 |
| mcts:200:tactical:heavy vs GNU Go level 1 | 10 |

What changed since the baseline:
- **Greedy:** the new `tactical` strategy: `aggressive` plus `self_atari`, `losing_fight`, `block_eye`, `lone_stone`, `atari_enemy`, `own_liberties`. `two_eyes` is raised to 100, and the center bonus stops after move 12.
- **Pass decision:** "am I ahead?" now removes dead stones first. A stone counts as dead if the opponent owns its point in at least 80% of 30 random playouts.
- **Engine:** 4–5× faster. A test checks it against the old engine over 300 random games.
- **MCTS:** heavy practice games (capture, escape atari, no self-atari) and a small score-margin bonus in the backup. Guided by `tactical`.

> **Chart note:** `make_report.py` breaks ties between two of our own agents alphabetically. So `win_rates.png` and `progress.png` show these matchups from the **old** agent's side: "Greedy vs Greedy (tactical): 0%" means tactical won 100%.

## 1. Results

![win rates](win_rates.png)

| Matchup | Result | 95% range |
|---|---|---|
| greedy:tactical vs greedy:aggressive | **20/20** | 84–100% |
| mcts:200:tactical:heavy vs mcts:200:aggressive | **9/10** | 60–98% |
| greedy:tactical vs GNU Go level 1 | 0/20 | 0–16% |
| mcts:200:tactical:heavy vs GNU Go level 1 | 0/10 | 0–28% |

- Both new agents clearly beat the version they replace. The lower end of both ranges is above 50%.
- **Still no win against GNU Go**, but the losses got much smaller:

  | Agent vs GNU Go | Average loss | Closest game |
  |---|---|---|
  | greedy:aggressive (baseline, 10 games) | 95.8 points | 80.5 |
  | greedy:tactical (20 games) | 66.0 points | 13.5 |
  | mcts:200:tactical:heavy (10 games) | 60.4 points | **3.5** |

  As White (with komi), MCTS lost by only 42.9 points on average, against 77.9 as Black.
- GNU Go's scores count prisoners: some margins exceed 88.5, which is impossible with area scoring. So a stone thrown away costs about one extra point in these margins.

## 2. Each baseline problem, before and after

Per 100 moves. The baseline numbers come from MCTS-vs-greedy games. The round-1 head-to-head numbers come from each new agent against its own old version. Different opponents shift these counts somewhat, so read small changes with care.

![mistakes](mistakes_per_100.png)

### Greedy

| Problem | Baseline (greedy:aggressive) | Round 1 (greedy:tactical) | Target | Verdict |
|---|---|---|---|---|
| Self-atari | 15.6 | **0.8** | < 5 | **Fixed** |
| Self-atari punished next turn | 12.0 | 0.8 | | Fixed |
| Re-entries that died again | 9.3 | **0.7** | < 4 | **Fixed** |
| Stones lost (wasted) | 31.7 | **5.3** | | Much better |
| Lone stones (that died) | 6.4 (6.4) | 1.2 (0.7) | | Much better |
| Eye denials missed | 7.9 | 0.8 | | Better |
| Eye chances missed | 1.0 | 1.4 | | Slightly worse (14 turns in 20 games) |

### MCTS

| Problem | Baseline (mcts:200:aggressive) | Round 1 (mcts:200:tactical:heavy) | Verdict |
|---|---|---|---|
| Self-atari | 6.6 | 1.1 | Better |
| Re-entries that died again | 6.8 | 2.9 | Better |
| Stones lost (wasted) | 27.6 | 16.0 | Better |
| Lone stones (that died) | 6.8 (5.8) | 2.0 (1.6) | Better |
| Eye chances missed | 7.1 | 4.7 | Better |
| Eye denials missed | 2.1 | **12.5** | **Worse** (see section 3) |
| Playouts per second, guided, move 40 (`bench.py`) | 231 | **1032** | 4.5× faster |
| Playouts per second, pure | 368 | 1705 | 4.6× faster |
| Seconds per mcts:200 move | 0.87 | 0.20 (random playouts), 0.28 (heavy playouts) | |

### Pass decision

- **Dead stones:** fixed. A stone that is hopeless inside the opponent's territory no longer counts as a point for its owner. A test covers this.
- **New problem:** the bot can pass early when large areas are still open. In 2 of the 20 greedy games against GNU Go (games 4 and 6), GNU Go passed and our bot passed straight back with 39 and 30 open points left.
  - Example: in game 4 the raw count was White (us) 31.5, Black 18. The 30-odd open points on the right counted for nobody, yet our own playouts gave most of them to Black. GNU Go scored the game B+39.5.
  - Dead-stone removal doesn't help when the board isn't finished: empty points still count only when fully enclosed.

## 3. What got worse, and why

1. **Eye denials missed against GNU Go:** 14.4 per 100 moves for greedy and 28.8 for MCTS. Against MCTS-aggressive, MCTS missed 12.5.
   - `block_eye` (+90) almost always lands on a point inside the opponent's shape that is also self-atari (−120) or a losing fight (−80). The total is negative, so greedy, and MCTS through its prior, skip it.
   - Taking an eye point by throwing in a stone that will be captured is often correct Go. The current weights forbid it.
   - These counts only see single-point eyes and also include groups that are already safe, so they overstate the problem. The direction is still clear.
2. **Greedy self-atari against GNU Go:** 9.3 per 100 moves, compared with 0.8 in the head-to-head games.
   - All 83 came at move 60 or later.
   - In 38 of the 40 I checked, every move greedy could play had a negative total.
   - Greedy never passes by choice, so once the board is settled it keeps dropping stones into GNU Go's area. Only 9 were captured on the next turn, but under GNU Go's prisoner-counting score each one costs about a point.
3. **Early passes:** see "Pass decision" above.
4. **MCTS with heavy playouts is slower per move:** 0.28 s against 0.155 s for `mcts:200:aggressive` in the match. That's the 1.8× cost of heavy playouts plus the bigger `tactical` prior. Both agents still had the same 200 playouts, so the 9/10 is a like-for-like comparison.

## 4. Why we still lose to GNU Go

The losses are now mostly **territory**, not dead stones.
- Greedy lost 8.4 stones per game but 66 points.
- MCTS lost 11 stones per game but 60 points.

Nothing in our agents values *empty* points:
- The reward rules are all about contact and liberties.
- MCTS's random practice games are a weak judge of who owns open areas with only 200 playouts.

GNU Go simply walls off more of the board. The near-miss (B+3.5, MCTS as White) and the clear White/Black split suggest MCTS is within reach once it understands territory, or gets more playouts per move.

## 5. Success criteria

| Criterion | Status |
|---|---|
| All tests pass, including the reference-engine equality test | ✅ 113 tests |
| `aggressive` and `passive` give exactly the same rewards as before | ✅ snapshot test over 6 positions × 81 points × 2 colors |
| greedy:tactical beats greedy:aggressive, lower end of the 95% range > 50% | ✅ 20/20, 84–100% |
| Greedy self-atari < 5 per 100 moves, re-entries < 4 | ✅ 0.8 and 0.7 (head-to-head). Against GNU Go, self-atari is 9.3, all at move 60+ (section 3) |
| MCTS playouts per second at least doubled | ✅ 4.5× guided, 4.6× pure |
| At least one win against GNU Go level 1 | ❌ 0/30. Closest loss 3.5 points (section 4) |

## 6. Next 3 changes

1. **Count territory when deciding to pass.** Score every point by its playout ownership: a stone, or an empty point, belongs to whoever owns it in most playouts, and that also removes dead stones. Pass only when that estimate says we're ahead. This fixes the 2/20 early passes. The data is already in `ownership.estimate_ownership`.
2. **Spend the speed-up on more playouts.** 200 playouts now take 0.28 s. `mcts:800:tactical:heavy` would take about 1.1 s per move, less than the baseline's 200-playout moves took on the slower machine. Run 20 games against GNU Go level 1 (about 30 minutes). Given the 3.5-point loss, this is the cheapest shot at a first win.
3. **A territory rule.** Add a rule that rewards empty points the move makes "ours". For example, use the share of nearby empty points closer to our stones than to the enemy's (the heatmap/influence idea from the notebook notes). Or use the playout ownership change as a prior for MCTS. This attacks the real gap against GNU Go. Section 4 shows the losses are territory, not stones.

Also worth a small follow-up: let `block_eye` override `self_atari` when the move takes the last eye point of a group that isn't alive yet. Test that against the eye-denial numbers.
