"""Step 6: export docs/index.html -- one static page, Chart.js inlined, no network calls.

GitHub Pages serves docs/ directly. Every chart's one-line takeaway is written
from the data at build time, so it stays true when the pipeline is re-run.
"""
import html
import json
from datetime import date

import numpy as np
import pandas as pd

from . import config as C

REPO = "https://github.com/acramos1914-gif/hawks-value-lab"


def m(x, d=1):
    return f"${x / 1e6:.{d}f}M"


def esc(s):
    return html.escape(str(s))


def last(name):
    parts = name.split()
    return parts[-2] if parts[-1] in ("Jr.", "II", "III", "IV") and len(parts) > 2 else parts[-1]


def build():
    df = pd.read_csv(C.CLEAN / "players_final.csv")
    gaps = pd.read_csv(C.CLEAN / "hawks_gaps.csv")
    targets = pd.read_csv(C.CLEAN / "hawks_targets.csv")
    book = pd.read_csv(C.CLEAN / "hawks_contracts.csv")
    fit = json.loads((C.CLEAN / "market_fit.json").read_text())
    bm = json.loads((C.CLEAN / "benchmark.json").read_text())
    summ = json.loads((C.CLEAN / "hawks_summary.json").read_text())
    manifest = json.loads((C.RAW / "MANIFEST.json").read_text())
    pulled = max(v["pulled_at_utc"] for v in manifest.values())[:10]

    q = df[df["QUALIFIED"] & df["SALARY"].notna()].copy()
    hawks_q = q[q["TEAM"] == C.HAWKS].sort_values("SURPLUS", ascending=False)
    q["RANK_SURPLUS"] = q["SURPLUS"].rank(ascending=False).astype(int)
    n_q = len(q)

    # ---------- scatter data ----------
    pts = lambda d: [{"x": round(r.SALARY / 1e6, 2), "y": round(r.PRODUCTION, 2), "n": r.PLAYER_NAME,
                      "t": r.TEAM, "s": round(r.SURPLUS / 1e6, 1)} for r in d.itertuples()]
    league_pts = pts(q[q["TEAM"] != C.HAWKS])
    hawks_pts = [dict(p, lab=last(p["n"])) for p in pts(hawks_q)]
    xs = np.linspace(0, 60, 61)
    line = [{"x": float(x), "y": round(min((x * 1e6 - fit["intercept"]) / fit["slope_per_unit"],
                                           (fit["max_salary"] - fit["intercept"]) / fit["slope_per_unit"]), 2)}
            for x in xs if x * 1e6 >= fit["intercept"]]

    # ---------- top 15 surplus ----------
    top = q.nlargest(C.N_SURPLUS, "SURPLUS")
    n_rookie = int(top["ROOKIE_SCALE_LIKELY"].sum())
    best_vet = top[~top["ROOKIE_SCALE_LIKELY"].astype(bool)].iloc[0]
    top_data = [{"n": f"{r.PLAYER_NAME}{' (R)' if r.ROOKIE_SCALE_LIKELY else ''}", "t": r.TEAM,
                 "s": f"{last(r.PLAYER_NAME)}{' (R)' if r.ROOKIE_SCALE_LIKELY else ''}",
                 "v": round(r.SURPLUS / 1e6, 1), "sal": round(r.SALARY / 1e6, 1),
                 "mv": round(r.MARKET_VALUE / 1e6, 1)} for r in top.itertuples()]

    # ---------- gaps ----------
    chosen = set(summ["gaps"])
    gap_data = [{"l": r.label, "z": round(r.z_vs_top8, 2), "rank": r.hawks_rank, "hit": r.metric in chosen}
                for r in gaps.sort_values("z_vs_top8").itertuples()]
    ch = gaps[gaps["metric"].isin(chosen)].sort_values("z_vs_top8")
    gap_phr = [f"{r.label[0].lower() + r.label[1:] if not r.label.startswith('Opp') else 'opponent' + r.label[4:]} ({r.hawks_rank}{'st' if r.hawks_rank % 10 == 1 and r.hawks_rank != 11 else 'nd' if r.hawks_rank % 10 == 2 and r.hawks_rank != 12 else 'rd' if r.hawks_rank % 10 == 3 and r.hawks_rank != 13 else 'th'})"
               for r in ch.itertuples()]

    # ---------- takeaways ----------
    best2 = hawks_q.head(2)
    worst = hawks_q.iloc[-1]
    tk_hawks = (f"{best2.iloc[0].PLAYER_NAME} and {best2.iloc[1].PLAYER_NAME} are Atlanta's best-value deals "
                f"(+{m(best2.iloc[0].SURPLUS)} and +{m(best2.iloc[1].SURPLUS)} of surplus); "
                f"{worst.PLAYER_NAME} ({m(worst.SALARY)}) is the furthest below the market line so far.")
    tk_gaps = (f"Against the league's top {C.TOP_N_TEAMS} teams by net rating, Atlanta's widest gaps are "
               f"{', '.join(gap_phr[:-1])} and {gap_phr[-1]} of 30.")
    n_cheap = int((targets["SALARY"] < 10e6).sum())
    lead = f"All {len(targets)}" if n_cheap == len(targets) else f"{n_cheap} of these {len(targets)}"
    tk_targets = (f"{lead} players earn under $10M, so most could be absorbed "
                  f"with one mid-size Hawks contract rather than a core piece.")
    tk_top = (f"{n_rookie} of the 15 biggest bargains are rookie-scale deals; the best veteran contract is "
              f"{best_vet.PLAYER_NAME} ({best_vet.TEAM}, {m(best_vet.SALARY)}, worth about {m(best_vet.MARKET_VALUE, 0)}).")

    payroll = summ["hawks_payroll"]
    tax_room = C.CAP["tax_line"] - payroll
    b25 = bm["2025-26"]

    # ---------- Hawks contract table (includes unqualified / no-stats contracts) ----------
    book = book.merge(df[["PLAYER_NAME", "PRODUCTION", "MARKET_VALUE", "SURPLUS", "PROD_PER_M", "QUALIFIED",
                          "MIN_TOT"]], on="PLAYER_NAME", how="left")
    book["RANK"] = book["PLAYER_NAME"].map(q.set_index("PLAYER_NAME")["RANK_SURPLUS"])
    book = book.sort_values(["QUALIFIED", "SURPLUS"], ascending=[False, False], na_position="last")
    hrows = []
    for r in book.itertuples():
        if r.QUALIFIED is True or r.QUALIFIED == 1.0:
            sp = r.SURPLUS
            cls = "pos" if sp > 0 else "neg"
            hrows.append(f"<tr><td>{esc(r.PLAYER_NAME)}</td><td class=n>{m(r.SALARY)}</td>"
                         f"<td class=n>{r.PRODUCTION:.1f}</td><td class=n>{m(r.MARKET_VALUE)}</td>"
                         f"<td class='n {cls}'>{'+' if sp > 0 else '−'}{m(abs(sp))}</td>"
                         f"<td class=n>{int(r.RANK)} / {n_q}</td></tr>")
        else:
            mins = 0 if pd.isna(r.MIN_TOT) else r.MIN_TOT
            hrows.append(f"<tr class=muted><td>{esc(r.PLAYER_NAME)}</td><td class=n>{m(r.SALARY)}</td>"
                         f"<td colspan=4>Not rated: {mins:.0f} min this season (needs {C.MIN_CURRENT_MINUTES})</td></tr>")

    # ---------- target cards ----------
    cards = []
    for i, r in enumerate(targets.itertuples(), 1):
        cards.append(f"""<li class=card><div class=card-h><span class=rk>{i}</span>
<span class=nm>{esc(r.PLAYER_NAME)}</span><span class=tm>{esc(r.TEAM)}</span>
<span class=sal>{m(r.SALARY)}</span></div>
<p class=why>{esc(r.WHY)}</p>
<p class=match><b>Salary match:</b> {esc(r.SALARY_MATCH)}</p></li>""")

    gap_labels = ", ".join(r.why for r in ch.itertuples())

    chartjs = (C.ROOT / "src" / "vendor" / "chart.umd.min.js").read_text(encoding="utf-8")
    payload = json.dumps({"league": league_pts, "hawks": hawks_pts, "line": line,
                          "top": top_data, "gaps": gap_data})

    page = TEMPLATE
    for k, v in {
        "{{PULLED}}": pulled, "{{RECORD}}": summ["hawks_record"],
        "{{NET}}": f"{summ['hawks_net_rating']:+.1f}", "{{NETRANK}}": str(summ["hawks_net_rank"]),
        "{{PAYROLL}}": m(payroll), "{{TAXROOM}}": (f"{m(tax_room)} under" if tax_room >= 0 else f"{m(-tax_room)} over"),
        "{{NQ}}": str(n_q), "{{R_VORP}}": f"{b25['production_vs_vorp']:.2f}",
        "{{TK_HAWKS}}": esc(tk_hawks), "{{TK_GAPS}}": esc(tk_gaps), "{{TK_TARGETS}}": esc(tk_targets),
        "{{TK_TOP}}": esc(tk_top), "{{HAWKS_ROWS}}": "\n".join(hrows), "{{CARDS}}": "\n".join(cards),
        "{{GAP_LABELS}}": esc(gap_labels), "{{MINMIN}}": str(C.MIN_CURRENT_MINUTES),
        "{{SLOPE}}": m(fit["slope_per_unit"], 1), "{{FLOOR}}": m(fit["intercept"], 1),
        "{{R2}}": f"{fit['r2']:.2f}", "{{NVET}}": str(fit["n_veteran_contracts"]),
        "{{R_WS}}": f"{b25['production_vs_win_shares']:.2f}", "{{R_BPM}}": f"{b25['rate_vs_bpm']:.2f}",
        "{{R_VORP_CUR}}": f"{bm['2026-27']['production_vs_vorp']:.2f}",
        "{{TOPN}}": str(C.TARGET_EXCLUDE_TOP_PRODUCERS), "{{REPO}}": REPO,
        "{{SAL_SRC}}": C.SALARY_SOURCE["repo"], "{{BM_SRC}}": C.BENCHMARK_SOURCE["repo"],
        "{{CAP_SRC}}": C.CAP["source"], "{{TAXLINE}}": m(C.CAP["tax_line"]),
        "{{SNAP}}": C.SALARY_SOURCE["snapshot"],
        "{{DATA}}": payload, "{{CHARTJS}}": chartjs,
        "{{CSS}}": CSS, "{{NAV}}": NAV.format(a=' class="on"', b=""),
    }.items():
        page = page.replace(k, v)
    C.DOCS.mkdir(exist_ok=True)
    (C.DOCS / "index.html").write_text(page, encoding="utf-8")
    (C.DOCS / ".nojekyll").write_text("")
    print(f"  wrote docs/index.html ({len(page) / 1024:.0f} KB)")


CSS = r""":root{--bg:#f6f5f2;--card:#fff;--ink:#16181b;--ink2:#565b63;--ink3:#8a8f97;--line:#e4e2dd;--accent:#c8102e;--accent-soft:#fbe9ec;--neutral:#9aa0a6;--good:#0b7a3e;--bad:#b42318;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,sans-serif;-webkit-text-size-adjust:100%}
.wrap{max-width:920px;margin:0 auto;padding:28px 18px 60px}
header .kicker{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);font-weight:700}
h1{font-size:clamp(28px,6vw,40px);line-height:1.1;margin:6px 0 10px;letter-spacing:-.02em}
.lede{font-size:18px;color:var(--ink2);margin:0 0 22px;max-width:680px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:30px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.tile .v{font-size:24px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.tile .l{font-size:13px;color:var(--ink2)}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 18px;margin-bottom:18px}
section h2{font-size:20px;margin:0 0 2px;letter-spacing:-.01em}
.step{font-size:12px;font-weight:700;color:var(--ink3);text-transform:uppercase;letter-spacing:.1em}
.takeaway{font-size:16px;margin:8px 0 14px;padding-left:12px;border-left:3px solid var(--accent)}
.chart{position:relative;width:100%}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--ink2);margin:4px 0 8px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:-1px}
.legend i.ln{width:16px;height:2px;border-radius:1px;vertical-align:3px}
.note{font-size:13px;color:var(--ink3);margin:10px 0 0}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:7px 6px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
th{font-size:12px;color:var(--ink2);font-weight:600}
td.n,th.n{text-align:right}
td.pos{color:var(--good);font-weight:600} td.neg{color:var(--bad);font-weight:600}
tr.muted td{color:var(--ink3)}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;margin-top:14px}
ol.cards{list-style:none;padding:0;margin:0;display:grid;gap:10px}
.card{border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card-h{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
.rk{font-weight:700;color:var(--accent);min-width:18px}
.nm{font-weight:700;font-size:16px}
.tm{font-size:12px;font-weight:600;color:var(--ink2);border:1px solid var(--line);border-radius:4px;padding:0 5px}
.sal{margin-left:auto;font-variant-numeric:tabular-nums;font-weight:600}
.why{margin:6px 0 2px;font-size:14px}
.match{margin:0;font-size:13px;color:var(--ink2)}
details{margin-top:10px;font-size:14px;color:var(--ink2)}
summary{cursor:pointer;font-weight:600;color:var(--ink)}
.method p,.method li{font-size:14px;color:var(--ink2)}
.method ul{padding-left:18px}
footer{font-size:13px;color:var(--ink3);margin-top:22px}
a{color:var(--accent)}
@media (max-width:560px){.wrap{padding:20px 12px 48px}section{padding:16px 12px}.lede{font-size:16px}}
nav.tabs{display:flex;gap:6px;margin:0 0 18px;flex-wrap:wrap}
nav.tabs a{font-size:14px;font-weight:600;text-decoration:none;color:var(--ink2);border:1px solid var(--line);background:var(--card);border-radius:999px;padding:6px 14px}
nav.tabs a.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.tag{display:inline-block;font-size:11px;font-weight:700;border-radius:4px;padding:1px 6px;margin-left:6px;vertical-align:1px}
.tag.ok{background:#e7f4ec;color:var(--good)} .tag.pick{background:#fdf1e3;color:#9a5b00}
.deal{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0}
.deal div{background:var(--bg);border-radius:8px;padding:8px 10px;font-size:14px}
.deal b{display:block;font-size:12px;color:var(--ink2);font-weight:600;text-transform:uppercase;letter-spacing:.06em}
@media (max-width:560px){.deal{grid-template-columns:1fr}}
"""

NAV = """<nav class="tabs"><a href="index.html"{a}>Contract value &amp; fits</a><a href="market.html"{b}>Market watch: trades, free agents, buyouts</a></nav>"""

TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hawks Value Lab: contract value and trade fits, 2026-27</title>
<meta name="description" content="Which NBA players produce well above their contract, and which of them fit what Atlanta needs. Public data only.">
<style>
{{CSS}}</style>
</head>
<body>
<div class="wrap">
{{NAV}}
<header>
  <div class="kicker">Hawks Value Lab · 2026-27</div>
  <h1>Who's outplaying their contract, and who fits Atlanta?</h1>
  <p class="lede">A production-per-dollar look at every NBA contract, pointed at one question: which underpaid players on other teams fill the Hawks' biggest statistical gaps. Public data only, through {{PULLED}}.</p>
</header>

<div class="tiles">
  <div class="tile"><div class="v">{{RECORD}}</div><div class="l">Hawks record · net rating {{NET}} ({{NETRANK}}th)</div></div>
  <div class="tile"><div class="v">{{PAYROLL}}</div><div class="l">Hawks payroll · {{TAXROOM}} the {{TAXLINE}} tax line</div></div>
  <div class="tile"><div class="v">{{NQ}}</div><div class="l">players rated ({{MINMIN}}+ min this season)</div></div>
  <div class="tile"><div class="v">r = {{R_VORP}}</div><div class="l">our production metric vs. VORP, 2025-26</div></div>
</div>

<section id="hawks">
  <div class="step">1 · Hawks contract check</div>
  <h2>Every Hawks contract against the league</h2>
  <p class="takeaway">{{TK_HAWKS}}</p>
  <div class="legend"><span><i style="background:var(--accent)"></i>Hawks</span><span><i style="background:var(--neutral)"></i>Rest of league</span><span><i class="ln" style="background:var(--ink)"></i>Market price of production</span></div>
  <div class="chart" style="height:380px"><canvas id="scatter" role="img" aria-label="Scatter of production vs. 2026-27 salary for every rated player, Hawks highlighted. The table below lists the Hawks values."></canvas></div>
  <p class="note">Above the line = producing more than the market typically pays for. Tap a dot for details.</p>
  <div class="scroll"><table>
    <thead><tr><th>Player</th><th class=n>2026-27 salary</th><th class=n>Production</th><th class=n>Market value</th><th class=n>Surplus</th><th class=n>League rank</th></tr></thead>
    <tbody>{{HAWKS_ROWS}}</tbody>
  </table></div>
</section>

<section id="needs">
  <div class="step">2 · What Atlanta needs</div>
  <h2>Where the Hawks trail the contenders</h2>
  <p class="takeaway">{{TK_GAPS}}</p>
  <div class="chart" id="gapwrap" style="height:420px"><canvas id="gaps" role="img" aria-label="Hawks gap to the top-8 teams on 13 team stats, in standard deviations; negative means the Hawks are worse."></canvas></div>
  <p class="note">Gap = Hawks minus top-8 average, in league standard deviations, flipped so left is always worse. Highlighted bars are the three gaps used to score trade targets.</p>
</section>

<section id="targets">
  <div class="step">3 · Trade target finder</div>
  <h2>Top 10 underpaid fits for Atlanta</h2>
  <p class="takeaway">{{TK_TARGETS}}</p>
  <ol class="cards">{{CARDS}}</ol>
  <details><summary>How targets are scored</summary>
  <p>Pool: players on other teams who are rated, have positive surplus, and are at least rotation-level producers (top 60%). The top {{TOPN}} producers in the league and rookie-scale contracts are left out as not realistically available. Score = 50% fit (the player's average league percentile on stats tied to {{GAP_LABELS}}) + 50% surplus percentile. The salary match is the smallest combo of Hawks contracts (leaving out Johnson, Daniels and Okongwu) that clears a simplified 125% + $250K rule. It ignores apron limits, aggregation limits and recently signed players who can't be traded yet, so treat it as a starting point, not a legal trade.</p></details>
</section>

<section id="league">
  <div class="step">4 · League context</div>
  <h2>The 15 biggest surplus contracts in the NBA</h2>
  <p class="takeaway">{{TK_TOP}}</p>
  <div class="chart" style="height:460px"><canvas id="top" role="img" aria-label="Top 15 contracts by surplus value, in millions of dollars."></canvas></div>
  <p class="note">Surplus = estimated market value − 2026-27 salary. (R) = rookie-scale deal (under 5 years of experience), where the CBA, not the market, sets the price.</p>
</section>

<section class="method" id="method">
  <div class="step">Method, in brief</div>
  <h2>How the numbers work, and what they can't see</h2>
  <ul>
    <li><b>Production</b> = Game Score per 100 possessions (box-score impact with shooting efficiency built in), minus a replacement-level rate, times possessions played per team game. 2026-27 counts fully, 2025-26 at half weight.</li>
    <li><b>Validated</b> against Basketball-Reference: r = {{R_VORP}} with VORP and {{R_WS}} with Win Shares (2025-26); rate vs. BPM r = {{R_BPM}}. This season so far: r = {{R_VORP_CUR}} with VORP.</li>
    <li><b>Market value</b> = {{FLOOR}} for a replacement-level player + {{SLOPE}} per unit of production, fit on {{NVET}} veteran contracts (R² = {{R2}}), capped at the max.</li>
    <li><b>Blind spots:</b> box scores barely see defense, so rim protection here is the tracking-data FG% allowed at the rim, nothing more. No scheme fit, injury history, age curve, contract length, locker room or medicals. It's a screen for questions, not an answer.</li>
  </ul>
  <p>Full write-up: <a href="{{REPO}}/blob/main/METHODOLOGY.md">METHODOLOGY.md</a> · code: <a href="{{REPO}}">GitHub</a></p>
</section>

<footer>
  Data: stats.nba.com via <code>nba_api</code> (pulled {{PULLED}}); salaries from the MIT-licensed <a href="{{SAL_SRC}}">community dataset</a> (snapshot {{SNAP}}; later trades follow nba_api's current team); benchmarks from the <a href="{{BM_SRC}}">Basketball-Reference mirror</a>; cap figures from the <a href="{{CAP_SRC}}">NBA</a>.
  Independent public-data project by Aristides Ramos. Not affiliated with the Atlanta Hawks or the NBA, and it uses no team data.
</footer>
</div>

<script>{{CHARTJS}}</script>
<script>
const D = {{DATA}};
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const ACC = css('--accent'), NEU = css('--neutral'), INK = css('--ink'), INK2 = css('--ink2'), LINE = css('--line');
Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
Chart.defaults.font.size = 12;
Chart.defaults.color = INK2;
const grid = {color: LINE, lineWidth: 1, drawTicks: false};
const tip = {backgroundColor: '#16181b', padding: 10, cornerRadius: 6, displayColors: false, titleFont: {weight: '600'}};
const narrow = () => window.innerWidth < 560;

// Direct labels for highlighted Hawks dots.
const hawkLabels = {id: 'hawkLabels', afterDatasetsDraw(c) {
  const ds = c.data.datasets.findIndex(d => d.id === 'hawks'); if (ds < 0) return;
  const meta = c.getDatasetMeta(ds), ctx = c.ctx; ctx.save();
  ctx.font = '600 11px ' + Chart.defaults.font.family; ctx.fillStyle = INK; ctx.textBaseline = 'middle';
  const placed = [];
  meta.data.forEach((pt, i) => {
    const lab = c.data.datasets[ds].data[i].lab, w = ctx.measureText(lab).width;
    let x = pt.x + 8, y = pt.y;
    if (x + w > c.chartArea.right) x = pt.x - 8 - w;
    for (let k = 0; k < 6 && placed.some(p => Math.abs(p.y - y) < 12 && x < p.x + p.w && p.x < x + w); k++) y += 12;
    placed.push({x, y, w}); ctx.fillText(lab, x, y);
  });
  ctx.restore();
}};

new Chart(document.getElementById('scatter'), {
  type: 'scatter',
  data: {datasets: [
    {id: 'line', type: 'line', data: D.line, borderColor: INK, borderWidth: 2, pointRadius: 0, pointHitRadius: 0, order: 3},
    {id: 'league', data: D.league, backgroundColor: NEU + 'aa', borderColor: '#fff', borderWidth: 1, pointRadius: 4, pointHoverRadius: 6, order: 2},
    {id: 'hawks', data: D.hawks, backgroundColor: ACC, borderColor: '#fff', borderWidth: 2, pointRadius: 6, pointHoverRadius: 8, order: 1},
  ]},
  options: {maintainAspectRatio: false, animation: false,
    plugins: {legend: {display: false}, tooltip: {...tip, filter: i => i.dataset.id !== 'line',
      callbacks: {title: i => `${i[0].raw.n} · ${i[0].raw.t}`,
        label: i => [`Salary $${i.raw.x.toFixed(1)}M · production ${i.raw.y.toFixed(1)}`, `Surplus ${i.raw.s >= 0 ? '+' : '−'}$${Math.abs(i.raw.s).toFixed(1)}M`]}}},
    scales: {x: {min: 0, max: 60, grid, border: {display: false}, title: {display: true, text: '2026-27 salary ($M)'}, ticks: {callback: v => '$' + v + 'M'}},
             y: {grid, border: {display: false}, title: {display: true, text: 'Production (pts above replacement / game)'}}}},
  plugins: [hawkLabels]
});

const gh = D.gaps;
new Chart(document.getElementById('gaps'), {
  type: 'bar',
  data: {labels: gh.map(g => g.l), datasets: [{data: gh.map(g => g.z),
    backgroundColor: gh.map(g => g.hit ? ACC : NEU), borderRadius: 4, borderSkipped: 'start',
    maxBarThickness: 18, barPercentage: .8, categoryPercentage: .9}]},
  options: {indexAxis: 'y', maintainAspectRatio: false, animation: false,
    plugins: {legend: {display: false}, tooltip: {...tip, callbacks: {
      label: i => [`${i.raw >= 0 ? '+' : ''}${i.raw.toFixed(2)} SD vs. top 8`, `Hawks rank: ${gh[i.dataIndex].rank} of 30`]}}},
    scales: {x: {grid, border: {display: false}, title: {display: true, text: '← Hawks worse   ·   SD vs. top-8 average   ·   Hawks better →'}},
             y: {grid: {display: false}, border: {display: false}, ticks: {color: INK, font: {size: narrow() ? 11 : 12}}}}}
});

const tp = D.top;
const tipLabels = {id: 'tipLabels', afterDatasetsDraw(c) {
  const meta = c.getDatasetMeta(0), ctx = c.ctx; ctx.save();
  ctx.font = '600 11px ' + Chart.defaults.font.family; ctx.fillStyle = INK; ctx.textBaseline = 'middle';
  meta.data.forEach((b, i) => ctx.fillText('+$' + tp[i].v.toFixed(1) + 'M', b.x + 5, b.y));
  ctx.restore();
}};
new Chart(document.getElementById('top'), {
  type: 'bar',
  data: {labels: tp.map(t => narrow() ? t.s : `${t.n} · ${t.t}`),
    datasets: [{data: tp.map(t => t.v), backgroundColor: INK, borderRadius: 4, borderSkipped: 'start',
      maxBarThickness: 18, barPercentage: .8, categoryPercentage: .9}]},
  options: {indexAxis: 'y', maintainAspectRatio: false, animation: false, layout: {padding: {right: 56}},
    plugins: {legend: {display: false}, tooltip: {...tip, callbacks: {
      title: i => `${tp[i[0].dataIndex].n} · ${tp[i[0].dataIndex].t}`,
      label: i => [`Salary $${tp[i.dataIndex].sal}M · market value $${tp[i.dataIndex].mv}M`, `Surplus +$${tp[i.dataIndex].v}M`]}}},
    scales: {x: {grid, border: {display: false}, ticks: {callback: v => '$' + v + 'M'}},
             y: {grid: {display: false}, border: {display: false}, ticks: {color: INK}}}},
  plugins: [tipLabels]
});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    build()
