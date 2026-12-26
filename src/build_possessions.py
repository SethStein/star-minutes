"""Step 3: rebuild lineups for every 2025-26 ACC game and build a possession table.

For each ACC conference game (regular season + ACC Tournament):
  1. Rebuild the 5 players on the floor for every play (src/lineups.py).
  2. Mark plays where a team does not have exactly 5 as "lineup unknown".
  3. Split the game into possessions using the dataset's possession labels.
     - Points go to the lineup on the floor when they were scored.
     - A possession is credited to the lineup on the floor when it ended.
  4. For every possession, record whether each team's top player (and #2,
     from src/top_players.py) was on the floor, and whether he played in the
     game at all (resting vs. out for the game).

Checks run along the way (written to outputs/lineup_quality_2026.csv):
  - plays with a team not at exactly 5 players
  - impossible substitution rows
  - tracked minutes vs. box-score minutes (catches a "wrong 5" that still counts 5)
  - possessions vs. the box-score estimate FGA - OREB + TO + 0.44*FTA
  - play-by-play points vs. final score

Usage: python src/build_possessions.py
Writes data/processed/acc_possessions_2026.csv  (one row per possession)
       outputs/lineup_quality_2026.csv          (one row per game)
"""
from pathlib import Path

import pandas as pd

from fetch_game import SEASON, acc_conference_games, cached
from lineups import track_game

ROOT = Path(__file__).resolve().parents[1]
MINUTES_TOLERANCE = 2.0  # box minutes are rounded; flag a player off by more than this


def load_stars() -> dict:
    """team_id -> {1: athlete_id of top player, 2: athlete_id of #2}"""
    top = pd.read_csv(ROOT / "outputs" / f"acc_top_players_{SEASON}.csv")
    box = pd.read_parquet(cached("box"), columns=["team_location", "team_id"]).drop_duplicates()
    team_id = dict(zip(box.team_location, box.team_id.astype(int)))
    stars = {}
    for _, r in top.iterrows():
        stars.setdefault(team_id[r.team_location], {})[int(r.team_rank)] = int(r.athlete_id)
    return stars


def minutes_check(plays: pd.DataFrame, box: pd.DataFrame, teams: list) -> tuple[int, float]:
    """Players whose tracked minutes differ from box minutes by more than the tolerance."""
    ordered = plays.sort_values("game_play_number")
    dur = ordered.t.shift(-1).fillna(ordered.t.max()) - ordered.t  # seconds until the next play
    secs = {}
    for t in teams:
        for d, lineup in zip(dur, ordered[f"on_{t}"]):
            for pid in lineup:
                secs[pid] = secs.get(pid, 0) + d
    played = box[box.minutes.fillna(0) > 0]
    diff = [abs(secs.get(int(a), 0) / 60 - m) for a, m in zip(played.athlete_id, played.minutes)]
    return sum(d > MINUTES_TOLERANCE for d in diff), round(max(diff), 1)


def build_game(gid, info, pbp, box, stars):
    teams = [int(info.home_id), int(info.away_id)]
    plays, problems = track_game(pbp, box)
    for t in teams:
        plays[f"ok_{t}"] = plays[f"n_{t}"] == 5
    plays["lineup_known"] = plays[[f"ok_{t}" for t in teams]].all(axis=1)

    played = set(box.loc[box.minutes.fillna(0) > 0, "athlete_id"].astype(int))
    poss = plays.dropna(subset=["possession_number", "offense_team_id"])
    rows = []
    for num, p in poss.groupby("possession_number"):
        off = int(p.offense_team_id.iloc[0])
        deff = teams[1] if off == teams[0] else teams[0]
        end = p.loc[p.game_play_number.idxmax()]  # lineup credited = lineup when possession ended
        scored = p[p.scoring_play == True]  # noqa: E712
        row = {
            "game_id": gid, "possession_number": int(num),
            "is_acc_tournament": pd.notna(info.tournament_id),
            "period": int(end.period_number), "end_clock": end.clock_display_value,
            "offense_team_id": off, "defense_team_id": deff,
            "points": int(scored.score_value.sum()),
            "lineup_known": bool(end.lineup_known),
            # points scored while lineup was unknown (excluded later along with the possession)
            "points_unknown_lineup": int(scored.loc[~scored.lineup_known, "score_value"].sum()),
        }
        for side, team in [("off", off), ("def", deff)]:
            for rank in (1, 2):
                pid = stars.get(team, {}).get(rank)
                row[f"{side}_star{rank}_id"] = pid
                row[f"{side}_star{rank}_played_game"] = pid in played
                row[f"{side}_star{rank}_on"] = pid in end[f"on_{team}"]
        rows.append(row)

    # ---- per-game quality checks ----
    bad_mins, max_min_diff = minutes_check(plays, box, teams)
    poss_df = pd.DataFrame(rows)
    q = {"game_id": gid, "home": info.home_location, "away": info.away_location,
         "is_acc_tournament": pd.notna(info.tournament_id),
         "plays": len(plays), "plays_lineup_unknown": int((~plays.lineup_known).sum()),
         "sub_problems": len(problems),
         "players_minutes_off_gt2": bad_mins, "max_minutes_diff": max_min_diff}
    for side, t in [("home", teams[0]), ("away", teams[1])]:
        tp = poss_df[poss_df.offense_team_id == t]
        tb = pbp[pbp.team_id == t]
        est = (int((tb.is_field_goal == True).sum()) - int((tb.is_offensive_rebound == True).sum())  # noqa: E712
               + int((tb.is_turnover == True).sum()) + 0.44 * int((tb.is_free_throw == True).sum()))  # noqa: E712
        q[f"{side}_possessions"] = len(tp)
        q[f"{side}_possessions_estimate"] = round(est, 1)
        q[f"{side}_points_pbp"] = int(tp.points.sum())
        q[f"{side}_points_final"] = int(getattr(info, f"{side}_score"))
    return poss_df, q


def main():
    games = acc_conference_games()
    ids = games.game_id.astype(int).tolist()
    pbp = pd.read_parquet(cached("pbp"), filters=[("game_id", "in", ids)])
    box = pd.read_parquet(cached("box"), filters=[("game_id", "in", ids)])
    stars = load_stars()
    print(f"{len(ids)} ACC games ({games.tournament_id.isna().sum()} regular season, "
          f"{games.tournament_id.notna().sum()} ACC Tournament)")

    all_poss, quality = [], []
    for info in games.itertuples():
        gid = int(info.game_id)
        poss, q = build_game(gid, info, pbp[pbp.game_id == gid], box[box.game_id == gid], stars)
        all_poss.append(poss)
        quality.append(q)

    poss = pd.concat(all_poss, ignore_index=True)
    q = pd.DataFrame(quality).sort_values("game_id")
    poss.to_csv(ROOT / "data" / "processed" / f"acc_possessions_{SEASON}.csv", index=False)
    q.to_csv(ROOT / "outputs" / f"lineup_quality_{SEASON}.csv", index=False)

    # ---- summary ----
    print(f"\npossessions: {len(poss)}  (lineup unknown: {(~poss.lineup_known).sum()}, "
          f"{(~poss.lineup_known).mean():.2%})")
    print(f"games with every lineup known: {(q.plays_lineup_unknown == 0).sum()} of {len(q)}")
    print(f"games with a player's minutes off by > {MINUTES_TOLERANCE:g}: {(q.players_minutes_off_gt2 > 0).sum()}")
    est_diff = pd.concat([q.home_possessions - q.home_possessions_estimate,
                          q.away_possessions - q.away_possessions_estimate])
    print(f"possessions vs box estimate: mean diff {est_diff.mean():+.2f}, max |diff| {est_diff.abs().max():.1f}")
    pts_off = pd.concat([q.home_points_pbp - q.home_points_final, q.away_points_pbp - q.away_points_final])
    print(f"team-games where play-by-play points != final score: {(pts_off != 0).sum()} of {len(pts_off)}")
    flagged = q[(q.plays_lineup_unknown > 0) | (q.sub_problems > 0) | (q.players_minutes_off_gt2 > 0)]
    print("\nflagged games:")
    print(flagged[["game_id", "away", "home", "plays_lineup_unknown", "sub_problems",
                   "players_minutes_off_gt2", "max_minutes_diff"]].to_string(index=False))


if __name__ == "__main__":
    main()
