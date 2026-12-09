# Checkpoint 2026-12-09 – round1

## Win rates (from results.csv; void games excluded)

| Matchup | Wins | Win rate | 95% range | Void |
|---|---|---|---|---|
| greedy:aggressive vs greedy:tactical | 0/20 | 0% | 0%–16% | 0 |
| greedy:tactical vs gnugo | 0/20 | 0% | 0%–16% | 0 |
| mcts:200:aggressive vs mcts:200:tactical:heavy | 1/10 | 10% | 2%–40% | 0 |
| mcts:200:tactical:heavy vs gnugo | 0/10 | 0% | 0%–28% | 0 |

## greedy:aggressive vs greedy:tactical: 20 games with move records

| Metric | greedy:tactical | greedy:aggressive |
|---|---|---|
| moves | 989 | 987 |
| wasted stones | 52 (5.3/100) | 641 (64.9/100) |
| re-entries that died again | 7 (0.7/100) | 197 (20.0/100) |
| self-atari | 8 (0.8/100) | 141 (14.3/100) |
| self-atari punished next turn | 8 (0.8/100) | 128 (13.0/100) |
| self-atari on center | 0 (0.0/100) | 2 (0.2/100) |
| center replays | 0 (0.0/100) | 8 (0.8/100) |
| lone stones | 12 (1.2/100) | 115 (11.7/100) |
| lone stones that died | 7 (0.7/100) | 112 (11.3/100) |
| eye chances missed | 14 (1.4/100) | 2 (0.2/100) |
| eye denials missed | 8 (0.8/100) | 38 (3.9/100) |

## greedy:tactical vs gnugo: 20 games with move records

| Metric | greedy:tactical | gnugo |
|---|---|---|
| moves | 890 | 880 |
| wasted stones | 167 (18.8/100) | 50 (5.7/100) |
| re-entries that died again | 6 (0.7/100) | 2 (0.2/100) |
| self-atari | 83 (9.3/100) | 0 (0.0/100) |
| self-atari punished next turn | 9 (1.0/100) | 0 (0.0/100) |
| center replays | 2 (0.2/100) | 3 (0.3/100) |
| lone stones | 17 (1.9/100) | 3 (0.3/100) |
| lone stones that died | 1 (0.1/100) | 0 (0.0/100) |
| eye chances missed | 0 (0.0/100) | 77 (8.8/100) |
| eye denials missed | 128 (14.4/100) | 8 (0.9/100) |

## mcts:200:aggressive vs mcts:200:tactical:heavy: 10 games with move records

| Metric | mcts:200:tactical:heavy | mcts:200:aggressive |
|---|---|---|
| moves | 449 | 449 |
| wasted stones | 72 (16.0/100) | 159 (35.4/100) |
| re-entries that died again | 13 (2.9/100) | 38 (8.5/100) |
| self-atari | 5 (1.1/100) | 53 (11.8/100) |
| self-atari punished next turn | 4 (0.9/100) | 39 (8.7/100) |
| center replays | 2 (0.4/100) | 0 (0.0/100) |
| lone stones | 9 (2.0/100) | 21 (4.7/100) |
| lone stones that died | 7 (1.6/100) | 18 (4.0/100) |
| eye chances missed | 21 (4.7/100) | 48 (10.7/100) |
| eye denials missed | 56 (12.5/100) | 36 (8.0/100) |

## mcts:200:tactical:heavy vs gnugo: 10 games with move records

| Metric | mcts:200:tactical:heavy | gnugo |
|---|---|---|
| moves | 430 | 425 |
| wasted stones | 111 (25.8/100) | 20 (4.7/100) |
| re-entries that died again | 4 (0.9/100) | 1 (0.2/100) |
| self-atari | 30 (7.0/100) | 2 (0.5/100) |
| self-atari punished next turn | 7 (1.6/100) | 1 (0.2/100) |
| center replays | 1 (0.2/100) | 0 (0.0/100) |
| lone stones | 13 (3.0/100) | 5 (1.2/100) |
| lone stones that died | 3 (0.7/100) | 1 (0.2/100) |
| eye chances missed | 9 (2.1/100) | 109 (25.6/100) |
| eye denials missed | 124 (28.8/100) | 13 (3.1/100) |
