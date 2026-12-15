"""Step 4: contract value.

Two views:
  * PROD_PER_M  = production per $1M of 2026-27 cap hit (simple efficiency)
  * SURPLUS     = estimated market value - actual salary

Market value comes from a linear fit of salary on production across
veteran contracts (5+ years of experience, so rookie-scale deals, which are
set by the CBA and not by the market, do not drag the price of production
down). The line is anchored so that a replacement-level player (production
0) is worth a minimum contract -- that is what "replacement level" means --
and the slope is the least-squares price of each unit of production above
it. It is capped at the 35%-of-cap max, since no contract can go higher.

An unconstrained OLS line fits the raw salaries a bit better (it is reported
alongside) but its intercept is ~$11M: it encodes the fact that teams pay
non-producers mid-level money, and using it as "market value" would make
every minimum contract look like a steal.
"""
import json

import numpy as np
import pandas as pd

from . import config as C


def run():
    df = pd.read_csv(C.CLEAN / "players_scored.csv")
    has = df["QUALIFIED"] & df["SALARY"].notna()

    vet = df[has & (df["EXPERIENCE"] >= C.VETERAN_MIN_EXPERIENCE)]
    x = vet["PRODUCTION"].clip(lower=0)
    y = vet["SALARY"]
    max_sal = 0.35 * C.CAP["salary_cap"]
    intercept = C.MARKET_FLOOR
    slope = float((x * (y - intercept)).sum() / (x * x).sum())
    r2_of = lambda pr: 1 - ((y - pr) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    r2 = r2_of(np.clip(intercept + slope * x, intercept, max_sal))
    ols_slope, ols_int = np.polyfit(x, y, 1)
    r2_ols = r2_of(ols_int + ols_slope * x)

    df["MARKET_VALUE"] = np.where(
        has, np.clip(intercept + slope * df["PRODUCTION"].clip(lower=0), C.MARKET_FLOOR, max_sal), np.nan)
    df["SURPLUS"] = df["MARKET_VALUE"] - df["SALARY"]
    df["PROD_PER_M"] = np.where(has, df["PRODUCTION"] / (df["SALARY"] / 1e6), np.nan)
    df["ROOKIE_SCALE_LIKELY"] = df["EXPERIENCE"] < C.VETERAN_MIN_EXPERIENCE
    df["SURPLUS_RANK"] = df["SURPLUS"].rank(ascending=False)

    fit = {"intercept": round(intercept), "slope_per_unit": round(slope), "r2": round(r2, 3),
           "n_veteran_contracts": int(len(vet)), "max_salary": round(max_sal),
           "ols_intercept": round(ols_int), "ols_slope": round(ols_slope), "ols_r2": round(r2_ols, 3)}
    (C.CLEAN / "market_fit.json").write_text(json.dumps(fit, indent=2))
    df.to_csv(C.CLEAN / "players_valued.csv", index=False)
    print(f"  market fit: ${intercept/1e6:.1f}M + ${slope/1e6:.2f}M per production unit "
          f"(R^2={r2:.2f}, n={len(vet)} veteran contracts)")
    return df, fit


if __name__ == "__main__":
    run()
