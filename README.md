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
