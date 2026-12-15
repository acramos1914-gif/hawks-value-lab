"""Step 5: what do the Hawks need, who fills it, and can the salaries match?

1. Team profile: ~13 team stats for all 30 teams (2026-27). For each, the gap
   = (Hawks - top-8 average) / league SD, signed so negative = Hawks worse.
   The N_GAPS most negative, player-fillable gaps become the targets' brief.
2. Fit score: each gap maps to a player stat. A player's fit = the average of
   his league percentiles on the mapped stats.
3. Target score: other-team players with positive surplus and at least
   rotation-level production, ranked by 50% fit + 50% surplus percentile.
4. Salary matching: the cheapest combo of 1-3 Hawks contracts (excluding the
   'untouchable' list in config) that satisfies a simplified 125% + $250K rule.
"""
import itertools
import json

import numpy as np
import pandas as pd

from . import config as C

# metric key -> (label, higher_is_better, player stat columns, why-phrase, player stat label)
METRICS = {
    "DREB_PCT":     ("Defensive rebound %", True, ["DREB_PCT"], "defensive rebounding"),
    "OREB_PCT":     ("Offensive rebound %", True, ["OREB_PCT"], "offensive rebounding"),
    "RIM_FG_ALLOWED": ("Opp. FG% at the rim (<6 ft)", False, ["RIM_SCORE", "BLK_100"], "rim protection"),
    "FG3A_RATE":    ("3-point attempt rate", True, ["FG3A_100"], "3-point volume"),
    "FG3_PCT":      ("3-point %", True, ["FG3_PCT_2YR", "FG3M_100"], "3-point shooting"),
    "TOV_PCT":      ("Turnover %", False, ["TOV_SAFE"], "ball security"),
    "FTA_RATE":     ("Free-throw rate", True, ["FTA_100"], "getting to the line"),
    "EFG_PCT":      ("Effective FG %", True, ["TS_PCT"], "shooting efficiency"),
    "OPP_TOV_PCT":  ("Opp. turnover % forced", True, ["STL_100"], "forcing turnovers"),
    "OPP_FTA_RATE": ("Opp. free-throw rate", False, ["FOUL_SAFE"], "defending without fouling"),
    "OPP_EFG_PCT":  ("Opp. effective FG %", False, ["STOCKS_100"], "defensive playmaking (proxy)"),
    "OPP_FG3A_RATE": ("Opp. 3-point attempt rate", False, ["STL_100"], "perimeter defense (proxy)"),
    "AST_PCT":      ("Assist %", True, ["AST_PCT"], "playmaking"),
}


def team_profile() -> pd.DataFrame:
    r = lambda n: pd.read_csv(C.RAW / f"teams_{n}_2026.csv")
    base, adv, ff, opp, rim = r("base"), r("advanced"), r("four_factors"), r("opponent"), r("rimdef")
    t = base[["TEAM_ID", "TEAM_NAME", "GP", "W", "L"]].copy()
    t["FG3A_RATE"] = base["FG3A"] / base["FGA"]
    t["FG3_PCT"] = base["FG3_PCT"]
    t = t.merge(adv[["TEAM_ID", "NET_RATING", "DREB_PCT", "AST_PCT", "OFF_RATING", "DEF_RATING"]], on="TEAM_ID")
    t = t.merge(ff[["TEAM_ID", "EFG_PCT", "FTA_RATE", "TM_TOV_PCT", "OREB_PCT", "OPP_EFG_PCT",
                    "OPP_FTA_RATE", "OPP_TOV_PCT"]].rename(columns={"TM_TOV_PCT": "TOV_PCT"}), on="TEAM_ID")
    o = opp[["TEAM_ID"]].copy()
    o["OPP_FG3A_RATE"] = opp["OPP_FG3A"] / opp["OPP_FGA"]
    t = t.merge(o, on="TEAM_ID")
    t = t.merge(rim[["TEAM_ID", "TEAM_ABBREVIATION", "LT_06_PCT"]].rename(
        columns={"LT_06_PCT": "RIM_FG_ALLOWED", "TEAM_ABBREVIATION": "TEAM"}), on="TEAM_ID")
    return t


def gaps(t: pd.DataFrame) -> pd.DataFrame:
    top = t.nlargest(C.TOP_N_TEAMS, "NET_RATING")
    atl = t[t["TEAM"] == C.HAWKS].iloc[0]
    rows = []
    for k, (label, hib, _, why) in METRICS.items():
        sd = t[k].std()
        sign = 1 if hib else -1
        rows.append({
            "metric": k, "label": label, "higher_is_better": hib, "why": why,
            "hawks": atl[k], "league_avg": t[k].mean(), "top8_avg": top[k].mean(),
            "hawks_rank": int(t[k].rank(ascending=not hib)[atl.name]),
            "z_vs_league": sign * (atl[k] - t[k].mean()) / sd,
            "z_vs_top8": sign * (atl[k] - top[k].mean()) / sd,
        })
    g = pd.DataFrame(rows).sort_values("z_vs_top8")
    return g


def player_fit_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    q = df["QUALIFIED"]
    # Rim protection only counts for players who actually defend the rim:
    # at least 2.5 contested shots within 6 ft per game.
    vol = df["RIM_DFGA_PG"].fillna(0) >= 2.5
    df["RIM_SCORE"] = np.where(vol, -df["RIM_DIFF"], np.nan)
    df["STOCKS_100"] = df["STL_100"] + df["BLK_100"]
    df["TOV_SAFE"] = -df["TM_TOV_PCT"]
    df["FOUL_SAFE"] = -df["PF_100"]
    cols = sorted({c for v in METRICS.values() for c in v[2]})
    for c in cols:
        df[f"P_{c}"] = np.nan
        df.loc[q, f"P_{c}"] = df.loc[q, c].rank(pct=True) * 100
    # Players with no rim-defense volume (or under 100 career-window 3PA) get the
    # bottom of that scale, not a pass.
    df["P_RIM_SCORE"] = df["P_RIM_SCORE"].where(df["RIM_SCORE"].notna() | ~q, 0)
    df["P_FG3_PCT_2YR"] = df["P_FG3_PCT_2YR"].where(df["FG3_PCT_2YR"].notna() | ~q, 0)
    return df


def ordinal(x) -> str:
    n = int(round(x))
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def _fmt_stat(col, v):
    if col in ("DREB_PCT", "OREB_PCT", "AST_PCT", "TS_PCT"):
        return f"{v * 100:.1f}%"
    if col == "FG3_PCT_2YR":
        return f"{v * 100:.1f}%"
    if col == "RIM_SCORE":
        return f"{-v * 100:+.1f} pts rim FG% vs expected"
    if col == "TOV_SAFE":
        return f"{-v * 100:.1f}% TOV"
    if col == "FOUL_SAFE":
        return f"{-v:.1f} fouls/100"
    return f"{v:.1f}"


STAT_LABEL = {"FG3_PCT_2YR": "3P% over two seasons", "DREB_PCT": "DREB%", "OREB_PCT": "OREB%", "RIM_SCORE": "", "BLK_100": "blk/100",
              "FG3A_100": "3PA/100", "FG3M_100": "3PM/100", "TOV_SAFE": "", "FTA_100": "FTA/100",
              "TS_PCT": "TS%", "STL_100": "stl/100", "FOUL_SAFE": "", "STOCKS_100": "stl+blk/100",
              "AST_PCT": "AST%"}


def salary_match(target_salary, hawks: pd.DataFrame):
    """Cheapest combo of tradable Hawks salaries satisfying incoming <= 125% x outgoing + $250K."""
    pool = hawks[~hawks["PLAYER_NAME"].isin(C.HAWKS_UNTOUCHABLE) & hawks["SALARY"].notna()]
    pool = pool[pool["SALARY"] > 0]
    best = None
    for n in range(1, C.MAX_OUTGOING_PLAYERS + 1):
        for combo in itertools.combinations(pool.itertuples(), n):
            out = sum(p.SALARY for p in combo)
            if target_salary <= C.MATCH_PCT * out + C.MATCH_CUSHION:
                # Prefer fewer players, then least extra outgoing salary.
                key = (n, out)
                if best is None or key < best[0]:
                    best = (key, combo, out)
        if best:
            break
    if not best:
        return None
    _, combo, out = best
    return {"outgoing": [p.PLAYER_NAME for p in combo], "outgoing_salary": out}


def run():
    t = team_profile()
    g = gaps(t)
    t.to_csv(C.CLEAN / "team_profile.csv", index=False)
    g.to_csv(C.CLEAN / "hawks_gaps.csv", index=False)
    chosen = g.head(C.N_GAPS)
    print("  Hawks biggest gaps vs top-8:", ", ".join(f"{r.label} ({r.z_vs_top8:+.2f} SD)" for r in chosen.itertuples()))

    df = player_fit_columns(pd.read_csv(C.CLEAN / "players_valued.csv"))
    fit_cols = []
    for k in chosen["metric"]:
        cols = METRICS[k][2]
        df[f"FIT_{k}"] = df[[f"P_{c}" for c in cols]].mean(axis=1)
        fit_cols.append(f"FIT_{k}")
    df["FIT"] = df[fit_cols].mean(axis=1)

    q = df["QUALIFIED"] & df["SALARY"].notna()
    df["SURPLUS_PCTL"] = np.nan
    df.loc[q, "SURPLUS_PCTL"] = df.loc[q, "SURPLUS"].rank(pct=True) * 100
    df["TARGET_SCORE"] = 0.5 * df["FIT"] + 0.5 * df["SURPLUS_PCTL"]

    df["PROD_RANK"] = df.loc[q, "PRODUCTION"].rank(ascending=False)
    pool = df[q & (df["TEAM"] != C.HAWKS) & (df["SURPLUS"] > 0)
              & (df["PROD_PCTL"] >= C.TARGET_POOL_MIN_PROD_PCTL)
              & (df["PROD_RANK"] > C.TARGET_EXCLUDE_TOP_PRODUCERS)]
    if not C.TARGET_INCLUDE_ROOKIE_SCALE:
        pool = pool[~pool["ROOKIE_SCALE_LIKELY"].astype(bool)]
    targets = pool.nlargest(C.N_TARGETS, "TARGET_SCORE").copy()

    hawks = df[df["TEAM"] == C.HAWKS]
    whys, matches = [], []
    for r in targets.itertuples():
        # The 'why': the player's strongest chosen-gap stat, plus contract surplus.
        best_k = max(chosen["metric"], key=lambda k: getattr(r, f"FIT_{k}"))
        col = METRICS[best_k][2][0]
        val = getattr(r, col)
        pct = getattr(r, f"P_{col}")
        stat = f"{_fmt_stat(col, val)} {STAT_LABEL[col]}".strip()
        whys.append(f"{METRICS[best_k][3].capitalize()}: {stat} ({ordinal(pct)} pctl); "
                    f"producing like a ${r.MARKET_VALUE / 1e6:.0f}M player on ${r.SALARY / 1e6:.1f}M.")
        m = salary_match(r.SALARY, hawks)
        if m is None:
            matches.append("No simple match without core players.")
        else:
            matches.append(f"{' + '.join(m['outgoing'])} (${m['outgoing_salary'] / 1e6:.1f}M out)")
    targets["WHY"] = whys
    targets["SALARY_MATCH"] = matches
    targets.to_csv(C.CLEAN / "hawks_targets.csv", index=False)
    df.to_csv(C.CLEAN / "players_final.csv", index=False)

    payroll = pd.read_csv(C.RAW / "salaries_2026_27.csv")
    # Hawks payroll = everyone nba_api has on ATL with a salary, plus salaried ATL
    # players from the snapshot who have not played yet (no nba_api row).
    on_atl = df[(df["TEAM"] == C.HAWKS) & df["SALARY"].notna()][["PLAYER_NAME", "SALARY"]]
    unm = pd.read_csv(C.CLEAN / "unmatched_salaries.csv")
    unm = unm[unm["SAL_TEAM"] == C.HAWKS][["player_name", "SALARY"]].rename(columns={"player_name": "PLAYER_NAME"})
    hawks_book = pd.concat([on_atl, unm]).sort_values("SALARY", ascending=False)
    hawks_book.to_csv(C.CLEAN / "hawks_contracts.csv", index=False)
    summary = {"hawks_payroll": float(hawks_book["SALARY"].sum()),
               "hawks_record": f"{int(t.loc[t.TEAM == C.HAWKS, 'W'].iloc[0])}-{int(t.loc[t.TEAM == C.HAWKS, 'L'].iloc[0])}",
               "hawks_net_rating": float(t.loc[t.TEAM == C.HAWKS, "NET_RATING"].iloc[0]),
               "hawks_net_rank": int(t["NET_RATING"].rank(ascending=False)[t.TEAM == C.HAWKS].iloc[0]),
               "gaps": chosen["metric"].tolist()}
    (C.CLEAN / "hawks_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"  Hawks payroll ${summary['hawks_payroll'] / 1e6:.1f}M; top target: {targets.iloc[0]['PLAYER_NAME']}")
    return df, g, targets, summary


if __name__ == "__main__":
    run()
