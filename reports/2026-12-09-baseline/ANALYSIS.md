# Baseline analysis – 2026-12-09

**Data:** results.csv (30 games), plus move records for 20 of them:
- MCTS vs greedy: 10 games with move records
- MCTS vs KataGo: 10 games with move records, rebuilt from KataGo's log; 2 are void
- Greedy vs GNU Go: 10 games, results only

All 20 move records were checked against their results.csv rows: same players, same move counts, same winners. Exact numbers are in `summary.md`.

Agents at this checkpoint:
- **Greedy:** `aggressive` strategy, picks the move with the highest reward.
- **MCTS:** 200 playouts, guided by `aggressive`.

## 1. Results

![win rates](win_rates.png)

| Matchup | Result | 95% range |
|---|---|---|
| MCTS vs greedy | 8/10 | 49–94% |
| MCTS vs KataGo (1 visit) | 0/8, 2 void | 0–32% |
| Greedy vs GNU Go (level 1) | 0/10 | 0–28% |

- MCTS is probably stronger than greedy, but 10 games can't prove it: the range still reaches 49%.
- Both agents lose every game to real engines.
- The 2 void KataGo games were a rules mismatch (simple ko vs superko) in our tournament code, fixed today. KataGo was far ahead in both, so the real record is effectively 0/10.
- White won 7 of the 10 MCTS-vs-greedy games. Colors alternate, so this doesn't bias the head-to-head, but it suggests komi 7.5 is generous at this level of play.

## 2. Your observations, tested

![mistakes](mistakes_per_100.png)

| Your note | What the games show | Verdict |
|---|---|---|
| Bots keep throwing stones into areas that are already lost | 32% of greedy's stones and 28% of MCTS's were captured. Against KataGo, MCTS lost **91%** of its stones. 45 greedy and 33 MCTS stones went back onto points where they had already been captured, and died again. | **Confirmed**, the biggest single source of lost points |
| Both sides miss the point that blocks a second eye, for many rounds | 38 turns where greedy could have blocked MCTS's second eye and didn't. 34 turns where MCTS could have made its own group alive and didn't. | **Confirmed** (the count only sees single-point eyes) |
| MCTS spreads out, then abandons stones that could have lived | 28 of MCTS's 33 lone stones died (85%). MCTS loses 3.6 stones per game that were played in moves 1–30, versus 0.5 for greedy. | **Confirmed**. MCTS's early stones are its weak point. |
| Greedy plays the center even into atari | Greedy made 15.6 self-atari moves per 100 moves (2.4× MCTS), and 77% were captured the very next turn. The center itself was never re-opened in these games. MCTS replayed the center 12 times against KataGo, 3 times into atari. | **Partly**. The real problem is self-atari everywhere, of which the center is one case. |
| Greedy plays back into a structure it just lost | 45 re-entries that died again (9.3 per 100 moves). Greedy's losses peak in moves 61–90 (7.6 stones per game). | **Confirmed** |

![when](losses_by_phase.png)

![where](death_maps.png)

- **Greedy's** stones die mostly on the first and second lines: the edges and top rows. These are late invasions into areas MCTS already controls, which matches the "throws stones into lost areas" note.
- **MCTS's** losses to KataGo are concentrated in the center, where its spread-out opening stones get cut apart.

![fate](stone_fate.png)

## 3. Why it happens, in the current code

### Greedy (`agent.py` + `reward.py` + `strategies.py`)

1. **Nothing checks whether a stone can survive.** The rewards come from position (`center`, `edge`, `corner`) and contact (`liberty_connection` +60, `capture` +100 per stone). No rule looks at the liberties of the group the new stone joins. So:
   - A move that touches an enemy stone and one of its own scores at least +60, even when it's a self-atari or deep inside dead territory.
   - Nothing penalizes self-atari or losing a liberty race.
2. **Life is under-rewarded, and stopping the opponent's life is not rewarded at all.** `two_eyes` (+30) is worth half of `liberty_connection` (+60). No rule rewards taking the opponent's eye point. That is exactly the "both miss the vital point" pattern.
3. **The center bonus never turns off.** It's small (+10 max), but it breaks ties toward the center all game long. With no self-atari penalty, that can mean the center even when it's in atari.
4. **The pass decision uses a raw count that doesn't recognize dead stones** (`leading()` → `game.score()`). The bot counts its own doomed stones as points, so it may pass too early, as seen in Sabaki against KataGo.

### MCTS (`mcts.py`)

1. **Too few playouts per candidate.** 200 playouts spread over 20–40 candidate moves leave about 5–10 per move. In the profiled position at move 40, the chosen move had been tried **9 times** (44% win rate). That's mostly noise, which explains moves that look random.
2. **It only scores win/loss.** Once a game is clearly won or lost, every move has nearly the same win rate, so wasting stones costs nothing in the search. That's why it keeps throwing stones away against KataGo.
3. **Practice games are completely random.** Neither side captures, saves stones in atari or avoids self-atari on purpose, so the results are a poor estimate of what really happens on the board.
4. **The guide is the greedy reward.** `prior="aggressive"` brings in all of greedy's blind spots: no self-atari penalty, no life-and-death awareness, the center pull.
5. **Speed is the bottleneck.** About 160 playouts per second, measured on the cloud test machine. In a profile of one move:
   - 75% of the time goes to rebuilding groups and liberties from scratch (`get_group_and_liberties` runs about 86,000 times).
   - About 10% goes to building board strings for the ko check on every move.
   - About 23% goes to reward priors, each of which copies the whole game.

## 4. What to change, in the current structure

All of these fit the existing pattern: a rule function in `reward.py` plus its weight in `strategies.py`. That keeps `aggressive` and `passive` unchanged as the baseline. In a quick 4-game check, `passive` already beat `aggressive` 3–1 with about half the stone losses, so the direction (less contact, more life) looks right.

| Priority | Change | Targets |
|---|---|---|
| 1 | `self_atari` penalty (your rule idea #3): the new group has 1 liberty and nothing was captured | 15.6 self-ataris/100 for greedy |
| 2 | `losing_fight` penalty: the new group has ≤2 liberties and fewer than every enemy group it touches, or the point is where your stones were captured and the opponent surrounds it | re-entries, wasted stones |
| 3 | `block_eye` reward: playing on the opponent's two-eye point; raise `two_eyes` above `liberty_connection` | eye denials and chances missed |
| 4 | `lone_stone` penalty (same definition as the analyzer) plus a small `own_liberties` reward (your idea #1) | lone stones, early losses |
| 5 | `atari_enemy` reward (your idea #4) | turns contact into real threats |
| 6 | The center bonus only in the opening (e.g. first 12 moves) | center pull |
| 7 | MCTS: faster engine, smarter practice games (capture / escape atari / no self-atari), score-aware results (a win plus a small bonus for margin) | noise, decided-game waste |
| 8 | Pass decision: estimate which stones are dead by averaging the final owner of each point over many quick random games | early passes |

The step-by-step plan for these changes is in `reports/CLAUDE_CODE_PROMPT.md`.

**Measuring success:** run new tournaments into a fresh folder, then `make_report.py --label <name>`. Compare `progress.png` and `summary.md` against this baseline.
- Mistake rates per 100 moves should fall.
- The new greedy strategy should beat `greedy:aggressive`.
- MCTS should get more playouts per second.
- The first real target against outside engines is a win against GNU Go level 1.
