"""Every tunable number and every external source lives here, in one place.

Changing a threshold or weight should never require touching pipeline code.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
DOCS = ROOT / "docs"

# --- Seasons ---------------------------------------------------------------
CURRENT_SEASON = "2026-27"
PRIOR_SEASON = "2025-26"
# The Basketball-Reference mirror labels seasons by their ending year.
BREF_SEASON_YEAR = {"2026-27": 2027, "2025-26": 2026}

# --- Sources (recorded in README / METHODOLOGY and on the page) ------------
SALARY_SOURCE = {
    "name": "ruhickson/nba-sponsorships (data/nba_players_2026_27.csv)",
    "repo": "https://github.com/ruhickson/nba-sponsorships",
    "url": "https://raw.githubusercontent.com/ruhickson/nba-sponsorships/main/data/nba_players_2026_27.csv",
    "license": "MIT",
    "snapshot": "2026-11-25",
    "note": "Community-maintained roster + salary snapshot. Salaries compiled by the "
            "dataset author from Basketball-Reference's contracts table (ESPN fallback). "
            "We download the CSV; we do not scrape any salary site ourselves.",
}
# A second, independent community copy of the same season's contracts table,
# used only to cross-check salaries in the spot-check step.
SALARY_CROSSCHECK = {
    "name": "willhatz/willhatzinfovizfinal (data/salaries.csv)",
    "url": "https://raw.githubusercontent.com/willhatz/willhatzinfovizfinal/main/data/salaries.csv",
}
BENCHMARK_SOURCE = {
    "name": "sumitrodatta/bball-reference-datasets (Data/Advanced.csv, Player Per Game.csv)",
    "repo": "https://github.com/sumitrodatta/bball-reference-datasets",
    "advanced_url": "https://raw.githubusercontent.com/sumitrodatta/bball-reference-datasets/master/Data/Advanced.csv",
    "per_game_url": "https://raw.githubusercontent.com/sumitrodatta/bball-reference-datasets/master/Data/Player%20Per%20Game.csv",
    "note": "Community CSV mirror of Basketball-Reference season tables (VORP, WS, BPM). "
            "Benchmarking and spot-checks only.",
}

# 2026-27 league cap figures. Source: NBA Communications, "NBA sets Salary Cap for
# 2026-27 season at $164.961 million" (pr.nba.com/2026-27-salary-cap/). Second
# apron as reported by Bleacher Report (2026 free-agency cap explainer).
CAP = {
    "salary_cap": 164_961_000,
    "minimum_team_salary": 148_465_000,
    "tax_line": 200_428_000,
    "first_apron": 209_015_000,
    "second_apron": 221_686_000,
    "source": "https://pr.nba.com/2026-27-salary-cap/",
    "second_apron_source": "https://bleacherreport.com/articles/25448479-2026-27-nba-salary-cap-1st-and-2nd-aprons-luxury-tax-levels-revealed-fa",
}
# Rough veteran-minimum floor used to keep "market value" from going below
# what any rostered player can be paid.
MARKET_FLOOR = 2_300_000

# --- Sample filters ---------------------------------------------------------
MIN_CURRENT_MINUTES = 250   # 2026-27 minutes so far (~10 min/game over the ~25 team games played)
PRIOR_SEASON_WEIGHT = 0.5   # how much a 2025-26 minute counts vs a 2026-27 minute
PRIOR_SEASON_GAMES = 82

# Replacement level: the minutes-weighted percentile of the Box Impact rate
# that we treat as "freely available" production.
REPLACEMENT_PCTL = 20

# Players with this many seasons of experience or more are treated as
# veteran-market contracts and used to fit the salary ~ production curve.
# Rookie-scale deals (years 1-4) are excluded from the fit, not from results.
VETERAN_MIN_EXPERIENCE = 5

# --- Hawks fit --------------------------------------------------------------
HAWKS = "ATL"
TOP_N_TEAMS = 8          # "contender" comparison group, by net rating
N_GAPS = 3               # how many team gaps to target
TARGET_POOL_MIN_PROD_PCTL = 40  # targets must be at least a rotation-level producer
# Realism filters for the trade-target list (AC's call; defaults are placeholders):
# franchise-level players are not realistically available, and rookie-scale
# surplus is a CBA artifact that teams price in draft picks, not salary.
TARGET_EXCLUDE_TOP_PRODUCERS = 25
TARGET_INCLUDE_ROOKIE_SCALE = False
N_TARGETS = 10
N_SURPLUS = 15

# Hawks players never offered in salary-matching combos. This is a basketball
# judgment call that belongs to AC; the default is a placeholder, not advice.
HAWKS_UNTOUCHABLE = ["Jalen Johnson", "Dyson Daniels", "Onyeka Okongwu"]

# Simplified trade salary rule (2023 CBA, team over the cap, below first apron
# after the trade): incoming salary <= 125% of outgoing + $250K. This is a note,
# not a CBA engine: it ignores the small-salary 200% band, apron hard caps,
# aggregation limits, trade restrictions on recent signees, and exceptions.
MATCH_PCT = 1.25
MATCH_CUSHION = 250_000
MAX_OUTGOING_PLAYERS = 3

# Basketball-Reference / ESPN team codes -> nba_api codes.
TEAM_CODE_FIX = {
    "GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA",
    "WSH": "WAS", "PHO": "PHX", "BRK": "BKN", "CHO": "CHA",
}
