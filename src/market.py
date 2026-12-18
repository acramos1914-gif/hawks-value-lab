"""Step 6: market watch -- free agents, buyout watch, positional needs, trade ideas.

Builds on players_final.csv (production, market value, fit) and adds:
  * contract years from a second community copy of the 2026-27 contracts table
  * positions from the Basketball-Reference mirror
  * every team's own gaps (so a trade idea can say what the partner gets)

Outputs (data/clean/): contracts.csv, free_agents_2027.csv, buyout_watch.csv,
positional_needs.csv, trade_ideas.csv, market_summary.json
"""
import itertools
import json

import numpy as np
import pandas as pd

from . import config as C
from .clean import norm
from .hawks_fit import METRICS, gaps, team_profile

POS_GROUP = {"PG": "Guards", "SG": "Guards", "SF": "Wings", "PF": "Forwards", "C": "Centers"}
YEARS = ["2027-28", "2028-29", "2029-30", "2030-31", "2031-32"]


def _money(s):
    return pd.to_numeric(s.astype(str).str.replace(r"[$,]", "", regex=True), errors="coerce")


def contracts() -> pd.DataFrame:
    x = pd.read_csv(C.RAW / "salaries_crosscheck.csv")
    x = x[x["Player"].notna() & (x["Player"] != "Player")].copy()
    x["key"] = x["Player"].map(norm)
    cur = _money(x["2026-27"])
    fut = pd.DataFrame({y: _money(x[y]) for y in YEARS})
    guar = _money(x["Guaranteed"])
    out = pd.DataFrame({"key": x["key"]})
    out["SAL_2027_28"] = fut["2027-28"]
    out["YEARS_AFTER"] = fut.notna().sum(axis=1)
    out["FUTURE_TOTAL"] = fut.sum(axis=1)
    out["FUTURE_GUAR"] = (guar - cur).clip(lower=0)
    # Guaranteed money below the listed total = player/team options or non-guaranteed years.
    out["FUTURE_NOT_GUAR"] = (out["FUTURE_TOTAL"] - out["FUTURE_GUAR"]).clip(lower=0)
    out["EXPIRING"] = out["YEARS_AFTER"] == 0
    out["NEXT_YEAR_UNCERTAIN"] = (~out["EXPIRING"]) & (out["FUTURE_NOT_GUAR"] >= out["SAL_2027_28"] - 1)
    return out.drop_duplicates("key")


def positions() -> pd.DataFrame:
    b = pd.read_csv(C.RAW / "bref_per_game.csv")
    b = b.sort_values(["season", "g"], ascending=False).drop_duplicates("player_id")
    b["key"] = b["player"].map(norm)
    b["POS5"] = b["pos"].str.split("-").str[0]
    return b[["key", "POS5"]].drop_duplicates("key")


def enrich() -> pd.DataFrame:
    df = pd.read_csv(C.CLEAN / "players_final.csv")
    df = df.merge(contracts(), on="key", how="left").merge(positions(), on="key", how="left").copy()
    df["POS_GROUP"] = df["POS5"].map(POS_GROUP)
    df["MPG"] = df["MIN_TOT"] / df["GP"]
    df["PRV_MPG"] = df["PRV_MIN_TOT"] / df["PRV_GP"]
    meta = json.loads((C.CLEAN / "benchmark.json").read_text())  # noqa: F841 (kept for parity)
    # Prior-season production on its own (for buyout watch: was he useful last year?)
    from .metric import weighted_pctl
    prv = df[df["PRV_MIN_TOT"] >= 500]
    repl = weighted_pctl(prv["RATE_PRV"], prv["PRV_MIN_TOT"], C.REPLACEMENT_PCTL)
    df["PRV_PRODUCTION"] = (df["RATE_PRV"] - repl) * (df["PRV_MIN_TOT"] / C.PRIOR_SEASON_GAMES) * df["PACE"].median() / 48 / 100
    return df


def team_payrolls(df) -> pd.Series:
    unm = pd.read_csv(C.CLEAN / "unmatched_salaries.csv")
    a = df[df["SALARY"].notna()][["TEAM", "SALARY"]]
    b = unm.rename(columns={"SAL_TEAM": "TEAM"})[["TEAM", "SALARY"]]
    return pd.concat([a, b]).groupby("TEAM")["SALARY"].sum()


# ---------------------------------------------------------------- free agents
def free_agents(df) -> pd.DataFrame:
    q = df["QUALIFIED"] & df["SALARY"].notna() & df["EXPIRING"].fillna(False).astype(bool)
    fa = df[q & (df["TEAM"] != C.HAWKS)].copy()
    fa["STATUS"] = np.where(fa["EXPERIENCE"] <= 4, "Likely restricted (rookie deal)", "Unrestricted")
    fa = fa.sort_values("MARKET_VALUE", ascending=False)
    keep = ["PLAYER_NAME", "TEAM", "AGE", "POS5", "SALARY", "PRODUCTION", "PROD_PCTL", "MARKET_VALUE",
            "SURPLUS", "STATUS", "FIT"]
    return fa[keep]


# ---------------------------------------------------------------- buyout watch
def buyout_watch(df, t) -> pd.DataFrame:
    """Veterans who fit the usual buyout profile. A profile match, not a prediction."""
    sellers = set(t.nsmallest(10, "W_PCT" if "W_PCT" in t else "NET_RATING")["TEAM"]) \
        if "W_PCT" in t else set(t.nsmallest(10, "NET_RATING")["TEAM"])
    short = df["EXPIRING"].fillna(False).astype(bool) | df["NEXT_YEAR_UNCERTAIN"].fillna(False).astype(bool)
    b = df[df["TEAM"].isin(sellers) & df["SALARY"].notna() & short
           & (df["AGE"] >= 28) & (df["PRV_PRODUCTION"] > 0)].copy()
    # Role has shrunk: minutes down 25%+ from last season.
    b = b[b["MPG"] < 0.75 * b["PRV_MPG"]]
    b["MIN_CHANGE"] = b["MPG"] - b["PRV_MPG"]
    return b.sort_values("PRV_PRODUCTION", ascending=False)[
        ["PLAYER_NAME", "TEAM", "AGE", "POS5", "SALARY", "MPG", "PRV_MPG", "PRV_PRODUCTION", "PRODUCTION", "FIT"]]


# ---------------------------------------------------------------- positional needs
def positional(df, t) -> pd.DataFrame:
    top = set(t.nlargest(C.TOP_N_TEAMS, "NET_RATING")["TEAM"])
    d = df[df["QUALIFIED"] & df["POS_GROUP"].notna()]
    by = d.groupby(["TEAM", "POS_GROUP"])["PRODUCTION"].sum().unstack(fill_value=0)
    out = pd.DataFrame({"hawks": by.loc[C.HAWKS], "top8_avg": by.loc[list(top)].mean(),
                        "league_avg": by.mean()})
    out["gap_vs_top8"] = out["hawks"] - out["top8_avg"]
    out["hawks_rank"] = by.rank(ascending=False).loc[C.HAWKS].astype(int)
    order = ["Guards", "Wings", "Forwards", "Centers"]
    out = out.reindex([o for o in order if o in out.index])
    # Who the Hawks get it from at each spot.
    h = d[d["TEAM"] == C.HAWKS].sort_values("PRODUCTION", ascending=False)
    out["hawks_players"] = [", ".join(f"{n.split()[-1]} {p:.1f}" for n, p in
                                      zip(h[h.POS_GROUP == g]["PLAYER_NAME"], h[h.POS_GROUP == g]["PRODUCTION"]))
                            for g in out.index]
    return out.reset_index().rename(columns={"index": "group", "POS_GROUP": "group"})


# ---------------------------------------------------------------- trade ideas
def _team_fit(df, team_gaps: dict) -> pd.DataFrame:
    """Each player's fit for each team: mean percentile on that team's top-3 gap stats."""
    res = {}
    for team, ks in team_gaps.items():
        cols = [f"P_{c}" for k in ks for c in METRICS[k][2]]
        res[team] = df[cols].mean(axis=1)
    return pd.DataFrame(res, index=df.index)


def trade_ideas(df, t, payroll) -> pd.DataFrame:
    # Every team's three biggest gaps vs. the top 8, same method as the Hawks'.
    team_gaps = {}
    for team in t["TEAM"]:
        tt = t.copy()
        tt["TEAM_ORIG"] = tt["TEAM"]
        g = _gaps_for(t, team)
        team_gaps[team] = g.head(C.N_GAPS)["metric"].tolist()
    tf = _team_fit(df, team_gaps)

    q = df["QUALIFIED"] & df["SALARY"].notna()
    # Outgoing salary comes from Hawks veterans; young players and recent picks
    # are kept out of the generator (a team would ask for them, but that's a
    # negotiation, not a salary-matching question).
    hawks = df[(df["TEAM"] == C.HAWKS) & df["SALARY"].notna()
               & ~df["PLAYER_NAME"].isin(C.HAWKS_UNTOUCHABLE)
               & (df["EXPERIENCE"] >= C.VETERAN_MIN_EXPERIENCE)].copy()
    # Hawks outgoing candidates: anyone not untouchable. Prefer negative surplus / expiring.
    prod_rank = df.loc[q, "PRODUCTION"].rank(ascending=False)
    rank_of = lambda i: prod_rank.get(i, 999)
    contenders = set(t.nlargest(C.TOP_N_TEAMS, "NET_RATING")["TEAM"])
    # Position groups where the Hawks trail the top 8 (from positional()).
    pos = positional(df, t)
    need_groups = pos.loc[pos["gap_vs_top8"] < -1, "group"].tolist()
    cands = df[q & (df["TEAM"] != C.HAWKS) & ~df["TEAM"].isin(contenders)
               & (df["SURPLUS"] > -3e6) & (df["SALARY"] >= 5e6)
               & ((df["FIT"] >= 50) | (df["POS_GROUP"].isin(need_groups) & (df["FIT"] >= 35)))
               & ~df["ROOKIE_SCALE_LIKELY"].astype(bool)].copy()
    cands = cands[[rank_of(i) > C.TARGET_EXCLUDE_TOP_PRODUCERS for i in cands.index]]
    cands = cands.sort_values("TARGET_SCORE", ascending=False).head(40)

    hp = payroll.get(C.HAWKS, 0)
    rows = []
    for c in cands.itertuples():
        opts = []
        for n in range(1, C.MAX_OUTGOING_PLAYERS + 1):
            for combo in itertools.combinations(hawks.itertuples(), n):
                out = sum(p.SALARY for p in combo)
                inc = c.SALARY
                ok_atl = inc <= C.MATCH_PCT * out + C.MATCH_CUSHION
                partner_pay = payroll.get(c.TEAM, 0)
                partner_room = partner_pay - inc + out <= C.CAP["salary_cap"]
                ok_partner = partner_room or out <= C.MATCH_PCT * inc + C.MATCH_CUSHION
                under_apron = hp - out + inc <= C.CAP["first_apron"]
                if not (ok_atl and ok_partner and under_apron):
                    continue
                prod_out = sum(0 if pd.isna(p.PRODUCTION) else max(p.PRODUCTION, 0) for p in combo)
                fut_out = sum(0 if pd.isna(p.FUTURE_GUAR) else p.FUTURE_GUAR for p in combo)
                fits = [tf.loc[p.Index, c.TEAM] for p in combo]
                partner_fit = float(np.nanmax(fits)) if not all(pd.isna(fits)) else 0.0
                filler = combo[int(np.nanargmax(fits))] if partner_fit > 0 else None
                fut_in = 0 if pd.isna(c.FUTURE_GUAR) else c.FUTURE_GUAR
                # The partner has to get something: future money cleared, or a
                # player who fills one of its own top gaps.
                # If neither, the partner would want a draft pick -- kept, but flagged.
                needs_pick = fut_in - fut_out <= 1e6 and partner_fit < 55
                # Prefer: works for both sides, then production gain for ATL, then fewer players.
                key = (not needs_pick, round(c.PRODUCTION - prod_out, 1), fut_in - fut_out + partner_fit * 1e5, -n)
                fill_gap = ""
                if filler is not None:
                    fill_gap = max(team_gaps[c.TEAM], key=lambda k: np.nanmean(
                        [df.at[filler.Index, f"P_{col}"] for col in METRICS[k][2]]))
                opts.append((key, combo, out, prod_out, fut_out, partner_fit,
                             filler.PLAYER_NAME if filler is not None else "", METRICS[fill_gap][3] if fill_gap else ""))
        # Keep each target's three best packages; the final pick spreads them out.
        for rank, (key, combo, out, prod_out, fut_out, pfit, fill_player, fill_gap) in enumerate(
                sorted(opts, key=lambda o: o[0], reverse=True)[:3]):
          needs_pick = not key[0]
          fut_in = 0 if pd.isna(c.FUTURE_GUAR) else c.FUTURE_GUAR
          rows.append({"option_rank": rank,
            "target": c.PLAYER_NAME, "partner": c.TEAM, "target_salary": c.SALARY,
            "target_prod": c.PRODUCTION, "target_fit": c.FIT, "target_surplus": c.SURPLUS,
            "target_expiring": bool(c.EXPIRING) if not pd.isna(c.EXPIRING) else None,
            "target_future_guar": fut_in,
            "outgoing": " + ".join(p.PLAYER_NAME for p in combo), "outgoing_salary": out,
            "outgoing_prod": prod_out, "outgoing_future_guar": fut_out,
            "net_prod_atl": c.PRODUCTION - prod_out,
            "partner_saves_future": fut_in - fut_out,
            "partner_fit_of_outgoing": pfit,
            "partner_fill_player": fill_player, "partner_fill_gap": fill_gap,
            "partner_gaps": ", ".join(METRICS[k][3] for k in team_gaps[c.TEAM]),
            "partner_net_rank": int(t["NET_RATING"].rank(ascending=False)[t.TEAM == c.TEAM].iloc[0]),
            "atl_payroll_after": hp - out + c.SALARY,
            "needs_pick": needs_pick,
            "target_pos": c.POS_GROUP,
        })
    ideas = pd.DataFrame(rows)
    if ideas.empty:
        return ideas
    ideas = ideas[ideas["net_prod_atl"] >= 1.0]
    # Order targets by their best package, then walk each target's options.
    best = ideas.sort_values(["needs_pick", "net_prod_atl"], ascending=[True, False]).drop_duplicates("target")
    # Keep variety: no Hawks player appears in more than two ideas.
    used, keep = {}, []
    for tgt in best["target"]:
        for i, r in ideas[ideas["target"] == tgt].sort_values("option_rank").iterrows():
            names = r["outgoing"].split(" + ")
            if not any(used.get(n, 0) >= 2 for n in names):
                break
        else:
            continue
        keep.append(i)
        for n in names:
            used[n] = used.get(n, 0) + 1
        if len(keep) == 5:
            break
    return ideas.loc[keep]


def _gaps_for(t, team):
    """gaps() for any team (same math as the Hawks' version)."""
    top = t.nlargest(C.TOP_N_TEAMS, "NET_RATING")
    row = t[t["TEAM"] == team].iloc[0]
    rows = []
    for k, (label, hib, _, why) in METRICS.items():
        sd = t[k].std()
        sign = 1 if hib else -1
        rows.append({"metric": k, "z": sign * (row[k] - top[k].mean()) / sd})
    return pd.DataFrame(rows).sort_values("z")


def run():
    df = enrich()
    t = team_profile()
    t["W_PCT"] = t["W"] / (t["W"] + t["L"])
    payroll = team_payrolls(df)
    df.to_csv(C.CLEAN / "players_market.csv", index=False)

    fa = free_agents(df)
    bo = buyout_watch(df, t)
    pos = positional(df, t)
    ideas = trade_ideas(df, t, payroll)
    fa.to_csv(C.CLEAN / "free_agents_2027.csv", index=False)
    bo.to_csv(C.CLEAN / "buyout_watch.csv", index=False)
    pos.to_csv(C.CLEAN / "positional_needs.csv", index=False)
    ideas.to_csv(C.CLEAN / "trade_ideas.csv", index=False)

    h = df[(df["TEAM"] == C.HAWKS) & df["SALARY"].notna()]
    summ = {
        "hawks_2027_28_committed": float(h["SAL_2027_28"].fillna(0).sum()),
        "hawks_expiring": h[h["EXPIRING"].fillna(False).astype(bool)].sort_values("SALARY", ascending=False)[
            ["PLAYER_NAME", "SALARY"]].values.tolist(),
        "hawks_payroll": float(payroll.get(C.HAWKS, 0)),
        "sellers": t.nsmallest(10, "W_PCT")["TEAM"].tolist(),
        "n_expiring_rated": int((df["QUALIFIED"] & df["EXPIRING"].fillna(False).astype(bool)).sum()),
    }
    (C.CLEAN / "market_summary.json").write_text(json.dumps(summ, indent=2))
    print(f"  free agents: {len(fa)} rated expiring; buyout watch: {len(bo)}; trade ideas: {len(ideas)}")
    return df


if __name__ == "__main__":
    run()
