# star-minutes
How ACC teams perform when their top player sits vs. the opponent's star.

## Setup
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Data source
ESPN play-by-play, player box scores and schedules for the 2025-26 season, as published by
[SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data). The full-season files
(~100 MB) are downloaded on first run into `data/cache/` (git-ignored).

## Running the pipeline
Run from the repository root, in this order:

| # | Command | What it does | Writes |
|---|---|---|---|
| 1 | `python src/fetch_game.py` | Downloads the season files; saves one game (default 401820640) | `data/raw/game_<id>_{info,box,pbp}.csv` |
| 2 | `python src/check_lineups.py` | Tracks the 5 players on the floor for that one game and checks it | `outputs/game_<id>_substitutions.csv`, `outputs/game_<id>_lineup_check.csv` |
| 3 | `python src/top_players.py` | Points created per game for every ACC player; #1 and #2 per team | `data/processed/acc_player_points_created_2026.csv`, `outputs/acc_top_players_2026.csv` |
| 4 | `python src/build_possessions.py` | Lineups for every ACC game, one row per possession, data checks | `data/processed/acc_possessions_2026.csv`, `outputs/lineup_quality_2026.csv` |
| 5 | `python src/net_ratings.py` | Net rating per 100 possessions in the four star on/off situations | `outputs/star_net_ratings_2026.csv`, `outputs/star_net_ratings_summary_2026.csv`, `outputs/star_out_for_game_2026.csv` |
| 6 | `python src/rankings.py` | Resilience, punish and dependence metrics with shrinkage | `outputs/star_rankings_2026.csv` |
| 7 | `python src/charts.py` | Charts | `outputs/charts/*.png` |

Options for step 5:
- `--use-2nd-player TEAM [TEAM ...]`: use the #2 player as the star for those teams
- `--regular-season-only`: drop ACC Tournament games

Output files from these options get a matching suffix (`_2nd_player_...`, `_regular_season`).

## Definitions used in the code
- **Games:** all 176 2025-26 ACC conference games (162 regular season + 14 ACC Tournament).
- **Points created** (`top_players.py`): points + the point value (2 or 3) of each made basket the
  player assisted. Full season, all games; player must have played at least half his team's games.
- **Lineups** (`lineups.py`): start from box-score starters, apply substitution rows in order. Plays
  at a given clock time use the lineup before that clock time's substitutions. A team without
  exactly 5 players is marked lineup-unknown and excluded.
- **Possessions** (`build_possessions.py`): dataset's possession labels. Points are credited to the
  lineup on the floor when scored; a possession to the lineup on the floor when it ended.
- **Situations** (`net_ratings.py`): `both_on`, `advantage` (our star on, theirs off), `exposed`
  (our star off, theirs on), `both_off`. Main tables use games where both stars played.
- **Net rating:** 100 × (points per offensive possession − points allowed per defensive
  possession). `margin_95` = 1.96 × standard error.
- **Rankings** (`rankings.py`): `resilience` = exposed − both_on; `punish` = advantage − both_on;
  `dependence` = (both_on + advantage) − (exposed + both_off). Shrinkage is empirical Bayes
  toward the league mean; `weight` is the share of the team's own estimate kept.

## Layout
```
src/             code
data/raw/        single-game raw CSVs
data/processed/  derived tables
data/cache/      season source files (git-ignored)
outputs/         result tables
outputs/charts/  chart images
```
