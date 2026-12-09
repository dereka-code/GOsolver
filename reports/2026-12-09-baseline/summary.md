# Checkpoint 2026-12-09 – baseline

## Win rates (from results.csv; void games excluded)

| Matchup | Wins | Win rate | 95% range | Void |
|---|---|---|---|---|
| greedy:aggressive vs gnugo | 0/10 | 0% | 0%–28% | 0 |
| mcts:200:aggressive vs greedy:aggressive | 8/10 | 80% | 49%–94% | 0 |
| mcts:200:aggressive vs kata | 0/8 | 0% | 0%–32% | 2 |

## mcts:200:aggressive vs greedy:aggressive: 10 games with move records

| Metric | greedy:aggressive | mcts:200:aggressive |
|---|---|---|
| moves | 482 | 482 |
| wasted stones | 153 (31.7/100) | 133 (27.6/100) |
| re-entries that died again | 45 (9.3/100) | 33 (6.8/100) |
| self-atari | 75 (15.6/100) | 32 (6.6/100) |
| self-atari punished next turn | 58 (12.0/100) | 29 (6.0/100) |
| lone stones | 31 (6.4/100) | 33 (6.8/100) |
| lone stones that died | 31 (6.4/100) | 28 (5.8/100) |
| eye chances missed | 5 (1.0/100) | 34 (7.1/100) |
| eye denials missed | 38 (7.9/100) | 10 (2.1/100) |

## mcts:200:aggressive vs kata: 10 games with move records

| Metric | mcts:200:aggressive | kata |
|---|---|---|
| moves | 547 | 552 |
| wasted stones | 498 (91.0/100) | 55 (10.0/100) |
| re-entries that died again | 161 (29.4/100) | 20 (3.6/100) |
| self-atari | 130 (23.8/100) | 17 (3.1/100) |
| self-atari punished next turn | 87 (15.9/100) | 14 (2.5/100) |
| self-atari on center | 3 (0.5/100) | 0 (0.0/100) |
| center replays | 12 (2.2/100) | 0 (0.0/100) |
| lone stones | 96 (17.6/100) | 8 (1.4/100) |
| lone stones that died | 83 (15.2/100) | 4 (0.7/100) |
| eye chances missed | 0 (0.0/100) | 137 (24.8/100) |
| eye denials missed | 147 (26.9/100) | 0 (0.0/100) |

Matchups without saved games (results only): greedy:aggressive vs gnugo. Run tournaments with `--sgf games` to analyze them.
