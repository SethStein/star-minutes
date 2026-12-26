"""Step 1: pull ONE 2025-26 ACC conference game (play-by-play + box score).

Source: ESPN data republished by the SportsDataverse project (the hoopR /
sportsdataverse packages) as season files on GitHub. We use this because
CBBpy scrapes espn.com directly, and ESPN's bot filter returns empty pages to
CBBpy's built-in browser IDs.

Usage:
    python src/fetch_game.py                    # default: Clemson @ Syracuse, 2025-12-31
    python src/fetch_game.py --game-id 401820653

Writes data/raw/game_<id>_{info,box,pbp}.csv
"""
import argparse
from pathlib import Path

import pandas as pd
import requests

SEASON = 2026  # season is named by its later year: 2025-26 -> 2026
ACC_CONF_ID = 2  # ESPN's conference id for the ACC
ROOT = Path(__file__).resolve().parents[1]
RAW, CACHE = ROOT / "data" / "raw", ROOT / "data" / "cache"
BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
FILES = {
    "schedule": f"espn_mens_college_basketball_schedules/mbb_schedule_{SEASON}.parquet",
    "pbp": f"espn_mens_college_basketball_pbp/play_by_play_{SEASON}.parquet",
    "box": f"espn_mens_college_basketball_player_boxscores/player_box_{SEASON}.parquet",
}
DEFAULT_GAME = 401820640  # Clemson @ Syracuse, Syracuse's ACC opener


def cached(key: str) -> Path:
    """Download a season file once into data/cache/ and reuse it afterwards."""
    path = CACHE / Path(FILES[key]).name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        print(f"downloading {path.name} ...")
        with requests.get(BASE + FILES[key], stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
    return path


def acc_conference_games() -> pd.DataFrame:
    s = pd.read_parquet(cached("schedule"))
    mask = (
        (s.home_conference_id == ACC_CONF_ID)
        & (s.away_conference_id == ACC_CONF_ID)
        & s.conference_competition.astype(bool)
        & s.status_type_completed.astype(bool)
    )
    return s[mask]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game-id", type=int, default=DEFAULT_GAME)
    gid = ap.parse_args().game_id

    acc = acc_conference_games()
    print(f"{len(acc)} completed ACC conference games in {SEASON - 1}-{str(SEASON)[2:]}")
    info = acc[acc.game_id == gid]
    if info.empty:
        raise SystemExit(f"game {gid} is not a completed ACC conference game")
    # drop nested/JSON columns that don't fit in a CSV
    info = info.drop(columns=[c for c in info.columns if info[c].map(lambda v: isinstance(v, (list, dict))).any() or c == "game_json"])

    pbp = pd.read_parquet(cached("pbp"), filters=[("game_id", "==", gid)]).sort_values("game_play_number")
    box = pd.read_parquet(cached("box"), filters=[("game_id", "==", gid)])

    RAW.mkdir(parents=True, exist_ok=True)
    for name, df in [("info", info), ("box", box), ("pbp", pbp)]:
        out = RAW / f"game_{gid}_{name}.csv"
        df.to_csv(out, index=False)
        print(f"saved {out.relative_to(ROOT)}  ({len(df)} rows)")
    r = info.iloc[0]
    print(f"{r.away_location} {r.away_score} @ {r.home_location} {r.home_score}  ({r.date[:10]})")


if __name__ == "__main__":
    main()
