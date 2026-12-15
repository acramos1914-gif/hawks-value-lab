"""Step 2: join raw pulls into one tidy player table per season + salaries.

Output: data/clean/players.csv (one row per player, both seasons side by side)
        data/clean/unmatched_salaries.csv (salary rows we could not join, for review)
"""
import re
import unicodedata

import numpy as np
import pandas as pd

from . import config as C

SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b")
# Known spelling differences between ESPN/bball-ref names and stats.nba.com names.
ALIASES = {
    "nicolas claxton": "nic claxton",
    "carlton carrington": "bub carrington",
    "alexandre sarr": "alex sarr",
    "herb jones": "herbert jones",
    "cam johnson": "cameron johnson",
    "ron holland": "ronald holland",
    "gg jackson": "gregory jackson",
    "kenneth lofton": "kenny lofton",
    "jimmy butler iii": "jimmy butler",
}


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    s = s.lower().replace(".", "").replace("'", "").replace("-", " ")
    s = SUFFIX.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)


def _season(tag: str) -> pd.DataFrame:
    tot = pd.read_csv(C.RAW / f"players_base_totals_{tag}.csv")
    p100 = pd.read_csv(C.RAW / f"players_base_per100_{tag}.csv")
    adv = pd.read_csv(C.RAW / f"players_advanced_{tag}.csv")

    keep_tot = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "AGE", "GP", "MIN",
                "PTS", "FG3A", "FG3M"]
    df = tot[keep_tot].rename(columns={"MIN": "MIN_TOT", "PTS": "PTS_TOT",
                                       "FG3A": "FG3A_TOT", "FG3M": "FG3M_TOT"})
    p_cols = ["PTS", "FGM", "FGA", "FG3M", "FG3A", "FTM", "FTA", "OREB", "DREB",
              "REB", "AST", "STL", "BLK", "PF", "TOV"]
    df = df.merge(p100[["PLAYER_ID"] + p_cols].add_suffix("_100")
                  .rename(columns={"PLAYER_ID_100": "PLAYER_ID"}), on="PLAYER_ID")
    a_cols = ["TS_PCT", "EFG_PCT", "USG_PCT", "NET_RATING", "OFF_RATING", "DEF_RATING",
              "AST_PCT", "OREB_PCT", "DREB_PCT", "REB_PCT", "TM_TOV_PCT", "PIE", "PACE"]
    df = df.merge(adv[["PLAYER_ID"] + a_cols], on="PLAYER_ID")
    return df


def run():
    C.CLEAN.mkdir(parents=True, exist_ok=True)
    cur = _season(C.CURRENT_SEASON[:4])
    pri = _season(C.PRIOR_SEASON[:4])

    # Rim defense (current season only): FG% allowed within 6 ft vs. what those
    # shooters normally make. Negative PLUSMINUS = better rim protection.
    rim = pd.read_csv(C.RAW / "players_rimdef_2026.csv").rename(columns={
        "CLOSE_DEF_PERSON_ID": "PLAYER_ID", "FGA_LT_06": "RIM_DFGA",
        "PLUSMINUS": "RIM_DIFF", "LT_06_PCT": "RIM_DFG_PCT"})
    cur = cur.merge(rim[["PLAYER_ID", "RIM_DFGA", "RIM_DFG_PCT", "RIM_DIFF", "GP"]]
                    .rename(columns={"GP": "RIM_GP"}), on="PLAYER_ID", how="left")
    cur["RIM_DFGA_PG"] = cur["RIM_DFGA"] / cur["RIM_GP"]  # endpoint reports season totals

    pri_cols = [c for c in pri.columns if c not in ("PLAYER_NAME",)]
    df = cur.merge(pri[pri_cols].add_prefix("PRV_").rename(
        columns={"PRV_PLAYER_ID": "PLAYER_ID"}), on="PLAYER_ID", how="left")
    df["key"] = df["PLAYER_NAME"].map(norm)
    # Two-season 3P% (3P% is noisy over ~25 games); needs 100+ attempts.
    a3 = df["FG3A_TOT"] + df["PRV_FG3A_TOT"].fillna(0)
    df["FG3_PCT_2YR"] = np.where(a3 >= 100, (df["FG3M_TOT"] + df["PRV_FG3M_TOT"].fillna(0)) / a3, np.nan)

    # --- salaries -----------------------------------------------------------
    sal = pd.read_csv(C.RAW / "salaries_2026_27.csv")
    sal = sal[sal["current_salary_usd"].notna()].copy()
    sal["key"] = sal["player_name"].map(norm)
    sal["SAL_TEAM"] = sal["current_team_abbr"].replace(C.TEAM_CODE_FIX)
    sal = sal.rename(columns={"current_salary_usd": "SALARY",
                              "experience_years": "EXPERIENCE",
                              "position": "POS"})
    sal = sal[["key", "player_name", "SALARY", "EXPERIENCE", "POS", "SAL_TEAM", "age"]]
    dupes = sal["key"].duplicated(keep=False)
    if dupes.any():
        print("  duplicate salary names (kept first):", sal.loc[dupes, "player_name"].tolist())
        sal = sal.drop_duplicates("key")

    df = df.merge(sal, on="key", how="left")
    unmatched = sal[~sal["key"].isin(df["key"])]
    unmatched.to_csv(C.CLEAN / "unmatched_salaries.csv", index=False)

    # Team: nba_api's team is the player's current team. Salary snapshot is from
    # 2026-11-25; if they disagree, a trade happened since, and nba_api wins.
    df["TEAM"] = df["TEAM_ABBREVIATION"]
    df["TEAM_CHANGED_SINCE_SNAPSHOT"] = df["SAL_TEAM"].notna() & (df["SAL_TEAM"] != df["TEAM"])

    df.to_csv(C.CLEAN / "players.csv", index=False)
    n_sal = df["SALARY"].notna().sum()
    print(f"  players: {len(df)} with 2026-27 stats, {n_sal} matched to a salary; "
          f"{len(unmatched)} salary rows unmatched (see data/clean/unmatched_salaries.csv)")
    return df


if __name__ == "__main__":
    run()
