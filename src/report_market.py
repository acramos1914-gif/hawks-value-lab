"""Step 8: export docs/market.html -- trade ideas, positional needs, 2027 free agents, buyout watch.

Same look and rules as index.html: one static page, Chart.js inlined, every
takeaway written from the data at build time.
"""
import json

import pandas as pd

from . import config as C
from .report import CSS, NAV, REPO, esc, m


def build():
    pos = pd.read_csv(C.CLEAN / "positional_needs.csv")
    ideas = pd.read_csv(C.CLEAN / "trade_ideas.csv")
    fa = pd.read_csv(C.CLEAN / "free_agents_2027.csv")
    bo = pd.read_csv(C.CLEAN / "buyout_watch.csv")
    ms = json.loads((C.CLEAN / "market_summary.json").read_text())
    manifest = json.loads((C.RAW / "MANIFEST.json").read_text())
    pulled = max(v["pulled_at_utc"] for v in manifest.values())[:10]
    team_rank = lambda r: f"{r}{'st' if r % 10 == 1 and r != 11 else 'nd' if r % 10 == 2 and r != 12 else 'rd' if r % 10 == 3 and r != 13 else 'th'}"

    # ---------- positional ----------
    weak = pos.sort_values("gap_vs_top8").head(2)
    strong = pos.sort_values("gap_vs_top8", ascending=False).iloc[0]
    tk_pos = (f"Atlanta's {weak.iloc[0].group.lower()} ({team_rank(weak.iloc[0].hawks_rank)} in production) and "
              f"{weak.iloc[1].group.lower()} ({team_rank(weak.iloc[1].hawks_rank)}) trail the contenders by the most; "
              f"{strong.group.lower()} are a strength ({team_rank(strong.hawks_rank)}).")
    pos_rows = "\n".join(
        f"<tr><td>{esc(r.group)}</td><td class=n>{r.hawks:.1f}</td><td class=n>{r.top8_avg:.1f}</td>"
        f"<td class='n {'pos' if r.gap_vs_top8 >= 0 else 'neg'}'>{r.gap_vs_top8:+.1f}</td>"
        f"<td class=n>{team_rank(r.hawks_rank)}</td><td class=who>{esc(r.hawks_players)}</td></tr>"
        for r in pos.itertuples())
    pos_data = [{"g": r.group, "h": round(r.hawks, 2), "t": round(r.top8_avg, 2)} for r in pos.itertuples()]

    # ---------- trade ideas ----------
    team_names = pd.read_csv(C.CLEAN / "team_profile.csv").set_index("TEAM")["TEAM_NAME"].to_dict()
    cards = []
    for i, r in enumerate(ideas.itertuples(), 1):
        partner = team_names.get(r.partner, r.partner)
        short = partner.split()[-1]
        pos_word = {"Guards": "guard", "Wings": "wing", "Forwards": "forward", "Centers": "center"}.get(r.target_pos, "")
        why_atl = f"+{r.net_prod_atl:.1f} production per game"
        if pos_word:
            why_atl += f" at {pos_word}"
            if r.target_pos in set(weak["group"]):
                why_atl += ", one of the Hawks' two weakest spots"
        why_atl += f"; {r.target_fit:.0f}th-percentile fit for Atlanta's gaps."
        why_p = []
        if r.partner_saves_future > 1e6:
            why_p.append(f"clears {m(r.partner_saves_future)} of future guaranteed salary")
        if r.partner_fit_of_outgoing >= 55:
            why_p.append(f"{r.partner_fill_player.split()[-1]} helps one of its own biggest gaps, {r.partner_fill_gap}")
        if not why_p:
            why_p.append("salary is a wash, so they'd likely want a draft pick (not modeled)")
        tag = "<span class='tag pick'>likely needs a pick</span>" if r.needs_pick else "<span class='tag ok'>works for both sides</span>"
        cards.append(f"""<li class=card><div class=card-h><span class=rk>{i}</span><span class=nm>{esc(r.target)}</span>
<span class=tm>{esc(r.partner)}</span>{tag}</div>
<div class=deal><div><b>Hawks get</b>{esc(r.target)} · {m(r.target_salary)}</div>
<div><b>{esc(short)} get</b>{esc(r.outgoing)} · {m(r.outgoing_salary)}</div></div>
<p class=why><b>Why Atlanta:</b> {esc(why_atl)}</p>
<p class=why><b>Why {esc(short)}:</b> {esc(why_p[0][0].upper() + '; '.join(why_p)[1:])}.</p>
<p class=match>Salaries clear a simplified 125% + $250K rule both ways · Hawks payroll after: {m(r.atl_payroll_after)} (tax line {m(C.CAP['tax_line'])})</p></li>""")
    n_both = int((~ideas["needs_pick"].astype(bool)).sum())
    tk_trades = (f"{n_both} of these {len(ideas)} ideas give the other team a clear reason to say yes (cap relief or a need filled), "
                 f"and all of them use Atlanta's expiring or below-market veteran salary rather than a core player.")

    # ---------- free agents ----------
    best_fit = fa[(fa["PROD_PCTL"] >= 60)].sort_values("FIT", ascending=False).iloc[0]
    fa10 = fa.head(12)
    if best_fit.PLAYER_NAME not in set(fa10["PLAYER_NAME"]):
        fa10 = pd.concat([fa10, fa[fa["PLAYER_NAME"] == best_fit.PLAYER_NAME]])
    fa_rows = "\n".join(
        f"<tr><td>{esc(r.PLAYER_NAME)}</td><td>{esc(r.TEAM)}</td><td class=n>{r.AGE:.0f}</td><td>{esc(r.POS5)}</td>"
        f"<td class=n>{m(r.SALARY)}</td><td class=n>{r.PRODUCTION:.1f}</td><td class=n>{m(r.MARKET_VALUE)}</td>"
        f"<td class=n>{r.FIT:.0f}</td><td>{'RFA*' if r.STATUS.startswith('Likely') else 'UFA'}</td></tr>"
        for r in fa10.itertuples())
    tk_fa = (f"{fa.iloc[0].PLAYER_NAME} is the most productive contract set to expire, but the best fit for Atlanta's gaps "
             f"among rotation-level free agents is {best_fit.PLAYER_NAME} ({best_fit.TEAM}, fit {best_fit.FIT:.0f}). "
             f"The Hawks have {m(ms['hawks_2027_28_committed'])} committed for 2027-28.")

    # ---------- buyout ----------
    bo_rows = "\n".join(
        f"<tr><td>{esc(r.PLAYER_NAME)}</td><td>{esc(r.TEAM)}</td><td class=n>{r.AGE:.0f}</td><td>{esc(r.POS5)}</td>"
        f"<td class=n>{m(r.SALARY)}</td><td class=n>{r.MPG:.1f} <span class=muted-i>(was {r.PRV_MPG:.1f})</span></td>"
        f"<td class=n>{r.PRV_PRODUCTION:.1f}</td></tr>" for r in bo.itertuples())
    if len(bo):
        top_bo = bo.iloc[0]
        tk_bo = (f"{top_bo.PLAYER_NAME} fits the profile best: minutes down from {top_bo.PRV_MPG:.0f} to {top_bo.MPG:.0f} a night on a "
                 f"losing team, with a contract that ends this season. These are profile matches, not predictions.")
    else:
        tk_bo = "No player currently fits the buyout profile."

    exp_total = sum(s for _, s in ms["hawks_expiring"])
    exp_names = ", ".join(n.split()[-1] for n, _ in ms["hawks_expiring"])

    chartjs = (C.ROOT / "src" / "vendor" / "chart.umd.min.js").read_text(encoding="utf-8")
    page = TEMPLATE
    for k, v in {
        "{{CSS}}": CSS, "{{NAV}}": NAV.format(a="", b=' class="on"'), "{{PULLED}}": pulled,
        "{{EXP_TOTAL}}": m(exp_total), "{{EXP_NAMES}}": esc(exp_names),
        "{{COMMITTED}}": m(ms["hawks_2027_28_committed"]),
        "{{WEAK}}": esc(weak.iloc[0].group), "{{WEAK_GAP}}": f"{weak.iloc[0].gap_vs_top8:+.1f}",
        "{{NBO}}": str(len(bo)), "{{TK_POS}}": esc(tk_pos), "{{POS_ROWS}}": pos_rows,
        "{{TK_TRADES}}": esc(tk_trades), "{{CARDS}}": "\n".join(cards),
        "{{TK_FA}}": esc(tk_fa), "{{FA_ROWS}}": fa_rows, "{{TK_BO}}": esc(tk_bo), "{{BO_ROWS}}": bo_rows,
        "{{SELLERS}}": esc(", ".join(ms["sellers"])), "{{REPO}}": REPO,
        "{{UNTOUCH}}": esc(", ".join(n.split()[-1] for n in C.HAWKS_UNTOUCHABLE)),
        "{{DATA}}": json.dumps({"pos": pos_data}), "{{CHARTJS}}": chartjs,
    }.items():
        page = page.replace(k, v)
    (C.DOCS / "market.html").write_text(page, encoding="utf-8")
    print(f"  wrote docs/market.html ({len(page) / 1024:.0f} KB)")


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hawks Value Lab: market watch, 2026-27</title>
<meta name="description" content="Trade ideas, positional needs, 2027 free agents and buyout watch for the Atlanta Hawks. Public data only.">
<style>
{{CSS}}
td.who{white-space:normal;min-width:180px;color:var(--ink2)}
.muted-i{color:var(--ink3);font-size:12px}
</style>
</head>
<body>
<div class="wrap">
{{NAV}}
<header>
  <div class="kicker">Hawks Value Lab · Market watch</div>
  <h1>Where Atlanta could add talent before the deadline and next summer</h1>
  <p class="lede">The same production and contract-value model, turned into options: positional needs, trade constructions that work on salary for both teams, the best-value 2027 free agents, and veterans who fit the buyout profile. Public data only, through {{PULLED}}.</p>
</header>

<div class="tiles">
  <div class="tile"><div class="v">{{EXP_TOTAL}}</div><div class="l">Hawks expiring salary to trade with ({{EXP_NAMES}})</div></div>
  <div class="tile"><div class="v">{{WEAK}}</div><div class="l">biggest positional gap vs. top 8 ({{WEAK_GAP}} production/game)</div></div>
  <div class="tile"><div class="v">{{COMMITTED}}</div><div class="l">Hawks salary already committed for 2027-28</div></div>
  <div class="tile"><div class="v">{{NBO}}</div><div class="l">veterans fitting the buyout profile</div></div>
</div>

<section id="positions">
  <div class="step">1 · Needs by position</div>
  <h2>Where the Hawks' production comes from, and where it doesn't</h2>
  <p class="takeaway">{{TK_POS}}</p>
  <div class="legend"><span><i style="background:var(--accent)"></i>Hawks</span><span><i style="background:#5f6670"></i>Top-8 team average</span></div>
  <div class="chart" style="height:260px"><canvas id="pos" role="img" aria-label="Production per game by position group, Hawks vs. top-8 team average. The table below lists the values."></canvas></div>
  <div class="scroll"><table>
    <thead><tr><th>Group</th><th class=n>Hawks</th><th class=n>Top-8 avg</th><th class=n>Gap</th><th class=n>Hawks rank</th><th>Who (production/game)</th></tr></thead>
    <tbody>{{POS_ROWS}}</tbody></table></div>
  <p class="note">Sum of rated players' production by Basketball-Reference position: guards = PG/SG, wings = SF, forwards = PF, centers = C. Positions are fluid; this is a rough map, not a depth chart.</p>
</section>

<section id="trades">
  <div class="step">2 · Trade ideas</div>
  <h2>Five constructions that work on salary for both teams</h2>
  <p class="takeaway">{{TK_TRADES}}</p>
  <ol class="cards">{{CARDS}}</ol>
  <details><summary>How these are built, and what they ignore</summary>
  <p>Targets: rated players on teams outside the top 8 by net rating, at least $5M in salary, not more than $3M overpaid, not a top-25 producer and not on a rookie deal, who fit Atlanta's statistical gaps or play a position where the Hawks trail. Outgoing salary comes only from Hawks veterans; {{UNTOUCH}} and the Hawks' recent draft picks are never offered. Every package clears a simplified 125% + $250K salary rule for both teams (or fits under the partner's cap), and keeps Atlanta under the first apron. "Why them" is either more than $1M of future guaranteed salary cleared, or a Hawks player at the 55th percentile or better for one of the partner's own three biggest gaps; ideas with neither are flagged as likely needing a pick. These ideas don't model draft picks, base-year compensation, restrictions on recently signed or recently traded players, or what any team actually wants. They're conversation starters, not rumors.</p></details>
</section>

<section id="fa">
  <div class="step">3 · 2027 free agents</div>
  <h2>Best production among contracts that end this season</h2>
  <p class="takeaway">{{TK_FA}}</p>
  <div class="scroll"><table>
    <thead><tr><th>Player</th><th>Team</th><th class=n>Age</th><th>Pos</th><th class=n>2026-27 salary</th><th class=n>Production</th><th class=n>Market value</th><th class=n>ATL fit</th><th>Status</th></tr></thead>
    <tbody>{{FA_ROWS}}</tbody></table></div>
  <p class="note">"Expiring" = no 2027-28 salary in the public contracts table. That table doesn't separate player and team options cleanly, so a player with a 2027-28 option may be missing here. *RFA = still on a rookie deal, so likely restricted. Market value is what the league typically pays for this production, not a contract prediction. ATL fit = average percentile on the stats tied to Atlanta's three biggest gaps.</p>
</section>

<section id="buyouts">
  <div class="step">4 · Buyout watch</div>
  <h2>Veterans who fit the usual buyout profile</h2>
  <p class="takeaway">{{TK_BO}}</p>
  <div class="scroll"><table>
    <thead><tr><th>Player</th><th>Team</th><th class=n>Age</th><th>Pos</th><th class=n>Salary</th><th class=n>Min/game</th><th class=n>2025-26 production</th></tr></thead>
    <tbody>{{BO_ROWS}}</tbody></table></div>
  <p class="note">Profile: age 28+, on one of the ten worst records ({{SELLERS}}), contract ending this season (or next season not guaranteed), minutes down 25%+ from last season, and above replacement level last season. A player must be waived by March 1 to be playoff-eligible with a new team. The Hawks are below the first apron, so the rule barring apron teams from signing bought-out players above the mid-level doesn't apply. They would need an open roster spot.</p>
</section>

<footer>Same data, model and caveats as the <a href="index.html">main page</a>; full write-up in <a href="{{REPO}}/blob/main/METHODOLOGY.md">METHODOLOGY.md</a>. Independent public-data project by Aristides Ramos. Not affiliated with the Atlanta Hawks or the NBA, and it uses no team data.</footer>
</div>
<script>{{CHARTJS}}</script>
<script>
const D = {{DATA}};
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const ACC = css('--accent'), INK = css('--ink'), INK2 = css('--ink2'), LINE = css('--line'), REF = '#5f6670';
Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
Chart.defaults.font.size = 12; Chart.defaults.color = INK2;
const grid = {color: LINE, lineWidth: 1, drawTicks: false};
const vals = {id: 'vals', afterDatasetsDraw(c) {
  const ctx = c.ctx; ctx.save(); ctx.font = '600 11px ' + Chart.defaults.font.family; ctx.fillStyle = INK; ctx.textBaseline = 'middle';
  c.data.datasets.forEach((ds, di) => c.getDatasetMeta(di).data.forEach((b, i) => {
    const v = ds.data[i]; ctx.textAlign = v >= 0 ? 'left' : 'right'; ctx.fillText(v.toFixed(1), b.x + (v >= 0 ? 5 : -5), b.y);
  })); ctx.restore();
}};
new Chart(document.getElementById('pos'), {
  type: 'bar',
  data: {labels: D.pos.map(p => p.g), datasets: [
    {label: 'Hawks', data: D.pos.map(p => p.h), backgroundColor: ACC, borderRadius: 4, borderSkipped: 'start', maxBarThickness: 16, barPercentage: .9, categoryPercentage: .7},
    {label: 'Top-8 average', data: D.pos.map(p => p.t), backgroundColor: REF, borderRadius: 4, borderSkipped: 'start', maxBarThickness: 16, barPercentage: .9, categoryPercentage: .7}]},
  options: {indexAxis: 'y', maintainAspectRatio: false, animation: false, layout: {padding: {right: 36}},
    plugins: {legend: {display: false}, tooltip: {backgroundColor: '#16181b', padding: 10, cornerRadius: 6,
      callbacks: {label: i => `${i.dataset.label}: ${i.raw.toFixed(1)} production/game`}}},
    scales: {x: {grid, border: {display: false}, title: {display: true, text: 'Production per game (pts above replacement)'}},
             y: {grid: {display: false}, border: {display: false}, ticks: {color: INK}}}},
  plugins: [vals]
});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    build()
