"""Step 4: net rating per 100 possessions for each ACC team in the four star situations.

From each team's point of view, every possession is labeled by
  our star:   ON / OFF the floor
  their star: ON / OFF the floor
giving four boxes:
  both_on       our star ON,  their star ON
  advantage     our star ON,  their star OFF
  exposed       our star OFF, their star ON
  both_off      our star OFF, their star OFF

Net rating = offensive rating - defensive rating
  offensive rating = 100 * points scored  / our possessions
  defensive rating = 100 * points allowed / their possessions

Margin of error (+/-, about 95%): basketball possessions are noisy (0, 1, 2, 3 or
more points), so a small box can swing a lot by luck. We use the spread of points
per possession to compute 1.96 standard errors of the net rating.

Main table: only games in which BOTH teams' stars played ("star off" = resting).
Separate table: games where a team's own star did not play at all.
Possessions with an unknown lineup are excluded. Includes the ACC Tournament.

Usage: python src/net_ratings.py [--star-rank 2]   (2 = use each team's #2 player instead)
Writes outputs/star_net_ratings_2026.csv          (long: one row per team x box)
       outputs/star_net_ratings_summary_2026.csv  (wide: one row per team)
       outputs/star_out_for_game_2026.csv         (games where our star didn't play)
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from fetch_game import SEASON

ROOT = Path(__file__).resolve().parents[1]
BOXES = ["both_on", "advantage", "exposed", "both_off"]
BOX_LABEL = {"both_on": "both stars ON", "advantage": "ours ON / theirs OFF",
             "exposed": "ours OFF / theirs ON", "both_off": "both stars OFF"}


def team_view(poss: pd.DataFrame, rank: int) -> pd.DataFrame:
    """Two rows per possession: one for the offense (points for), one for the defense (points against)."""
    s = f"star{rank}"
    off = pd.DataFrame({
        "game_id": poss.game_id, "team_id": poss.offense_team_id, "side": "offense",
        "points": poss.points,
        "our_on": poss[f"off_{s}_on"], "their_on": poss[f"def_{s}_on"],
        "our_played": poss[f"off_{s}_played_game"], "their_played": poss[f"def_{s}_played_game"],
    })
    deff = pd.DataFrame({
        "game_id": poss.game_id, "team_id": poss.defense_team_id, "side": "defense",
        "points": poss.points,
        "our_on": poss[f"def_{s}_on"], "their_on": poss[f"off_{s}_on"],
        "our_played": poss[f"def_{s}_played_game"], "their_played": poss[f"off_{s}_played_game"],
    })
    v = pd.concat([off, deff], ignore_index=True)
    v["box"] = np.select(
        [v.our_on & v.their_on, v.our_on & ~v.their_on, ~v.our_on & v.their_on],
        ["both_on", "advantage", "exposed"], "both_off")
    return v


def rate(group: pd.DataFrame) -> pd.Series:
    o = group[group.side == "offense"].points
    d = group[group.side == "defense"].points
    n_o, n_d = len(o), len(d)
    ortg = 100 * o.mean() if n_o else np.nan
    drtg = 100 * d.mean() if n_d else np.nan
    # standard error of a difference of two means, scaled to per-100
    se = 100 * np.sqrt((o.var(ddof=1) / n_o if n_o > 1 else np.nan) + (d.var(ddof=1) / n_d if n_d > 1 else np.nan))
    return pd.Series({"off_poss": n_o, "def_poss": n_d, "pts_for": int(o.sum()), "pts_against": int(d.sum()),
                      "ortg": round(ortg, 1), "drtg": round(drtg, 1), "net": round(ortg - drtg, 1),
                      "margin_95": round(1.96 * se, 1)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--star-rank", type=int, default=1, choices=[1, 2])
    rank = ap.parse_args().star_rank
    suffix = "" if rank == 1 else "_using_2nd_player"

    poss = pd.read_csv(ROOT / "data" / "processed" / f"acc_possessions_{SEASON}.csv")
    poss = poss[poss.lineup_known]
    top = pd.read_csv(ROOT / "outputs" / f"acc_top_players_{SEASON}.csv")
    top = top[top.team_rank == rank]
    box = pd.read_parquet(ROOT / "data" / "cache" / f"player_box_{SEASON}.parquet",
                          columns=["team_location", "team_id"]).dropna().drop_duplicates()
    team_id = dict(zip(box.team_location, box.team_id.astype(int)))
    names = {team_id[t]: (t, p) for t, p in zip(top.team_location, top.athlete_display_name)}

    v = team_view(poss, rank)
    v["team"] = v.team_id.map(lambda t: names[t][0])
    v["star"] = v.team_id.map(lambda t: names[t][1])

    # ---- main analysis: both stars played the game ----
    main_v = v[v.our_played & v.their_played]
    long = main_v.groupby(["team", "star", "box"]).apply(rate, include_groups=False).reset_index()
    overall = main_v.groupby(["team", "star"]).apply(rate, include_groups=False).reset_index().assign(box="all")
    long = pd.concat([long, overall], ignore_index=True)
    long["box"] = pd.Categorical(long.box, BOXES + ["all"], ordered=True)
    long = long.sort_values(["team", "box"])
    long["share_of_poss"] = (long.off_poss + long.def_poss) / long.team.map(
        overall.set_index("team").eval("off_poss + def_poss"))
    long["share_of_poss"] = long.share_of_poss.round(3)
    long.to_csv(ROOT / "outputs" / f"star_net_ratings_{SEASON}{suffix}.csv", index=False)

    wide = long[long.box != "all"].pivot(index=["team", "star"], columns="box",
                                         values=["net", "margin_95", "off_poss"])
    summ = pd.DataFrame(index=wide.index)
    for b in BOXES:
        summ[f"{b}_net"] = wide[("net", b)]
        summ[f"{b}_pm"] = wide[("margin_95", b)]
        summ[f"{b}_poss"] = wide[("off_poss", b)].astype(int)
    summ["overall_net"] = overall.set_index(["team", "star"]).net
    # swing: how much better the team does when it has the star edge than when the opponent does
    summ["swing_adv_minus_exposed"] = (summ.advantage_net - summ.exposed_net).round(1)
    summ = summ.reset_index().sort_values("exposed_net")
    summ.to_csv(ROOT / "outputs" / f"star_net_ratings_summary_{SEASON}{suffix}.csv", index=False)

    # ---- our star out for the whole game (opponent's star played) ----
    out_v = v[~v.our_played & v.their_played]
    if len(out_v):
        out = out_v.groupby(["team", "star"]).apply(rate, include_groups=False).reset_index()
        out["games"] = out_v.groupby(["team", "star"]).game_id.nunique().values
        out.to_csv(ROOT / "outputs" / f"star_out_for_game_{SEASON}{suffix}.csv", index=False)

    # ---- print ----
    label = "#1 (top player)" if rank == 1 else "#2 player"
    print(f"Star = each team's {label}. Games where both stars played. Net per 100 poss "
          f"(± ~95% margin) [our possessions].\n")
    pd.set_option("display.width", 250)
    show = pd.DataFrame({"team": summ.team, "star": summ.star})
    for b in BOXES:
        show[BOX_LABEL[b]] = [f"{n:+6.1f} ±{m:4.1f} [{p}]" for n, m, p in
                              zip(summ[f"{b}_net"], summ[f"{b}_pm"], summ[f"{b}_poss"])]
    show["overall"] = summ.overall_net.map(lambda x: f"{x:+.1f}")
    print(show.to_string(index=False))
    print("\nsorted by 'ours OFF / theirs ON' (worst first)")
    if len(out_v):
        print(f"\nOur star OUT for the whole game:")
        print(out[["team", "star", "games", "off_poss", "net", "margin_95"]].to_string(index=False))


if __name__ == "__main__":
    main()
