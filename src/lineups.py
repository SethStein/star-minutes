"""Rebuild which 5 players each team has on the floor for every play of a game.

Rules (substitutions can only happen while the clock is stopped):
  * Start with each team's 5 box-score starters.
  * Group plays by their clock time (period + clock). Everything logged at one
    clock time happened during the same moment or stoppage.
  * A play at clock time T is credited to the lineup that was on the floor
    BEFORE any substitutions at T. So the shot/foul that caused the stoppage and
    the free throws that follow it all belong to the lineup at the time of the
    foul (standard practice). New subs take effect from the next clock time.
  * Exception: at the start of a period (20:00 or 5:00) the subs logged at that
    time are applied first, since they happen before the ball is put in play.
"""
import pandas as pd

PERIOD_START = {1: "20:00", 2: "20:00"}  # overtimes start at 5:00


def is_period_start(period: int, clock: str) -> bool:
    return clock == PERIOD_START.get(period, "5:00")


def game_seconds(period: int, clock: str) -> float:
    """Seconds elapsed since tip-off. Halves are 20:00, overtimes 5:00."""
    m, s = clock.split(":")
    left = int(m) * 60 + float(s)
    if period <= 2:
        return (period - 1) * 1200 + (1200 - left)
    return 2400 + (period - 3) * 300 + (300 - left)


def track_game(pbp: pd.DataFrame, box: pd.DataFrame):
    """Return (plays, problems).

    plays: one row per non-substitution play, with the 5 players on the floor
           for each team (columns on_<team_id>, as tuples of athlete ids).
    problems: list of (play_number, message) for impossible substitution rows.
    """
    pbp = pbp.sort_values("game_play_number")
    teams = [int(t) for t in box.team_id.unique()]
    on = {t: set(box[(box.team_id == t) & box.starter].athlete_id.astype(int)) for t in teams}
    names = dict(zip(box.athlete_id.astype(int), box.athlete_display_name))
    problems, rows = [], []

    def apply_sub(r):
        t, pid = int(r.team_id), int(r.athlete_id_1)
        if "subbing out" in r.text:
            if pid not in on[t]:
                problems.append((r.game_play_number, f"{names.get(pid, pid)} subbed OUT but was not on floor"))
            on[t].discard(pid)
        else:
            if pid in on[t]:
                problems.append((r.game_play_number, f"{names.get(pid, pid)} subbed IN but was already on floor"))
            on[t].add(pid)

    # walk the game one clock time at a time
    key = pbp.period_number.astype(str) + "|" + pbp.clock_display_value
    group_id = (key != key.shift()).cumsum()
    for _, grp in pbp.groupby(group_id, sort=False):
        period, clock = int(grp.period_number.iloc[0]), grp.clock_display_value.iloc[0]
        subs = grp[grp.type_text == "Substitution"]
        if is_period_start(period, clock):
            for _, r in subs.iterrows():
                apply_sub(r)
        lineup = {t: tuple(sorted(on[t])) for t in teams}  # credited to this clock time's plays
        for _, r in grp[grp.type_text != "Substitution"].iterrows():
            row = r.to_dict()
            for t in teams:
                row[f"on_{t}"] = lineup[t]
                row[f"n_{t}"] = len(lineup[t])
            rows.append(row)
        if not is_period_start(period, clock):
            for _, r in subs.iterrows():
                apply_sub(r)

    plays = pd.DataFrame(rows)
    plays["t"] = [game_seconds(p, c) for p, c in zip(plays.period_number, plays.clock_display_value)]
    return plays, problems
