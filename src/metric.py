"""Step 3: the production metric, and its benchmark against established metrics.

Box Impact (rate) = Hollinger Game Score per 100 possessions:
    PTS + 0.4 FGM - 0.7 FGA - 0.4 (FTA - FTM) + 0.7 OREB + 0.3 DREB
        + STL + 0.7 AST + 0.7 BLK - 0.4 PF - TOV
Game Score is a box-score impact estimate with efficiency built in: every
missed shot costs points, so a high-volume, low-efficiency scorer does not
score well. We use it per 100 possessions so pace does not inflate it.

Production (volume) = (Box Impact rate - replacement rate)
                      x possessions played per team game / 100
i.e. "box-score points above a replacement-level player, per team game".
Minutes and availability count: a great rate in 12 minutes a night is worth
less than a good rate in 34.

Seasons are blended: 2026-27 minutes count fully, 2025-26 minutes count 0.5x.
"""
import json

import numpy as np
import pandas as pd

from . import config as C


def gmsc100(d: pd.DataFrame, p: str = "") -> pd.Series:
    g = lambda c: d[f"{p}{c}_100"]
    return (g("PTS") + 0.4 * g("FGM") - 0.7 * g("FGA") - 0.4 * (g("FTA") - g("FTM"))
            + 0.7 * g("OREB") + 0.3 * g("DREB") + g("STL") + 0.7 * g("AST")
            + 0.7 * g("BLK") - 0.4 * g("PF") - g("TOV"))


def weighted_pctl(x, w, q):
    o = np.argsort(x)
    x, w = np.asarray(x)[o], np.asarray(w)[o]
    cw = np.cumsum(w) / w.sum()
    return float(np.interp(q / 100, cw, x))


def _team_games(tag):
    t = pd.read_csv(C.RAW / "teams_base_2026.csv") if tag == "2026" else None
    return float(t["GP"].mean()) if t is not None else C.PRIOR_SEASON_GAMES


def score(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = df.copy()
    df["RATE_CUR"] = gmsc100(df)
    df["RATE_PRV"] = gmsc100(df, "PRV_")
    w_prv = C.PRIOR_SEASON_WEIGHT
    df["MIN_PRV_W"] = df["PRV_MIN_TOT"].fillna(0) * w_prv
    df["MIN_BLEND"] = df["MIN_TOT"] + df["MIN_PRV_W"]
    df["RATE"] = (df["RATE_CUR"] * df["MIN_TOT"] + df["RATE_PRV"].fillna(0) * df["MIN_PRV_W"]) / df["MIN_BLEND"]

    team_g_cur = _team_games("2026")
    # Minutes per team game, blended the same way (captures role + availability).
    df["MPTG"] = df["MIN_BLEND"] / (team_g_cur + w_prv * C.PRIOR_SEASON_GAMES * df["PRV_MIN_TOT"].notna())

    df["QUALIFIED"] = df["MIN_TOT"] >= C.MIN_CURRENT_MINUTES
    q = df[df["QUALIFIED"]]
    repl = weighted_pctl(q["RATE"], q["MIN_BLEND"], C.REPLACEMENT_PCTL)
    lg_pace = float(df["PACE"].median())
    df["PRODUCTION"] = (df["RATE"] - repl) * df["MPTG"] * lg_pace / 48 / 100
    df["PROD_PCTL"] = np.nan
    df.loc[df["QUALIFIED"], "PROD_PCTL"] = df.loc[df["QUALIFIED"], "PRODUCTION"].rank(pct=True) * 100
    meta = {"replacement_rate": round(repl, 2), "league_pace": round(lg_pace, 1),
            "team_games_2026_27": round(team_g_cur, 1)}
    return df, meta


def _single_season(tag: str, bref_year: int, min_minutes: int) -> pd.DataFrame:
    """Our metric on one season alone, joined to Basketball-Reference VORP/WS/BPM."""
    from .clean import _season, norm
    s = _season(tag)
    s["RATE"] = gmsc100(s)
    s = s[s["MIN_TOT"] >= min_minutes].copy()
    repl = weighted_pctl(s["RATE"], s["MIN_TOT"], C.REPLACEMENT_PCTL)
    games = _team_games(tag)
    s["PRODUCTION"] = (s["RATE"] - repl) * (s["MIN_TOT"] / games) * s["PACE"].median() / 48 / 100
    s["key"] = s["PLAYER_NAME"].map(norm)

    b = pd.read_csv(C.RAW / "bref_advanced.csv")
    b = b[b["season"] == bref_year]
    # Traded players have one row per team plus a combined row (2TM/3TM); keep combined.
    b = b.sort_values("g", ascending=False).drop_duplicates("player_id")
    b["key"] = b["player"].map(norm)
    b = b.drop_duplicates("key")
    return s.merge(b[["key", "vorp", "ws", "bpm", "ws_48", "mp"]], on="key", how="inner")


def benchmark() -> dict:
    out = {}
    for tag, year, mins in (("2025", 2026, 500), ("2026", 2027, 250)):
        m = _single_season(tag, year, mins)
        out[f"{year - 1}-{str(year)[2:]}"] = {
            "n_players": int(len(m)),
            "min_minutes": mins,
            "production_vs_vorp": round(m["PRODUCTION"].corr(m["vorp"]), 3),
            "production_vs_win_shares": round(m["PRODUCTION"].corr(m["ws"]), 3),
            "rate_vs_bpm": round(m["RATE"].corr(m["bpm"]), 3),
            "rate_vs_ws48": round(m["RATE"].corr(m["ws_48"]), 3),
            "production_vs_vorp_spearman": round(m["PRODUCTION"].rank().corr(m["vorp"].rank()), 3),
        }
        if tag == "2025":
            m[["PLAYER_NAME", "PRODUCTION", "RATE", "vorp", "ws", "bpm"]].to_csv(
                C.CLEAN / "benchmark_2025_26.csv", index=False)
    (C.CLEAN / "benchmark.json").write_text(json.dumps(out, indent=2))
    return out


def run():
    df = pd.read_csv(C.CLEAN / "players.csv")
    df, meta = score(df)
    df.to_csv(C.CLEAN / "players_scored.csv", index=False)
    bm = benchmark()
    print(f"  replacement rate {meta['replacement_rate']}; qualified {int(df['QUALIFIED'].sum())}")
    for season, r in bm.items():
        print(f"  {season}: r(prod, VORP)={r['production_vs_vorp']}  r(prod, WS)={r['production_vs_win_shares']}"
              f"  r(rate, BPM)={r['rate_vs_bpm']}  n={r['n_players']}")
    return df, meta, bm


if __name__ == "__main__":
    run()
