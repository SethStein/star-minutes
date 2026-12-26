"""Step 2: pick each ACC team's "top player" by Points Created per game.

Points Created = points scored + points from baskets the player assisted.
  - Assist credit is EXACT: each assist is worth the 2 or 3 points of the shot
    it set up (read from the play-by-play), not a league-average value.
  - Assisted baskets count for both the scorer and the passer (standard for a
    "points created" stat; fine for ranking players).

Choices:
  1. Full 2025-26 season, all games (not just ACC games).
  2. A player must have played in at least half of his team's games.
  3. Full credit to both scorer and passer (see above).

Usage: python src/top_players.py
Writes data/processed/acc_player_points_created_2026.csv  (every ACC player)
       outputs/acc_top_players_2026.csv                   (#1 and #2 per team)
"""
from pathlib import Path

import pandas as pd

from fetch_game import ACC_CONF_ID, SEASON, cached

ROOT = Path(__file__).resolve().parents[1]
MIN_SHARE_OF_GAMES = 0.5


def acc_team_ids() -> set[int]:
    s = pd.read_parquet(cached("schedule"))
    home = s.loc[s.home_conference_id == ACC_CONF_ID, "home_id"]
    away = s.loc[s.away_conference_id == ACC_CONF_ID, "away_id"]
    return set(home.astype(int)) | set(away.astype(int))


def assist_points_by_player() -> pd.Series:
    """Sum of the point value (2 or 3) of every made basket each player assisted."""
    p = pd.read_parquet(cached("pbp"), columns=["is_field_goal", "is_made_shot", "score_value", "assist_player_id"])
    assisted = p[(p.is_field_goal == True) & (p.is_made_shot == True) & p.assist_player_id.notna()]  # noqa: E712
    avg = assisted.score_value.mean()
    print(f"all D-I assisted baskets: {(assisted.score_value == 2).mean():.0%} twos, "
          f"{(assisted.score_value == 3).mean():.0%} threes, avg {avg:.2f} pts (reference only)")
    pts = assisted.groupby(assisted.assist_player_id.astype(int)).score_value.sum()
    pts.index.name = "athlete_id"
    return pts


def main():
    teams = acc_team_ids()
    box = pd.read_parquet(cached("box"))
    box = box[box.team_id.astype(int).isin(teams) & (box.minutes.fillna(0) > 0)]  # games actually played

    g = (box.groupby(["team_id", "team_location", "athlete_id", "athlete_display_name"])
            .agg(games=("game_id", "nunique"), minutes=("minutes", "sum"),
                 points=("points", "sum"), assists=("assists", "sum"))
            .reset_index())
    g["assist_points"] = g.athlete_id.astype(int).map(assist_points_by_player()).fillna(0).astype(int)
    g["team_games"] = g.team_location.map(box.groupby("team_location").game_id.nunique())
    g["share_of_games"] = (g.games / g.team_games).round(3)
    for col in ["minutes", "points", "assists", "assist_points"]:
        g[f"{col}_pg"] = (g[col] / g.games).round(2)
    g["points_created_pg"] = ((g.points + g.assist_points) / g.games).round(2)
    g["eligible"] = g.share_of_games >= MIN_SHARE_OF_GAMES

    g = g.sort_values(["team_location", "eligible", "points_created_pg"], ascending=[True, False, False])
    g["team_rank"] = pd.NA
    g.loc[g.eligible, "team_rank"] = g[g.eligible].groupby("team_location").cumcount() + 1

    out_all = ROOT / "data" / "processed" / f"acc_player_points_created_{SEASON}.csv"
    g.to_csv(out_all, index=False)

    top = g[g.team_rank.isin([1, 2])]
    cols = ["team_location", "team_rank", "athlete_display_name", "athlete_id", "games", "team_games",
            "minutes_pg", "points_pg", "assists_pg", "assist_points_pg", "points_created_pg"]
    top[cols].to_csv(ROOT / "outputs" / f"acc_top_players_{SEASON}.csv", index=False)

    # summary: star, runner-up, and the gap between them (small gap = star choice is less clear)
    one = top[top.team_rank == 1].set_index("team_location")
    two = top[top.team_rank == 2].set_index("team_location")
    summary = pd.DataFrame({
        "top_player": one.athlete_display_name, "PC/g": one.points_created_pg,
        "#2": two.athlete_display_name, "#2 PC/g": two.points_created_pg,
    })
    summary["gap"] = (summary["PC/g"] - summary["#2 PC/g"]).round(1)
    print(f"\n{len(summary)} ACC teams  (PC/g = points created per game)")
    print(summary.to_string())
    close = summary[summary.gap < 2]
    print(f"\nclose calls (gap < 2 PC/g): {', '.join(close.index)}")
    print(f"saved {out_all.relative_to(ROOT)} and outputs/acc_top_players_{SEASON}.csv")


if __name__ == "__main__":
    main()
