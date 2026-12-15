# Hawks Value Lab

**Live page: https://acramos1914-gif.github.io/hawks-value-lab/**

Which NBA players are producing well above their contract, and which of them fit what the Atlanta Hawks need? This project rates every rotation player in 2026-27 on a transparent box-score production metric. That metric correlates at r = 0.91 with VORP over the full 2025-26 season. It prices that production against what veteran contracts typically pay, and from there it places every Hawks contract against the league. It then compares the Hawks' team profile to the league's top 8 teams, finds the three widest statistical gaps (free-throw rate, 3-point %, rim protection at the last run), and ranks underpaid players on other teams by how well they fill them. Each target gets a simple salary-matching note.

It's a public-data portfolio piece, not a claim to know what a front office knows. Box scores barely see defense, scheme fit, injuries or the locker room. [METHODOLOGY.md](METHODOLOGY.md) covers how the metric was built and validated and what it can't see. All data is public: stats.nba.com via `nba_api`, an MIT-licensed community salary dataset (snapshot 2026-11-25), a community Basketball-Reference mirror for benchmarks, and the NBA's published 2026-27 cap figures. Sources and pull times are in [`data/raw/MANIFEST.json`](data/raw/MANIFEST.json).

## Run it

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
python -m src.pipeline --refresh   # pull -> clean -> metric -> value -> Hawks fit -> spot-check -> docs/index.html
```

Leave off `--refresh` to reuse the raw files already in `data/raw/`. A full pull takes about a minute. stats.nba.com occasionally times out, and the puller retries.

## Layout

| Path | What |
|---|---|
| `src/config.py` | Every threshold, weight, source URL and cap figure |
| `src/pull.py` | Raw pulls into `data/raw/` and `MANIFEST.json` |
| `src/clean.py` | Joins stats and salaries by name into `data/clean/players.csv` |
| `src/metric.py` | Production metric, plus the VORP/WS/BPM benchmark |
| `src/value.py` | Production per $1M, market-value fit, surplus |
| `src/hawks_fit.py` | Team gaps, fit scores, trade targets, salary matching |
| `src/spotcheck.py` | Checks eight players against independent public copies |
| `src/report.py` | Builds the single static page `docs/index.html` (Chart.js inlined) |
| `docs/` | Served by GitHub Pages |

Independent project by Aristides Ramos. Not affiliated with the Atlanta Hawks or the NBA.
