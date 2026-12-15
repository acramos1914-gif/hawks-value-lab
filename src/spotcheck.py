"""Spot-check: our pulled numbers vs. independent public sources.

* Stats: nba_api (stats.nba.com) 2025-26 per-game numbers vs. the
  Basketball-Reference mirror (sumitrodatta/bball-reference-datasets).
  2025-26 is complete, so the two should agree almost exactly.
* Salaries: our salary source vs. a second community copy of the 2026-27
  contracts table (willhatz/willhatzinfovizfinal).

Writes data/clean/spotcheck.csv and prints a pass/fail line per player.
"""
import pandas as pd

from . import config as C
from .clean import _season, norm

PLAYERS = ["Jalen Johnson", "Dyson Daniels", "Onyeka Okongwu", "Nickeil Alexander-Walker",
           "Nikola Jokić", "Shai Gilgeous-Alexander", "Deni Avdija", "Neemias Queta"]
TOL = {"PPG": 0.15, "MPG": 0.25, "TS%": 0.006, "salary": 1}


def _money(s):
    return pd.to_numeric(s.astype(str).str.replace(r"[$,]", "", regex=True), errors="coerce")


def run():
    ours = _season("2025")
    ours["key"] = ours["PLAYER_NAME"].map(norm)
    ours["PPG"] = ours["PTS_TOT"] / ours["GP"]
    ours["MPG"] = ours["MIN_TOT"] / ours["GP"]

    b = pd.read_csv(C.RAW / "bref_per_game.csv")
    b = b[b["season"] == 2026].sort_values("g", ascending=False).drop_duplicates("player_id")
    b["key"] = b["player"].map(norm)
    b["TS"] = b["pts_per_game"] / (2 * (b["fga_per_game"] + 0.44 * b["fta_per_game"]))

    sal = pd.read_csv(C.CLEAN / "players.csv")[["key", "SALARY"]].dropna()
    x = pd.read_csv(C.RAW / "salaries_crosscheck.csv")
    x = x[x["Player"].notna() & (x["Player"] != "Player")]
    x["key"] = x["Player"].map(norm)
    x["SAL_X"] = _money(x["2026-27"])
    x = x.drop_duplicates("key")

    rows = []
    for name in PLAYERS:
        k = norm(name)
        o, r = ours[ours["key"] == k], b[b["key"] == k]
        s, sx = sal[sal["key"] == k], x[x["key"] == k]
        row = {"player": name}
        if len(o) and len(r):
            o, r = o.iloc[0], r.iloc[0]
            row.update({"PPG_nba_api": round(o.PPG, 1), "PPG_bref": r.pts_per_game,
                        "MPG_nba_api": round(o.MPG, 1), "MPG_bref": r.mp_per_game,
                        "TS_nba_api": o.TS_PCT, "TS_bref": round(r.TS, 3)})
        if len(s) and len(sx):
            row.update({"salary_source": int(s.iloc[0].SALARY), "salary_crosscheck": int(sx.iloc[0].SAL_X)})
        ok = (abs(row.get("PPG_nba_api", 0) - row.get("PPG_bref", 99)) <= TOL["PPG"]
              and abs(row.get("MPG_nba_api", 0) - row.get("MPG_bref", 99)) <= TOL["MPG"]
              and abs(row.get("TS_nba_api", 0) - row.get("TS_bref", 99)) <= TOL["TS%"]
              and abs(row.get("salary_source", 0) - row.get("salary_crosscheck", 9)) <= TOL["salary"])
        row["match"] = ok
        rows.append(row)
        print(f"  {'OK  ' if ok else 'DIFF'} {name}: PPG {row.get('PPG_nba_api')} vs {row.get('PPG_bref')}, "
              f"MPG {row.get('MPG_nba_api')} vs {row.get('MPG_bref')}, TS {row.get('TS_nba_api')} vs {row.get('TS_bref')}, "
              f"salary {row.get('salary_source')} vs {row.get('salary_crosscheck')}")
    out = pd.DataFrame(rows)
    out.to_csv(C.CLEAN / "spotcheck.csv", index=False)
    return out


if __name__ == "__main__":
    run()
