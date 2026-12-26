"""Step 6: presentation charts, saved to outputs/charts/.

  1_league_star_edge.png    league-wide net rating in the four star situations (with 95% margins)
  2_team_grid.png           every team's net rating in the four situations
  3_star_dependence.png     star dependence per team: raw estimate +/- margin, and sample-size-adjusted value
  4_dependence_vs_wins.png  adjusted star dependence vs. ACC regular-season win %

Usage: python src/charts.py   (run net_ratings.py and rankings.py first)
"""
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from adjustText import adjust_text
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

from fetch_game import SEASON, acc_conference_games
from net_ratings import rate, team_view

matplotlib.use("Agg")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "charts"
SOURCE = "Source: ESPN play-by-play via SportsDataverse, 2025-26 ACC conference games (incl. ACC Tournament)"

# palette (validated reference palette: blue <-> red diverging, gray midpoint)
BLUE, BLUE_DARK, RED, GRAY_MID = "#257de0", "#1757ac", "#ec4647", "#efefef"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e5e5e5"
DIVERGING = LinearSegmentedColormap.from_list("div", ["#c62f30", RED, "#f4a3a3", GRAY_MID, "#9dc8f7", BLUE, "#1757ac"])

plt.rcParams.update({
    "font.family": "Inter", "font.size": 11, "text.color": TEXT,
    "axes.edgecolor": GRID, "axes.labelcolor": TEXT_2, "axes.titlesize": 15, "axes.titleweight": "semibold",
    "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
    "xtick.color": TEXT_2, "ytick.color": TEXT_2, "xtick.labelcolor": TEXT_2, "ytick.labelcolor": TEXT,
    "figure.facecolor": "white", "savefig.facecolor": "white", "savefig.dpi": 200,
})
SITUATIONS = ["both_on", "advantage", "exposed", "both_off"]
SIT_LABEL = {"both_on": "Both stars ON", "advantage": "Our star ON\ntheirs OFF",
             "exposed": "Our star OFF\ntheirs ON", "both_off": "Both stars OFF"}


def finish(fig, ax, path, subtitle=None):
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=TEXT_2, fontsize=10.5, va="bottom")
    fig.text(0.01, -0.02, SOURCE, color=TEXT_2, fontsize=8.5, va="top")
    fig.savefig(path, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    print("saved", path.relative_to(ROOT))


def league_chart():
    poss = pd.read_csv(ROOT / "data" / "processed" / f"acc_possessions_{SEASON}.csv")
    v = team_view(poss[poss.lineup_known])
    v = v[v.our_played & v.their_played]
    r = v.groupby("box").apply(rate, include_groups=False).loc[SITUATIONS]

    fig, ax = plt.subplots(figsize=(8, 4.8))
    x = np.arange(4)
    colors = [BLUE if n > 0 else RED if n < 0 else "#9c9c9c" for n in r.net]
    ax.bar(x, r.net, width=0.5, color=colors, zorder=2)
    ax.errorbar(x, r.net, yerr=r.margin_95, fmt="none", ecolor=TEXT_2, elinewidth=1.5, capsize=6, zorder=3)
    ax.axhline(0, color=TEXT_2, lw=1)
    for xi, (n, m, p) in enumerate(zip(r.net, r.margin_95, r.off_poss)):
        y = n + (m + 1.2 if n >= 0 else -m - 1.2)
        ax.text(xi, y, f"{n:+.1f}", ha="center", va="bottom" if n >= 0 else "top", fontsize=12, fontweight="semibold")
    ax.set_xticks(x, [f"{SIT_LABEL[s]}\n{int(p):,} poss." for s, p in zip(SITUATIONS, r.off_poss)])
    ax.tick_params(axis="x", length=0, labelcolor=TEXT)
    ax.set_ylim(-17, 17)
    ax.set_ylabel("Net rating per 100 possessions")
    ax.grid(axis="y", color=GRID, zorder=0)
    ax.spines["bottom"].set_visible(False)
    ax.set_title("Having the star edge is worth about 7 points per 100 possessions", pad=28)
    finish(fig, ax, OUT / "1_league_star_edge.png",
           "All 18 ACC teams pooled, games where both stars played. Whiskers: 95% margin of error.")


def team_grid():
    s = pd.read_csv(ROOT / "outputs" / f"star_net_ratings_summary_{SEASON}.csv")
    s = s.sort_values("overall_net", ascending=False).reset_index(drop=True)
    vals = s[[f"{b}_net" for b in SITUATIONS]].to_numpy()
    poss = s[[f"{b}_poss" for b in SITUATIONS]].to_numpy()

    fig, ax = plt.subplots(figsize=(9, 10))
    lim = 50
    ax.imshow(np.clip(vals, -lim, lim), cmap=DIVERGING, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
    for i in range(len(s)):
        for j in range(4):
            v = vals[i, j]
            ink = "white" if abs(v) > 30 else TEXT
            small = poss[i, j] < 100
            ax.text(j, i - 0.12, f"{v:+.0f}", ha="center", va="center", color=ink, fontsize=11,
                    fontweight="semibold", alpha=0.55 if small else 1)
            ax.text(j, i + 0.25, f"{poss[i, j]} poss.", ha="center", va="center", color=ink, fontsize=7.5,
                    alpha=0.55 if small else 0.85)
    ax.set_xticks(range(4), [SIT_LABEL[b] for b in SITUATIONS])
    ax.set_yticks(range(len(s)), [f"{t}  ({p})" for t, p in zip(s.team, s.star)])
    ax.xaxis.tick_top()
    ax.tick_params(length=0, labelcolor=TEXT)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_xticks(np.arange(-0.5, 4), minor=True)
    ax.set_yticks(np.arange(-0.5, len(s)), minor=True)
    ax.grid(which="minor", color="white", linewidth=2)
    ax.tick_params(which="minor", length=0)
    ax.set_title("Net rating per 100 possessions in each star situation", pad=62)
    ax.text(0, 1.062, "Teams sorted by overall net rating. Blue = outscored opponents, red = outscored by opponents.\n"
            "Faded = under 100 possessions (very noisy). Most cells have margins of ±20-40.",
            transform=ax.transAxes, color=TEXT_2, fontsize=9.5, va="bottom")
    finish(fig, ax, OUT / "2_team_grid.png")


def dependence_chart():
    r = pd.read_csv(ROOT / "outputs" / f"star_rankings_{SEASON}.csv").sort_values("dependence_shrunk")
    avg = r.dependence_raw.mean()
    y = np.arange(len(r))
    fig, ax = plt.subplots(figsize=(9, 8.5))
    ax.axvline(0, color=TEXT_2, lw=1)
    ax.axvline(avg, color=BLUE, lw=1, ls=(0, (4, 3)))
    ax.errorbar(r.dependence_raw, y, xerr=r.dependence_margin95, fmt="o", color="#9c9c9c",
                ecolor="#c8c8c8", elinewidth=2, capsize=0, markersize=6, zorder=2, label="Raw estimate ± 95% margin")
    ax.scatter(r.dependence_shrunk, y, s=90, color=BLUE, edgecolor="white", linewidth=2, zorder=3,
               label="Adjusted for sample size")
    ax.set_yticks(y, [t + ("*" if c else "") for t, c in zip(r.team, r.close_call_star)])
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, zorder=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Net rating with star ON minus star OFF (per 100 possessions)")
    ax.text(avg + 1, len(r) - 0.4, f"league avg {avg:+.1f}", color=BLUE_DARK, fontsize=9)
    ax.legend(loc="lower right", frameon=False, fontsize=9.5)
    ax.set_title("How much does each team depend on its star?", pad=40)
    ax.text(0, 1.02, "Right = team does much better with its star on the floor. Adjusted values pull noisy\n"
            "estimates toward the league average. * = close call between #1 and #2 player.",
            transform=ax.transAxes, color=TEXT_2, fontsize=10, va="bottom")
    finish(fig, ax, OUT / "3_star_dependence.png")


def win_pct() -> pd.Series:
    g = acc_conference_games()
    g = g[g.tournament_id.isna()]
    rows = [(h, hw) for h, hw in zip(g.home_location, g.home_winner)] + \
           [(a, aw) for a, aw in zip(g.away_location, g.away_winner)]
    w = pd.DataFrame(rows, columns=["team", "won"])
    return w.groupby("team").won.mean()


def scatter_chart():
    r = pd.read_csv(ROOT / "outputs" / f"star_rankings_{SEASON}.csv").set_index("team")
    r["win_pct"] = win_pct()
    corr = r.dependence_shrunk.corr(r.win_pct)
    fig, ax = plt.subplots(figsize=(9, 6.5))
    ax.scatter(r.win_pct * 100, r.dependence_shrunk, s=80, color=BLUE, edgecolor="white", linewidth=2, zorder=3)
    texts = [ax.text(w * 100, d, t, fontsize=9.5, color=TEXT) for t, w, d in zip(r.index, r.win_pct, r.dependence_shrunk)]
    adjust_text(texts, ax=ax, arrowprops=dict(arrowstyle="-", color="#c8c8c8", lw=0.8))
    ax.grid(color=GRID, zorder=0)
    ax.set_xlabel("ACC regular-season win %")
    ax.set_ylabel("Star dependence, adjusted (per 100 poss.)")
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(decimals=0))
    ax.set_title("Star dependence vs. winning", pad=24)
    finish(fig, ax, OUT / "4_dependence_vs_wins.png",
           f"Correlation r = {corr:+.2f} across 18 teams: a weak link that could easily be chance. "
           "Higher = more dependent on the star.")
    return corr


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    league_chart()
    team_grid()
    dependence_chart()
    print(f"dependence vs win% correlation: {scatter_chart():+.2f}")


if __name__ == "__main__":
    main()
