# =========================================================
# Progress report: charts + a checkpoint you can compare later.
#
#   python3 make_report.py --label baseline
#   python3 make_report.py --label self-atari-fix --games "games/*.sgf" --results results.csv
#
# Needs matplotlib once:   .venv/bin/pip install matplotlib
#
# Writes:
#   reports/<date>-<label>/win_rates.png        win rate of our agent per matchup (95% CI)
#   reports/<date>-<label>/mistakes_per_100.png mistakes per 100 moves, head-to-head games
#   reports/<date>-<label>/stone_fate.png       share of each player's stones that got captured
#   reports/<date>-<label>/death_maps.png       where each agent's captured stones were played
#   reports/<date>-<label>/losses_by_phase.png  when the captured stones were played
#   reports/<date>-<label>/summary.md           every number behind the charts
#   reports/progress.csv                        one row per agent per matchup per checkpoint (appended)
#   reports/progress.png                        win rates across all checkpoints so far
# =========================================================

import argparse
import csv
import os
from collections import defaultdict
from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from analyze_games import METRICS, analyze_files  # noqa: E402
from tournament import wilson_interval  # noqa: E402

# ---------- look (light surface, recessive grid, thin marks) ----------
SURFACE, INK, INK2, GRID = "#ffffff", "#191919", "#666666", "#e7e7e7"
AGENT_COLORS = {"mcts": "#257de0", "greedy": "#f47230", "kata": "#00b894",
                "gnugo": "#f2a600", "random": "#ee7fac"}
# A second variant of the same agent (e.g. greedy:tactical next to
# greedy:aggressive) takes the next free color from this list.
EXTRA_COLORS = ["#6a4ce2", "#008a17", "#ec4647", "#ee7fac"]
_assigned = {}
BLUE_RAMP = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "text.color": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
    "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
})

OUR_AGENTS = ("mcts", "greedy", "random")      # everything else is an outside engine
RANK = {"mcts": 0, "greedy": 1, "random": 2}    # which side of a matchup is "ours"


def kind(name):
    return name.split(":")[0]


def pretty(name):
    """Short display name: 'Greedy', 'MCTS', or 'Greedy (tactical)' for a
    non-default strategy."""
    parts = name.split(":")
    base = {"mcts": "MCTS", "greedy": "Greedy", "kata": "KataGo", "gnugo": "GNU Go",
            "random": "Random"}.get(parts[0], name)
    extras = [p for p in parts[1:] if not p.isdigit() and p not in ("aggressive",)]
    return f"{base} ({', '.join(extras)})" if extras else base


def register_colors(names):
    """Fix one color per agent name for this report (call once, sorted)."""
    used = set()
    for name in sorted(names, key=lambda n: (RANK.get(kind(n), 9), n)):
        base = AGENT_COLORS.get(kind(name), INK2)
        if base in used:
            base = next((c for c in EXTRA_COLORS if c not in used), INK2)
        _assigned[name] = base
        used.add(base)


def color_for(name):
    return _assigned.get(name) or AGENT_COLORS.get(kind(name), INK2)


def matchup_key(a, b):
    """(subject, opponent): the subject is our strongest agent in the game."""
    pair = sorted([a, b], key=lambda n: (RANK.get(kind(n), 9), n))
    return pair[0], pair[1]


# ---------- data ----------

def read_results(path):
    """Win/loss per matchup from results.csv (void games skipped)."""
    out = defaultdict(lambda: {"games": 0, "wins": 0, "void": 0})
    for row in csv.DictReader(open(path)):
        subject, opponent = matchup_key(row["black"], row["white"])
        m = out[(subject, opponent)]
        if not row["winner"]:
            m["void"] += 1
            continue
        winner = row["black"] if row["winner"] == "B" else row["white"]
        m["games"] += 1
        m["wins"] += winner == subject
    return out


def group_games(pattern):
    """Analyze SGFs one matchup at a time, so the same agent name in two
    different matchups doesn't get mixed together."""
    _, _, games = analyze_files([pattern])
    by_matchup = defaultdict(list)
    for g in games:
        by_matchup[matchup_key(g["black"], g["white"])].append(g["file"])
    folder = os.path.dirname(pattern) or "."
    results = {}
    for key, files in by_matchup.items():
        stats, events, _ = analyze_files([os.path.join(folder, f + ".sgf") for f in files])
        results[key] = {"stats": stats, "events": events, "games": len(files)}
    return results


def per100(stats, player, metric):
    moves = stats[player]["moves"]
    return 100 * stats[player][metric] / moves if moves else 0.0


# ---------- charts ----------

def label_bars(ax, bars, fmt):
    for bar in bars:
        w = bar.get_width()
        ax.text(w + ax.get_xlim()[1] * 0.01, bar.get_y() + bar.get_height() / 2, fmt(w),
                va="center", ha="left", color=INK, fontsize=9)


def chart_win_rates(results, out):
    rows = sorted(results.items(), key=lambda kv: (RANK.get(kind(kv[0][0]), 9), kv[0][1]))
    fig, ax = plt.subplots(figsize=(8, 0.7 * len(rows) + 1.6))
    labels, ys = [], []
    for y, ((subject, opponent), m) in enumerate(reversed(rows)):
        n, w = m["games"], m["wins"]
        rate = w / n if n else 0
        lo, hi = wilson_interval(w, n)
        ax.barh(y, rate * 100, height=0.42, color=color_for(subject), zorder=2)
        ax.plot([lo * 100, hi * 100], [y, y], color=INK, linewidth=1.2, zorder=3)
        for x in (lo * 100, hi * 100):
            ax.plot([x, x], [y - 0.12, y + 0.12], color=INK, linewidth=1.2, zorder=3)
        void = f", {m['void']} void" if m["void"] else ""
        ax.text(101, y, f"{w}/{n} wins ({rate:.0%}){void}", va="center", fontsize=9)
        labels.append(f"{pretty(subject)} vs {pretty(opponent)}")
        ys.append(y)
    ax.axvline(50, color=INK2, linewidth=0.8, linestyle=(0, (3, 3)), zorder=1)
    ax.set_yticks(ys, labels)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Win rate of the first-named agent (%) — black line = 95% confidence range")
    ax.set_title("Win rate by matchup")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.subplots_adjust(right=0.78)
    fig.savefig(os.path.join(out, "win_rates.png"), dpi=160)
    plt.close(fig)


def chart_mistakes(head_to_head, out):
    if not head_to_head:
        return
    stats = head_to_head["stats"]
    players = sorted(stats, key=lambda p: (RANK.get(kind(p), 9), p))
    metrics = ["wasted stones", "self-atari", "re-entries that died again", "lone stones",
               "eye chances missed", "eye denials missed"]
    nice = {"wasted stones": "Stones captured", "self-atari": "Self-atari moves",
            "re-entries that died again": "Re-entered a lost area\n(captured again)",
            "lone stones": "Lone stones", "eye chances missed": "Missed own 2nd eye*",
            "eye denials missed": "Didn't block enemy 2nd eye*"}
    fig, ax = plt.subplots(figsize=(8, 5.2))
    h = 0.36
    for k, p in enumerate(players):
        ys = [len(metrics) - 1 - i + (h / 2 if k == 0 else -h / 2) for i in range(len(metrics))]
        vals = [per100(stats, p, m) for m in metrics]
        bars = ax.barh(ys, vals, height=h - 0.04, color=color_for(p), label=pretty(p), zorder=2)
        label_bars(ax, bars, lambda v: f"{v:.1f}")
    ax.set_yticks(range(len(metrics)), [nice[m] for m in reversed(metrics)])
    ax.set_xlim(0, max(per100(stats, p, m) for p in players for m in metrics) * 1.18)
    ax.set_xlabel("Per 100 moves by that agent (lower is better)")
    ax.set_title(f"Mistakes: {' vs '.join(pretty(p) for p in players)} ({head_to_head['games']} games)")
    ax.legend(frameon=False, loc="lower right")
    ax.grid(axis="y", visible=False)
    fig.text(0.01, 0.01, "*single-point eyes only; approximate", color=INK2, fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(os.path.join(out, "mistakes_per_100.png"), dpi=160)
    plt.close(fig)


def chart_stone_fate(analyses, out):
    rows = []
    for (subject, opponent), a in analyses.items():
        for p in (subject, opponent):
            other = opponent if p == subject else subject
            s = a["stats"][p]
            if s["moves"]:
                rows.append((f"{pretty(p)} (vs {pretty(other)})", p,
                             100 * s["wasted stones"] / s["moves"], s["wasted stones"], s["moves"]))
    rows.sort(key=lambda r: r[2])
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(rows) + 1.5))
    bars = ax.barh(range(len(rows)), [r[2] for r in rows], height=0.5,
                   color=[color_for(r[1]) for r in rows], zorder=2)
    ax.set_xlim(0, 105)
    for bar, r in zip(bars, rows):
        ax.text(bar.get_width() + 1, bar.get_y() + bar.get_height() / 2,
                f"{r[2]:.0f}%  ({r[3]} of {r[4]} stones)", va="center", fontsize=9)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.set_xlabel("Share of the stones each player placed that were later captured (%)")
    ax.set_title("How many stones each player threw away")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "stone_fate.png"), dpi=160)
    plt.close(fig)


def chart_death_maps(analyses, out):
    panels = []
    for (subject, opponent), a in sorted(analyses.items(), key=lambda kv: kv[0][1]):
        for p in (subject, opponent):
            if kind(p) in OUR_AGENTS:
                grid = [[0] * 9 for _ in range(9)]
                for e in a["events"]:
                    if e["player"] == p and e["kind"] == "stone captured":
                        r, c = e["point"]
                        grid[r][c] += 1
                other = opponent if p == subject else subject
                panels.append((f"{pretty(p)}'s stones (vs {pretty(other)})", grid, a["games"]))
    if not panels:
        return
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", BLUE_RAMP)
    per_game = [[[v / g for v in row] for row in grid] for _, grid, g in panels]
    vmax = max(max(max(row) for row in m) for m in per_game) or 1
    fig, axes = plt.subplots(1, len(panels), figsize=(3.3 * len(panels), 3.9))
    axes = axes if len(panels) > 1 else [axes]
    for ax, (title, _, g), m in zip(axes, panels, per_game):
        im = ax.imshow(m, cmap=cmap, vmin=0, vmax=vmax)
        for r in range(9):
            for c in range(9):
                if m[r][c] >= vmax * 0.5:
                    ax.text(c, r, f"{m[r][c]:.1f}", ha="center", va="center", fontsize=6.5,
                            color="#ffffff")
        ax.set_title(f"{title}\n{g} games", fontsize=10)
        ax.set_xticks(range(9))
        ax.set_yticks(range(9))
        ax.tick_params(labelsize=7, length=0)
        ax.grid(False)
        for spine in ax.spines.values():
            spine.set_visible(False)
    cbar = fig.colorbar(im, ax=axes, fraction=0.025, pad=0.02)
    cbar.set_label("Stones captured on this point, per game", color=INK2)
    cbar.outline.set_visible(False)
    fig.suptitle("Where each agent's stones died (row, col like play.py)", x=0.01, ha="left",
                 fontweight="bold", fontsize=12)
    fig.savefig(os.path.join(out, "death_maps.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def chart_phases(head_to_head, out):
    if not head_to_head:
        return
    buckets = [(1, 30, "Moves 1–30"), (31, 60, "31–60"), (61, 90, "61–90"), (91, 999, "91+")]
    stats = head_to_head["stats"]
    players = sorted(stats, key=lambda p: (RANK.get(kind(p), 9), p))
    fig, ax = plt.subplots(figsize=(8, 4.2))
    width = 0.36
    for k, p in enumerate(players):
        counts = [0] * len(buckets)
        for e in head_to_head["events"]:
            if e["player"] == p and e["kind"] == "stone captured":
                for i, (lo, hi, _) in enumerate(buckets):
                    if lo <= e["move"] <= hi:
                        counts[i] += 1
        per_game = [c / head_to_head["games"] for c in counts]
        xs = [i + (k - 0.5) * width for i in range(len(buckets))]
        bars = ax.bar(xs, per_game, width=width - 0.04, color=color_for(p), label=pretty(p), zorder=2)
        for bar, v in zip(bars, per_game):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.1, f"{v:.1f}", ha="center", fontsize=9)
    ax.set_xticks(range(len(buckets)), [b[2] for b in buckets])
    ax.set_ylabel("Stones later captured, per game")
    ax.set_xlabel("When the stone was played (game move number)")
    ax.set_title("When the lost stones were played")
    ax.legend(frameon=False)
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "losses_by_phase.png"), dpi=160)
    plt.close(fig)


def chart_progress(progress_path, out_root):
    """One small panel per matchup: win rate at every checkpoint, with its
    95% range, so each line can be read on its own."""
    rows = [r for r in csv.DictReader(open(progress_path)) if r["role"] == "subject" and r["games"] != "0"]
    checkpoints = []
    for r in rows:
        cp = f"{r['date']}\n{r['label']}"
        if cp not in checkpoints:
            checkpoints.append(cp)
    series = defaultdict(list)
    for r in rows:
        cp = checkpoints.index(f"{r['date']}\n{r['label']}")
        series[(r["agent"], r["opponent"])].append(
            (cp, float(r["win_rate"]) * 100, float(r["ci_low"]) * 100, float(r["ci_high"]) * 100, r["games"]))
    keys = sorted(series, key=lambda k: (RANK.get(kind(k[0]), 9), k[1]))
    fig, axes = plt.subplots(1, len(keys), figsize=(3.4 * len(keys), 3.8), sharey=True, squeeze=False)
    for ax, key in zip(axes[0], keys):
        pts = series[key]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        for x, y, lo, hi, _ in pts:
            ax.plot([x, x], [lo, hi], color=color_for(key[0]), alpha=0.35, linewidth=6,
                    solid_capstyle="round", zorder=1)
        ax.plot(xs, ys, marker="o", markersize=8, linewidth=2, color=color_for(key[0]),
                markeredgecolor=SURFACE, markeredgewidth=2, zorder=2)
        x, y, _, _, n = pts[-1]
        ax.annotate(f"{y:.0f}% ({n} games)", (x, y), textcoords="offset points", xytext=(10, 0),
                    va="center", fontsize=9)
        ax.axhline(50, color=INK2, linewidth=0.8, linestyle=(0, (3, 3)), zorder=0)
        ax.set_title(f"{pretty(key[0])} vs {pretty(key[1])}", fontsize=11)
        ax.set_xticks(range(len(checkpoints)), checkpoints, fontsize=7.5)
        ax.set_xlim(-0.5, len(checkpoints) - 0.5 + 0.9)
        ax.grid(axis="x", visible=False)
    axes[0][0].set_ylim(-5, 105)
    axes[0][0].set_ylabel("Win rate (%) — band = 95% range")
    fig.suptitle("Progress across checkpoints", x=0.01, ha="left", fontweight="bold", fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(out_root, "progress.png"), dpi=160)
    plt.close(fig)


# ---------- main ----------

def main():
    parser = argparse.ArgumentParser(description="Build progress charts from results.csv and saved games.")
    parser.add_argument("--label", default="checkpoint", help="short name for this checkpoint, e.g. baseline")
    parser.add_argument("--results", default="results.csv")
    parser.add_argument("--games", default="games/*.sgf")
    parser.add_argument("--out", default="reports")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()

    out = os.path.join(args.out, f"{args.date}-{args.label}")
    os.makedirs(out, exist_ok=True)

    results = read_results(args.results)
    analyses = group_games(args.games)
    register_colors({n for key in list(results) + list(analyses) for n in key})
    # Mistake charts use the biggest matchup between two of our own agents.
    internal = [a for (s, o), a in analyses.items() if kind(s) in OUR_AGENTS and kind(o) in OUR_AGENTS]
    head_to_head = max(internal, key=lambda a: a["games"], default=None)

    chart_win_rates(results, out)
    chart_mistakes(head_to_head, out)
    chart_stone_fate(analyses, out)
    chart_death_maps(analyses, out)
    chart_phases(head_to_head, out)

    # ---- checkpoint rows ----
    progress_path = os.path.join(args.out, "progress.csv")
    fields = ["date", "label", "agent", "opponent", "role", "games", "wins", "win_rate",
              "ci_low", "ci_high", "void", "moves"] + [f"{m} per 100" for m in METRICS]
    new = not os.path.exists(progress_path)
    with open(progress_path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if new:
            writer.writeheader()
        for (subject, opponent), m in sorted(results.items()):
            stats = analyses.get((subject, opponent), {}).get("stats", {})
            for agent, other, role in ((subject, opponent, "subject"), (opponent, subject, "opponent")):
                n = m["games"]
                wins = m["wins"] if role == "subject" else n - m["wins"]
                lo, hi = wilson_interval(wins, n)
                row = {"date": args.date, "label": args.label, "agent": agent, "opponent": other,
                       "role": role, "games": n, "wins": wins,
                       "win_rate": f"{wins / n:.3f}" if n else "", "ci_low": f"{lo:.3f}",
                       "ci_high": f"{hi:.3f}", "void": m["void"],
                       "moves": stats[agent]["moves"] if agent in stats else ""}
                for metric in METRICS:
                    row[f"{metric} per 100"] = f"{per100(stats, agent, metric):.2f}" if agent in stats else ""
                writer.writerow(row)
    chart_progress(progress_path, args.out)

    # ---- numbers behind the charts ----
    lines = [f"# Checkpoint {args.date} – {args.label}", "",
             "## Win rates (from results.csv; void games excluded)", "",
             "| Matchup | Wins | Win rate | 95% range | Void |", "|---|---|---|---|---|"]
    for (subject, opponent), m in sorted(results.items()):
        n, w = m["games"], m["wins"]
        lo, hi = wilson_interval(w, n)
        lines.append(f"| {subject} vs {opponent} | {w}/{n} | {w / n:.0%} | {lo:.0%}–{hi:.0%} | {m['void']} |"
                     if n else f"| {subject} vs {opponent} | 0/0 | – | – | {m['void']} |")
    for (subject, opponent), a in sorted(analyses.items()):
        stats = a["stats"]
        lines += ["", f"## {subject} vs {opponent}: {a['games']} games with move records", "",
                  "| Metric | " + " | ".join(stats) + " |", "|---|" + "---|" * len(stats)]
        for metric in ["moves"] + METRICS:
            if any(stats[p][metric] for p in stats) or metric == "moves":
                lines.append(f"| {metric} | " + " | ".join(
                    f"{stats[p][metric]}" + ("" if metric == "moves" else f" ({per100(stats, p, metric):.1f}/100)")
                    for p in stats) + " |")
    no_sgf = [k for k in results if k not in analyses]
    if no_sgf:
        lines += ["", "Matchups without saved games (results only): " +
                  ", ".join(f"{s} vs {o}" for s, o in no_sgf) +
                  ". Run tournaments with `--sgf games` to analyze them."]
    open(os.path.join(out, "summary.md"), "w").write("\n".join(lines) + "\n")
    print(f"Wrote charts and summary to {out}/ and appended to {progress_path}")


if __name__ == "__main__":
    main()
