"""Step 1 check: can we track exactly 5 players per team on the floor all game?

Method
  1. Start each team with its 5 box-score starters.
  2. Walk the play-by-play in order; "subbing out" removes a player, "subbing in" adds one.
  3. ESPN logs all subs for a stoppage as separate rows (outs and ins can be
     split up), so we only judge the lineup on NON-substitution plays: after
     every sub at that stoppage has been applied.
  4. Cross-check: minutes we compute from the tracked lineups vs. box-score minutes.

Usage: python src/check_lineups.py [game_id]
Writes outputs/game_<id>_substitutions.csv and outputs/game_<id>_lineup_check.csv
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "outputs"


def game_seconds(period: int, clock: str) -> float:
    """Seconds elapsed since tip-off. Halves are 20:00, overtimes 5:00."""
    m, s = clock.split(":")
    left = int(m) * 60 + float(s)
    if period <= 2:
        return (period - 1) * 1200 + (1200 - left)
    return 2400 + (period - 3) * 300 + (300 - left)


def track(pbp: pd.DataFrame, box: pd.DataFrame):
    names = dict(zip(box.athlete_id, box.athlete_display_name))
    teams = box.team_id.unique()
    on = {t: set(box[(box.team_id == t) & box.starter].athlete_id) for t in teams}
    problems, states = [], []

    for _, r in pbp.iterrows():
        if r.type_text == "Substitution":
            t, pid = int(r.team_id), int(r.athlete_id_1)
            if "subbing out" in r.text:
                if pid not in on[t]:
                    problems.append((r.game_play_number, f"{names.get(pid)} subbed OUT but was not on floor"))
                on[t].discard(pid)
            else:
                if pid in on[t]:
                    problems.append((r.game_play_number, f"{names.get(pid)} subbed IN but was already on floor"))
                on[t].add(pid)
            continue
        row = {"play": r.game_play_number, "period": r.period_number, "clock": r.clock_display_value,
               "t": game_seconds(r.period_number, r.clock_display_value), "type": r.type_text}
        for t in teams:
            row[f"n_{t}"] = len(on[t])
            row[f"on_{t}"] = sorted(on[t])
        states.append(row)
    return teams, names, pd.DataFrame(states), problems


def main():
    gid = sys.argv[1] if len(sys.argv) > 1 else "401820640"
    pbp = pd.read_csv(RAW / f"game_{gid}_pbp.csv").sort_values("game_play_number")
    box = pd.read_csv(RAW / f"game_{gid}_box.csv")
    team_name = dict(zip(box.team_id, box.team_short_display_name))

    # --- 1. show the substitution rows ---
    subs = pbp[pbp.type_text == "Substitution"][
        ["game_play_number", "period_number", "clock_display_value", "team_id", "athlete_id_1", "text"]]
    OUT.mkdir(exist_ok=True)
    subs.to_csv(OUT / f"game_{gid}_substitutions.csv", index=False)
    print(f"{len(subs)} substitution rows (of {len(pbp)} plays). First 12:")
    print(subs.head(12).to_string(index=False))

    # --- 2. track lineups ---
    teams, names, st, problems = track(pbp, box)
    print("\n=== Lineup check (judged on non-substitution plays) ===")
    for t in teams:
        bad = st[st[f"n_{t}"] != 5]
        print(f"{team_name[t]:>10}: {len(st) - len(bad)}/{len(st)} plays with exactly 5 on floor"
              + ("" if bad.empty else f"  -> counts seen: {sorted(bad[f'n_{t}'].unique())}"))
    print(f"sub-row inconsistencies: {len(problems)}")
    for p in problems[:10]:
        print("   play", p[0], "-", p[1])

    # --- 3. cross-check minutes vs box score ---
    st = st.sort_values("t")
    dur = st.t.shift(-1).fillna(st.t.max()) - st.t  # seconds until next play
    rows = []
    for t in teams:
        secs = {}
        for d, lineup in zip(dur, st[f"on_{t}"]):
            for pid in lineup:
                secs[pid] = secs.get(pid, 0) + d
        for _, b in box[(box.team_id == t) & ~box.did_not_play.fillna(False).astype(bool)].iterrows():
            rows.append({"team": team_name[t], "player": b.athlete_display_name,
                         "box_min": b.minutes, "tracked_min": round(secs.get(b.athlete_id, 0) / 60, 1)})
    mins = pd.DataFrame(rows)
    mins["diff"] = (mins.tracked_min - mins.box_min).round(1)
    print("\n=== Minutes: tracked vs box score (box is rounded to whole minutes) ===")
    print(mins.to_string(index=False))
    print(f"max |diff| = {mins['diff'].abs().max()} min")

    st.drop(columns=[c for c in st.columns if str(c).startswith("on_")]).assign(
        **{f"on_{team_name[t]}": st[f"on_{t}"].map(lambda ids: "; ".join(names[i] for i in ids)) for t in teams}
    ).to_csv(OUT / f"game_{gid}_lineup_check.csv", index=False)


if __name__ == "__main__":
    main()
