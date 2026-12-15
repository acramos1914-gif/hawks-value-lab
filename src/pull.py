"""Step 1: pull raw data into data/raw/.

stats.nba.com (via nba_api) for player + team stats, and community-maintained
CSVs from GitHub for salaries and benchmark metrics. Every file pulled is
listed with its source and timestamp in data/raw/MANIFEST.json.

Raw files are cached: re-running skips anything already on disk unless
--refresh is passed.
"""
import json
import time
from datetime import datetime, timezone

import pandas as pd
import requests
from nba_api.stats.endpoints import (
    commonteamroster,
    leaguedashplayerstats,
    leaguedashptdefend,
    leaguedashptteamdefend,
    leaguedashteamstats,
)

from . import config as C

HAWKS_TEAM_ID = 1610612737
_manifest = {}


def _save(df: pd.DataFrame, name: str, source: str):
    path = C.RAW / f"{name}.csv"
    df.to_csv(path, index=False)
    _manifest[name] = {
        "file": f"data/raw/{name}.csv",
        "rows": int(len(df)),
        "source": source,
        "pulled_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
    }
    print(f"  saved {name}: {len(df)} rows")


def _need(name: str, refresh: bool) -> bool:
    return refresh or not (C.RAW / f"{name}.csv").exists()


def _nba(fn, name, refresh, **kw):
    if not _need(name, refresh):
        print(f"  cached {name}")
        return
    for attempt in range(4):
        try:
            df = fn(timeout=60, **kw).get_data_frames()[0]
            _save(df, name, f"stats.nba.com via nba_api {fn.__name__} {kw}")
            time.sleep(0.8)  # be polite to stats.nba.com
            return
        except Exception as e:  # network hiccups are common on stats.nba.com
            print(f"  retry {name} ({attempt + 1}): {e}")
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"could not pull {name}")


def _csv(url, name, refresh, filt=None, **read_kw):
    if not _need(name, refresh):
        print(f"  cached {name}")
        return
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    from io import StringIO
    df = pd.read_csv(StringIO(r.text), **read_kw)
    if filt is not None:
        df = filt(df)
    _save(df, name, url)


def run(refresh: bool = False):
    C.RAW.mkdir(parents=True, exist_ok=True)
    mf = C.RAW / "MANIFEST.json"
    if mf.exists():
        _manifest.update(json.loads(mf.read_text()))

    print("Pulling player stats (nba_api)...")
    P = leaguedashplayerstats.LeagueDashPlayerStats
    for season in (C.CURRENT_SEASON, C.PRIOR_SEASON):
        tag = season[:4]
        _nba(P, f"players_base_totals_{tag}", refresh, season=season,
             measure_type_detailed_defense="Base", per_mode_detailed="Totals")
        _nba(P, f"players_base_per100_{tag}", refresh, season=season,
             measure_type_detailed_defense="Base", per_mode_detailed="Per100Possessions")
        _nba(P, f"players_advanced_{tag}", refresh, season=season,
             measure_type_detailed_defense="Advanced", per_mode_detailed="PerGame")
    _nba(leaguedashptdefend.LeagueDashPtDefend, "players_rimdef_2026", refresh,
         season=C.CURRENT_SEASON, defense_category="Less Than 6Ft")

    print("Pulling team stats (nba_api)...")
    T = leaguedashteamstats.LeagueDashTeamStats
    for measure in ("Base", "Advanced", "Four Factors", "Opponent"):
        _nba(T, f"teams_{measure.lower().replace(' ', '_')}_2026", refresh,
             season=C.CURRENT_SEASON, measure_type_detailed_defense=measure)
    _nba(leaguedashptteamdefend.LeagueDashPtTeamDefend, "teams_rimdef_2026", refresh,
         season=C.CURRENT_SEASON, defense_category="Less Than 6Ft")
    _nba(commonteamroster.CommonTeamRoster, "hawks_roster_2026", refresh,
         team_id=HAWKS_TEAM_ID, season=C.CURRENT_SEASON)

    print("Pulling salaries + benchmarks (community CSVs)...")
    _csv(C.SALARY_SOURCE["url"], "salaries_2026_27", refresh)
    _csv(C.SALARY_CROSSCHECK["url"], "salaries_crosscheck", refresh, header=1)
    seasons = set(C.BREF_SEASON_YEAR.values())
    keep = lambda df: df[df["season"].isin(seasons)]
    _csv(C.BENCHMARK_SOURCE["advanced_url"], "bref_advanced", refresh, filt=keep)
    _csv(C.BENCHMARK_SOURCE["per_game_url"], "bref_per_game", refresh, filt=keep)

    mf.write_text(json.dumps(_manifest, indent=2))


if __name__ == "__main__":
    import sys
    run(refresh="--refresh" in sys.argv)
