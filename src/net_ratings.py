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

Usage: python src/net_ratings.py
       python src/net_ratings.py --use-2nd-player Clemson Pittsburgh Virginia   (robustness check)
       python src/net_ratings.py --regular-season-only                           (robustness check)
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


def team_view(poss: pd.DataFrame, rank_of: dict | None = None) -> pd.DataFrame:
    """Two rows per possession: one for the offense (points for), one for the defense (points against).

    rank_of: team_id -> 1 or 2, which player counts as that team's star (default 1 for every team).
    """
    rank_of = rank_of or {}
    off_r = poss.offense_team_id.map(lambda t: rank_of.get(t, 1))
    def_r = poss.defense_team_id.map(lambda t: rank_of.get(t, 1))

    def pick(side, ranks, field):
        return np.where(ranks == 2, poss[f"{side}_star2_{field}"], poss[f"{side}_star1_{field}"]).astype(bool)

    off_on, off_pl = pick("off", off_r, "on"), pick("off", off_r, "played_game")
    def_on, def_pl = pick("def", def_r, "on"), pick("def", def_r, "played_game")
    off = pd.DataFrame({
        "game_id": poss.game_id, "team_id": poss.offense_team_id, "side": "offense", "points": poss.points,
        "our_on": off_on, "their_on": def_on, "our_played": off_pl, "their_played": def_pl,
    })
    deff = pd.DataFrame({
        "game_id": poss.game_id, "team_id": poss.defense_team_id, "side": "defense", "points": poss.points,
        "our_on": def_on, "their_on": off_on, "our_played": def_pl, "their_played": off_pl,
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
    ap.add_argument("--use-2nd-player", nargs="*", default=[], metavar="TEAM",
                    help="teams whose #2 player counts as the star, e.g. Clemson Pittsburgh Virginia")
    ap.add_argument("--regular-season-only", action="store_true", help="drop ACC Tournament games")
    args = ap.parse_args()
    suffix = ""
    if args.use_2nd_player:
        suffix += "_2nd_player_" + "_".join(t.replace(" ", "") for t in args.use_2nd_player)
    if args.regular_season_only:
        suffix += "_regular_season"

    poss = pd.read_csv(ROOT / "data" / "processed" / f"acc_possessions_{SEASON}.csv")
    poss = poss[poss.lineup_known]
    if args.regular_season_only:
        poss = poss[~poss.is_acc_tournament]
    top = pd.read_csv(ROOT / "outputs" / f"acc_top_players_{SEASON}.csv")
    box = pd.read_parquet(ROOT / "data" / "cache" / f"player_box_{SEASON}.parquet",
                          columns=["team_location", "team_id"]).dropna().drop_duplicates()
    team_id = dict(zip(box.team_location, box.team_id.astype(int)))
    unknown = set(args.use_2nd_player) - set(team_id)
    if unknown:
        raise SystemExit(f"unknown team(s): {unknown}")
    rank_of = {team_id[t]: 2 for t in args.use_2nd_player}
    top = top[top.team_rank == top.team_location.map(lambda t: rank_of.get(team_id[t], 1))]
    names = {team_id[t]: (t, p) for t, p in zip(top.team_location, top.athlete_display_name)}

    v = team_view(poss, rank_of)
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
    label = "top player" + (f" (#2 player for {', '.join(args.use_2nd_player)})" if args.use_2nd_player else "")
    label += ", regular season only" if args.regular_season_only else ""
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
