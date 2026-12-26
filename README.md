# Star Minutes

How ACC teams perform when their top player sits vs. the opponent's star.

Specifically: how 2025-26 ACC men's basketball teams perform (net rating per 100 possessions)
when their top player is off the floor while the opponent's top player is on,
and vice versa.

## Setup
```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
```

## Layout
- `src/fetch_game.py` – pulls one ACC conference game (play-by-play + box score) into `data/raw/`
- `src/check_lineups.py` – tracks the 5 players on the floor per team and validates it
- `src/top_players.py` – picks each ACC team's top player by Points Created per game
- `src/lineups.py` – rebuilds the 5 players on the floor for every play of a game
- `src/build_possessions.py` – runs that on every ACC game and builds the possession table
- `src/net_ratings.py` – net rating per 100 possessions in the four star on/off situations
- `src/rankings.py` – ranks teams on resilience / punish / star dependence, adjusted for sample size
- `src/charts.py` – presentation charts in `outputs/charts/`
- `data/raw/` – per-game raw CSVs (committed)
- `data/cache/` – full-season source files, ~100 MB, re-downloaded on demand (git-ignored)
- `data/processed/` – cleaned/derived tables (later steps)
- `outputs/` – results and checks

## Data source
ESPN play-by-play and box scores, as republished by
[SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data) (the data behind
the `hoopR` / `sportsdataverse` packages). CBBpy was tried first, but it scrapes espn.com
directly and ESPN's bot filter returns empty pages to it.

## Step 1 result (Clemson 64 @ Syracuse 61, 2025-12-31, game 401820640)
- 116 substitution rows out of 417 plays
- Starting from box-score starters and applying subs in order: exactly 5 players per team on
  all 301 non-substitution plays, 0 inconsistent sub rows
- Minutes from tracked lineups match box-score minutes within 0.9 min for every player

## Step 2: defining the "top player"
**Points Created per game** = (points + points from baskets the player assisted) / games played.
- Assist credit is exact: each assist counts the 2 or 3 points of the shot it set up, read from
  the play-by-play (D-I average for reference: 52% twos / 48% threes = 2.48 pts per assist).
- Full 2025-26 season, all games; player must have played in at least half his team's games.
- Assisted baskets give full credit to both scorer and passer.

Results: `outputs/acc_top_players_2026.csv` (#1 and #2 per team). Close calls (gap < 2 PC/g):
Clemson, Pittsburgh, Virginia, so the #2 player is kept to test whether results depend on the choice.

## Step 3: lineups and possessions for every ACC game
`data/processed/acc_possessions_2026.csv`: one row per possession (23,859) across all 176 ACC
games (162 regular season + 14 ACC Tournament; the ACC played an 18-game schedule in 2025-26).
Each row has the offense/defense team, points scored, and whether each team's #1 and #2
player was on the floor and whether he played in that game at all.

Rules:
- Subs only happen with the clock stopped, so plays at a given clock time are credited to the
  lineup before that stoppage's subs (free throws go to the lineup at the time of the foul).
- Points go to the lineup on the floor when scored; a possession goes to the lineup when it ended.
- If a team doesn't have exactly 5 players, the lineup is marked unknown and excluded
  (11 possessions, 0.05%; mostly the scrambled final 36 s of Florida State @ Notre Dame).

Checks (`outputs/lineup_quality_2026.csv`): every player's tracked minutes within 2 of the box
score in every game; play-by-play points match the final score in all 352 team-games;
possession counts within 0.5 on average of the box-score estimate.

## Step 4: net ratings in the four star situations
Net rating = points scored per 100 of our possessions minus points allowed per 100 of theirs.
Main analysis uses games where both stars played (so "off" means resting); `± margin` is an
approximate 95% margin of error. Possessions with unknown lineups are excluded.

League-wide (all 18 teams pooled):

| Situation | Net per 100 | ± margin | Possessions |
|---|---|---|---|
| Both stars ON | 0.0 | 2.8 | 13,744 |
| Our star ON / theirs OFF | **+6.9** | 6.1 | 2,973 |
| Our star OFF / theirs ON | **-6.9** | 6.1 | 2,925 |
| Both stars OFF | 0.0 | 9.3 | 1,248 |

(The pooled boxes mirror each other by construction: each "advantage" possession for one team
is an "exposed" possession for its opponent.)

Having the star edge is worth about 7 points per 100 possessions. By team, most boxes are too
small to separate from luck; the clearest results are Boston College (-38.1 ± 31.6) and
Syracuse (-28.6 ± 24.4) when exposed, and Duke (+44.9 ± 24.2) with the advantage.

Files: `outputs/star_net_ratings_summary_2026.csv` (one row per team),
`outputs/star_net_ratings_2026.csv` (every team x situation with ratings and possessions),
`outputs/star_out_for_game_2026.csv` (games where a team's star didn't play).

## Step 5: robustness checks and rankings
**Checks** (`python src/net_ratings.py --use-2nd-player Clemson Pittsburgh Virginia` and
`--regular-season-only`):
- League-wide star edge: +6.9 (base), +4.1 using the #2 player for the three close-call teams,
  +8.0 regular season only (margins about ±6). The effect is consistently positive but modest.
- For Clemson, Pittsburgh and Virginia, team-level results change a lot with the star choice
  (e.g. Pittsburgh's advantage net goes from +5.4 to -25.0), so they're marked * in the rankings.
- Dropping the ACC Tournament moves team numbers only a few points, well within their margins.

**Rankings** (`outputs/star_rankings_2026.csv`), each measured against the team's own
both-stars-on net rating and shrunk toward the league average based on sample size:
- *Resilience* (exposed minus both-on): least resilient are Stanford, Syracuse and Boston College;
  most resilient are Notre Dame, Georgia Tech and Louisville.
- *Star dependence* (star on minus off): most dependent are Stanford, Syracuse and Wake Forest;
  least are Notre Dame, Georgia Tech and Louisville.
- *Punish* (advantage minus both-on): no real team-to-team differences detected, so no ranking.

Even the clearest team results are only about 25-35% signal by the shrinkage weights; treat team
rankings as suggestive and the league-wide effect as the main finding.

## Step 6: charts
![League-wide star edge](outputs/charts/1_league_star_edge.png)
![Team grid](outputs/charts/2_team_grid.png)
![Star dependence](outputs/charts/3_star_dependence.png)
![Star dependence vs winning](outputs/charts/4_dependence_vs_wins.png)

Context for the headline number: teams average about 9.5 possessions per game in the
"our star off, theirs on" situation, so the ~7 per 100 gap is worth roughly 0.7 points per game.
Lineups in that situation also have slightly fewer of the other starters on the floor
(2.4 of 4 for us vs. 2.6 for them), so part of the gap is bench vs. starters, not only the stars.
