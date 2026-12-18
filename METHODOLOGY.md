# Methodology

Hawks Value Lab asks one question: **which players around the league are producing well above their contract, and which of them fit what the Hawks need?** This page explains how each number is built, how it was checked, and what it can't see.

Everything here uses public data. It uses no team data and makes no claim to know what a front office knows.

## 1. Data

| What | Source | Notes |
|---|---|---|
| Player stats, 2026-27 and 2025-26 | stats.nba.com via [`nba_api`](https://github.com/swar/nba_api) | Totals, per-100-possession box stats, advanced stats (TS%, USG%, rebound/assist %, net rating) |
| Rim defense | stats.nba.com tracking (`LeagueDashPtDefend`, "Less Than 6Ft") | Opponent FG% on shots within 6 ft vs. what those shooters normally make |
| Team profile | stats.nba.com (`LeagueDashTeamStats`: Base, Advanced, Four Factors, Opponent; `LeagueDashPtTeamDefend`) | 2026-27 only, since rosters changed |
| 2026-27 salaries | [ruhickson/nba-sponsorships](https://github.com/ruhickson/nba-sponsorships), `data/nba_players_2026_27.csv` (MIT) | Community snapshot dated 2026-11-25, compiled by its author from Basketball-Reference's contracts table. We download the CSV; we don't scrape any salary site. |
| Salary cross-check | [willhatz/willhatzinfovizfinal](https://github.com/willhatz/willhatzinfovizfinal), `data/salaries.csv` | Used only in the spot-check |
| Benchmarks (VORP, Win Shares, BPM) | [sumitrodatta/bball-reference-datasets](https://github.com/sumitrodatta/bball-reference-datasets) | Community mirror of Basketball-Reference season tables; 2026-27 rows updated through 2026-12-01 |
| Cap figures | [NBA Communications](https://pr.nba.com/2026-27-salary-cap/): cap $164.961M, tax $200.428M, first apron $209.015M; second apron $221.686M per [Bleacher Report](https://bleacherreport.com/articles/25448479-2026-27-nba-salary-cap-1st-and-2nd-aprons-luxury-tax-levels-revealed-fa) | |

`data/raw/MANIFEST.json` records the exact URL or endpoint and the pull time for every raw file.

**Trades after the salary snapshot.** When nba_api's current team differs from the snapshot's team, nba_api wins. Eleven players were affected at the last pull (2026-12-18) (flagged in `data/clean/players.csv` as `TEAM_CHANGED_SINCE_SNAPSHOT`).

**Who is missing.** Two-way contracts have no salary in the source, so those players aren't rated. 23 salaried players have no 2026-27 minutes (injured or not yet in the rotation). They appear in the Hawks contract table as "not rated" and nowhere else.

## 2. The production metric

**Box Impact rate** is Hollinger's Game Score per 100 possessions:

```
PTS + 0.4·FGM − 0.7·FGA − 0.4·(FTA − FTM) + 0.7·OREB + 0.3·DREB + STL + 0.7·AST + 0.7·BLK − 0.4·PF − TOV
```

Game Score has efficiency built in: every missed shot and free throw costs points, so volume without efficiency doesn't score well. Using it per 100 possessions removes pace.

**Production** turns that rate into volume:

```
Production = (rate − replacement rate) × possessions played per team game / 100
```

The result is in box-score points above a replacement-level player, per team game. Replacement rate is the 20th percentile of rated players, weighted by minutes (14.8 at the last run). Minutes per team game captures both role and availability, so a great rate in 12 minutes a night counts for less than a good one in 34.

**Two seasons, blended.** 2026-27 minutes count fully and 2025-26 minutes count half, for both the rate and the minutes-per-team-game. This steadies a 25-game sample without letting last season dominate.

**Sample filter.** A player is rated if he has at least **250 minutes in 2026-27**, about 10 minutes a game so far. 304 players qualified at the last run; 301 of them have a salary.

### Validation

The same metric was computed for single seasons and correlated with Basketball-Reference's established all-in-one numbers. It shares no inputs with them beyond the box score.

| Season | n | Production vs. VORP | Production vs. Win Shares | Rate vs. BPM | Rate vs. WS/48 |
|---|---|---|---|---|---|
| 2025-26 (complete, 500+ min) | 377 | **0.91** | 0.82 | 0.85 | 0.70 |
| 2026-27 (through Dec 1, 250+ min) | 304 | 0.86 | 0.79 | 0.80 | 0.68 |

Those correlations are high enough to use Production as a transparent stand-in for the established metrics. Agreement with VORP and BPM is partly by construction, since all three are box-score models. That means they **share the same blind spots** (Section 6). It doesn't make them independent truth.

## 3. Contract value

- **Production per $1M** = Production ÷ 2026-27 salary in millions. Simple, but it rewards minimum contracts heavily.
- **Market value** = what the league typically pays for this much production. It's fit on **198 veteran contracts** (5+ years of experience, so rookie-scale deals, which the CBA prices rather than the market, don't drag the line down):

  ```
  Market value = $2.3M + $6.15M × Production   (capped at 35% of the cap, the max)
  ```

  The line is anchored so a replacement-level player (Production 0) is worth about a minimum contract, which is what "replacement level" means. The slope is the least-squares price of production above that. R² = 0.32.

  An unconstrained OLS line fits raw salaries better (R² = 0.44), but its intercept is about **$11M**. That intercept reflects a real feature of the market (teams pay non-producers mid-level money), but treating it as "value" would make every minimum contract look like a $9M bargain. Both fits are saved in `data/clean/market_fit.json`.
- **Surplus** = market value − actual salary.

Rookie-scale contracts (fewer than 5 years of experience) are flagged **(R)**. Their surplus is real but comes from the CBA pay scale, and teams price those players in draft picks, not salary.

## 4. What the Hawks need

For 13 team stats, the pipeline computes:

```
gap = (Hawks − average of the top 8 teams by net rating) / league standard deviation
```

The sign is flipped where lower is better, so a negative gap always means the Hawks are worse. The three most negative gaps become the brief for trade targets. At the last run:

| Gap | Hawks | Top-8 avg | Hawks rank |
|---|---|---|---|
| 3-point % | 33.3% | 36.4% | 29th |
| Opp. FG% at the rim (<6 ft) | 66.6% | 60.7% | 25th |
| Free-throw rate | 0.227 | 0.283 | 30th |

Each gap maps to player stats:

| Team gap | Player stats used |
|---|---|
| Free-throw rate | FTA per 100 possessions |
| 3-point % | 3P% over two seasons (100+ attempts) and 3PM per 100 |
| Rim protection | Rim FG% allowed vs. expected (2.5+ contests per game required) and blocks per 100 |

A player's **fit** is his average league percentile on those stats. Players who don't contest shots at the rim, or have fewer than 100 three-point attempts across the two seasons, get the bottom of that scale.

**Which gaps matter is a basketball judgment, not a statistical one.** These three are where the numbers point. Early-season 3P% in particular is noisy, and a front office may weigh scheme or roster construction differently.

## 5. Trade target finder

- **Pool:** rated players on other teams with positive surplus and production at or above the 40th percentile (rotation level).
- **Realism filters (defaults, editable in `src/config.py`):** the league's top 25 producers are left out as not realistically available, and rookie-scale contracts are left out (see Section 3).
- **Score:** 50% fit + 50% surplus percentile. The top 10 are shown, each with a one-line "why": his best stat for the Hawks' gaps plus his contract surplus.
- **Salary match:** the smallest combination of up to three Hawks contracts whose salary covers the target under a **simplified 125% + $250K rule** (a team over the cap and below the first apron after the trade). Johnson, Daniels and Okongwu are never offered. That list is a placeholder judgment call, set in `HAWKS_UNTOUCHABLE`.

  This is a note, not a CBA engine. It ignores the 200% band for small salaries, apron hard caps and aggregation limits, base-year compensation, trade restrictions on recently signed players, and trade exceptions.

## 6. Market watch (second page)

`src/market.py` and `docs/market.html` reuse the same production, market-value and fit numbers.

- **Contract years** come from a second community copy of the 2026-27 contracts table (`willhatz/willhatzinfovizfinal`), which lists salaries through 2031-32 plus total guaranteed money. A contract is **expiring** when no 2027-28 salary is listed. When guaranteed money is less than the listed total, the next season is treated as an option or non-guaranteed year. The CSV doesn't separate player options from team options, so free-agent status is approximate.
- **Positions** come from the Basketball-Reference mirror: guards = PG/SG, wings = SF, forwards = PF, centers = C. **Positional need** = the sum of rated players' production at each position, Hawks vs. the top-8 average.
- **2027 free agents** = rated players on expiring deals, ranked by market value, with their fit for Atlanta's gaps. Players with under 5 years of experience are marked as likely restricted.
- **Buyout watch** is a profile, not a prediction. It flags players who are 28+, on one of the ten worst records, have a contract ending this season (or a non-guaranteed next season), have seen their minutes drop 25%+ from last season, and were above replacement level last season.
- **Trade ideas.** Targets are rated players on teams outside the top 8:
  - at least $5M in salary, and not more than $3M overpaid;
  - not a top-25 producer and not on a rookie deal;
  - a fit for Atlanta's gaps, or a player at a position where the Hawks trail.

  Outgoing salary comes only from Hawks veterans (5+ years), never from the untouchable list. Every package must:
  - clear the simplified 125% + $250K rule for both teams (or fit under the partner's cap);
  - keep Atlanta under the first apron;
  - give the partner a reason: more than $1M of future guaranteed salary cleared, or a Hawks player at the 55th percentile or better for one of the partner's own three biggest gaps. Ideas without one are flagged "likely needs a pick."

  No Hawks player appears in more than two ideas. Draft picks, base-year compensation, aggregation limits on recently acquired players and every team's actual preferences are not modeled.

## 7. Limits and caveats

- **Defense.** Box scores see steals, blocks and defensive rebounds, not positioning, switching, or the shots that never get taken. The tracking-data rim number helps for bigs and does little for perimeter defense.
- **Scheme and role fit.** A player's numbers come from his current role on his current team. They may not carry over.
- **Sample size.** About 25 games into 2026-27. The two-season blend helps but doesn't remove noise, especially in shooting percentages.
- **Not in the data:** injuries and medicals, age curves, contract length and guarantees, player options, no-trade clauses, character and locker room, or what the other team wants back.
- **Salary snapshot.** As of 2026-11-25, with later trades handled by team only. A signing or waiver after that date isn't reflected until the source updates.
- **Market value is a league average.** It says what production usually costs, not what a specific player would sign for.

## 8. Spot-check

`src/spotcheck.py` compares eight players (four Hawks plus Jokić, Gilgeous-Alexander, Avdija and Queta) against independent public copies. 2025-26 points and minutes per game come from nba_api and are checked against the Basketball-Reference mirror. 2026-27 salaries from our source are checked against a second community copy. At the last run all eight matched:

- **Points and minutes per game:** match exactly.
- **TS%:** within 0.4 points, from per-game rounding.
- **Salaries:** match to the dollar.

Results are in `data/clean/spotcheck.csv`.
