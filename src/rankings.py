"""Step 5: rank ACC teams on three star metrics, adjusted for sample size.

Metrics (games where both stars played; per 100 possessions):
  resilience  = net when EXPOSED (our star off, theirs on)   - net when both stars on
  punish      = net with the ADVANTAGE (our on, theirs off)  - net when both stars on
  dependence  = net with our star ON  - net with our star OFF  (whatever the other star is doing)
Measuring against the team's own "both on" number means a great team isn't ranked
highly just for being great everywhere.

Shrinkage (empirical Bayes):
  Each team's raw number = its true value + luck. We estimate how much teams really
  differ (tau^2 = spread of raw numbers - average luck variance), then blend each team
  toward the league average:
      shrunk = average + weight * (raw - average),   weight = tau^2 / (tau^2 + team's luck variance)
  weight near 1 -> we trust the team's own number; near 0 -> it's mostly noise.

Teams whose star choice was a close call (gap < 2 points created/game) are marked *,
because their results change a lot if the #2 player is used instead.

Usage: python src/rankings.py
Writes outputs/star_rankings_2026.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd

from fetch_game import SEASON
from net_ratings import team_view

ROOT = Path(__file__).resolve().parents[1]
CLOSE_CALL_GAP = 2.0
METRICS = {
    "resilience": (["exposed"], ["both_on"]),
    "punish": (["advantage"], ["both_on"]),
    "dependence": (["both_on", "advantage"], ["exposed", "both_off"]),
}
DESCRIBE = {
    "resilience": "how much worse than usual when exposed (our star OFF, theirs ON); higher = more resilient",
    "punish": "how much better than usual with the advantage (our star ON, theirs OFF); higher = punishes more",
    "dependence": "net with our star ON minus OFF; higher = more dependent on the star",
}


def net_and_var(g: pd.DataFrame):
    """Net rating per 100 and its sampling variance for a set of possessions."""
    o = g[g.side == "offense"].points
    d = g[g.side == "defense"].points
    net = 100 * (o.mean() - d.mean())
    var = 100 ** 2 * (o.var(ddof=1) / len(o) + d.var(ddof=1) / len(d))
    return net, var, len(o)


def shrink(raw: pd.Series, var: pd.Series):
    """Empirical-Bayes shrinkage toward the league average (method of moments)."""
    avg = raw.mean()
    tau2 = max(0.0, raw.var(ddof=1) - var.mean())  # real between-team variance
    weight = tau2 / (tau2 + var)
    return avg + weight * (raw - avg), weight, tau2


def main():
    poss = pd.read_csv(ROOT / "data" / "processed" / f"acc_possessions_{SEASON}.csv")
    poss = poss[poss.lineup_known]
    v = team_view(poss)
    v = v[v.our_played & v.their_played]

    top = pd.read_csv(ROOT / "outputs" / f"acc_top_players_{SEASON}.csv")
    one, two = top[top.team_rank == 1].set_index("team_location"), top[top.team_rank == 2].set_index("team_location")
    gap = one.points_created_pg - two.points_created_pg
    box = pd.read_parquet(ROOT / "data" / "cache" / f"player_box_{SEASON}.parquet",
                          columns=["team_location", "team_id"]).dropna().drop_duplicates()
    team_name = dict(zip(box.team_id.astype(int), box.team_location))
    v["team"] = v.team_id.map(team_name)

    rows = []
    for team, g in v.groupby("team"):
        row = {"team": team, "star": one.loc[team, "athlete_display_name"],
               "close_call_star": bool(gap[team] < CLOSE_CALL_GAP)}
        row["overall_net"], _, _ = net_and_var(g)
        for m, (a_boxes, b_boxes) in METRICS.items():
            na, va, pa = net_and_var(g[g.box.isin(a_boxes)])
            nb, vb, pb = net_and_var(g[g.box.isin(b_boxes)])
            row[f"{m}_raw"], row[f"{m}_var"] = na - nb, va + vb
            row[f"{m}_poss"] = min(pa, pb)  # the smaller side limits reliability
        rows.append(row)
    r = pd.DataFrame(rows).set_index("team")

    summary = []
    for m in METRICS:
        r[f"{m}_shrunk"], r[f"{m}_weight"], tau2 = shrink(r[f"{m}_raw"], r[f"{m}_var"])
        r[f"{m}_margin95"] = 1.96 * np.sqrt(r[f"{m}_var"])
        # no real differences detected -> every team shrinks to the average and a ranking is meaningless
        r[f"{m}_rank"] = r[f"{m}_shrunk"].rank(ascending=False).astype(int) if tau2 > 0 else pd.NA
        summary.append((m, r[f"{m}_raw"].mean(), np.sqrt(tau2), np.sqrt(r[f"{m}_var"].mean()), r[f"{m}_weight"].mean()))

    out = r.reset_index()
    keep = ["team", "star", "close_call_star", "overall_net"]
    for m in METRICS:
        keep += [f"{m}_raw", f"{m}_margin95", f"{m}_poss", f"{m}_weight", f"{m}_shrunk", f"{m}_rank"]
    out[keep].round(3).to_csv(ROOT / "outputs" / f"star_rankings_{SEASON}.csv", index=False)

    # ---- print ----
    print("How much do teams REALLY differ on each metric, vs. how much is luck? (per 100 poss)")
    for m, avg, tau, noise, w in summary:
        print(f"  {m:<11} league avg {avg:+6.1f} | real team-to-team spread ±{tau:4.1f} | "
              f"typical luck ±{noise:4.1f} | avg weight on team's own number {w:.2f}")
    for m in METRICS:
        name = lambda team: team + ("*" if r.loc[team, "close_call_star"] else "")
        print(f"\n{m.upper()}: {DESCRIBE[m]}")
        if r[f"{m}_rank"].isna().all():
            print("  No real team-to-team differences detected: the raw spread is no bigger than luck alone")
            print("  would produce, so every team's adjusted value is the league average and no ranking is shown.")
            print(f"  (raw values range {r[f'{m}_raw'].min():+.1f} to {r[f'{m}_raw'].max():+.1f}, typical margin ±{r[f'{m}_margin95'].mean():.1f})")
            continue
        t = r.sort_values(f"{m}_shrunk", ascending=False)
        print(f"  {'':16} {'raw':>7} {'± margin':>9} {'poss':>5} {'weight':>7} {'adjusted':>9}")
        for label, part in [("top 3", t.head(3)), ("bottom 3", t.tail(3))]:
            print(f"  {label}")
            for team, x in part.iterrows():
                print(f"  {name(team):<16} {x[f'{m}_raw']:+7.1f} {x[f'{m}_margin95']:>9.1f} {x[f'{m}_poss']:>5.0f} "
                      f"{x[f'{m}_weight']:>7.2f} {x[f'{m}_shrunk']:+9.1f}")
    print("\n* = close-call star choice; results for this team change a lot with the #2 player")


if __name__ == "__main__":
    main()
