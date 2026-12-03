"""Generate a self-contained dashboard (data/dashboard.html) from the SQLite database.

Usage: python build_dashboard.py
"""
import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "news.db"
OUT = ROOT / "data" / "dashboard.html"

TEMPLATE = r"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Search Radar</title>
<style>
:root{
  --bg:#f4f6fa; --surface:#ffffff; --surface-2:#f8fafc; --ink:#0f172a; --ink-2:#334155; --muted:#5b6679;
  --line:#e2e8f0; --focus:#1d4ed8;
  --search:#1e40af; --search-soft:#e8eefc; --search-ink:#1e3a8a;
  --ai:#6d28d9; --ai-soft:#f0eafd; --ai-ink:#5b21b6;
  --warn:#b45309; --warn-soft:#fef3e2;
  --shadow:0 1px 2px rgba(15,23,42,.05),0 4px 14px rgba(15,23,42,.05);
  --r:14px;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#0b1020; --surface:#131a2b; --surface-2:#18213a; --ink:#e8edf6; --ink-2:#c3cde0; --muted:#97a3ba;
    --line:#26314d; --focus:#8fb0ff;
    --search:#8fb0ff; --search-soft:#1a2748; --search-ink:#b9ccff;
    --ai:#b79cff; --ai-soft:#251b45; --ai-ink:#d3c2ff;
    --warn:#f2b45f; --warn-soft:#3a2a12;
    --shadow:0 1px 2px rgba(0,0,0,.4),0 6px 18px rgba(0,0,0,.25);
  }
}
:root[data-theme="dark"]{
  --bg:#0b1020; --surface:#131a2b; --surface-2:#18213a; --ink:#e8edf6; --ink-2:#c3cde0; --muted:#97a3ba;
  --line:#26314d; --focus:#8fb0ff;
  --search:#8fb0ff; --search-soft:#1a2748; --search-ink:#b9ccff;
  --ai:#b79cff; --ai-soft:#251b45; --ai-ink:#d3c2ff;
  --warn:#f2b45f; --warn-soft:#3a2a12;
  --shadow:0 1px 2px rgba(0,0,0,.4),0 6px 18px rgba(0,0,0,.25);
}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:76px}
body{margin:0;background:var(--bg);color:var(--ink);
  font:15px/1.6 "Segoe UI",system-ui,-apple-system,"Noto Sans TC","Microsoft JhengHei","PingFang TC",sans-serif;
  -webkit-font-smoothing:antialiased}
.wrap{max-width:1240px;margin:0 auto;padding:0 20px 80px}
svg.i{width:18px;height:18px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
button{font:inherit;color:inherit}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px;border-radius:8px}

/* language visibility */
body[data-lang="zh"] .en{display:none}
body[data-lang="en"] .zh{display:none}
body[data-lang="both"] .en.sub{display:block;color:var(--muted);font-weight:400}
body[data-lang="both"] .zh+.en:not(.sub){margin-left:.4em;color:var(--muted);font-weight:400}

h1 .en.sub,.sec-head h2 .en.sub{font-size:.62em;font-weight:500;margin-top:2px}
.sum.en,.why .en,.card h4 .en{margin-left:0!important}
.open{white-space:nowrap}
.foot{flex-wrap:wrap;gap:4px 12px}

/* top bar */
.bar{position:sticky;top:0;z-index:30;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(10px);
  border-bottom:1px solid var(--line)}
.bar-in{max-width:1240px;margin:0 auto;padding:10px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;letter-spacing:.2px;margin-right:auto}
.logo{width:32px;height:32px;border-radius:9px;display:grid;place-items:center;color:#fff;
  background:linear-gradient(135deg,#1e40af,#6d28d9)}
.logo svg{width:18px;height:18px}
.nav{display:flex;gap:4px}
.nav a{display:flex;align-items:center;gap:6px;padding:8px 12px;border-radius:10px;color:var(--ink-2);text-decoration:none;font-weight:600;font-size:14px;min-height:40px}
.nav a:hover{background:var(--surface)}
.seg{display:inline-flex;background:var(--surface);border:1px solid var(--line);border-radius:11px;padding:3px}
.seg button{border:0;background:transparent;padding:6px 12px;border-radius:8px;cursor:pointer;font-size:13px;font-weight:600;color:var(--muted);min-height:34px;transition:background .18s,color .18s}
.seg button[aria-pressed="true"]{background:var(--ink);color:var(--bg)}
.icon-btn{display:grid;place-items:center;width:40px;height:40px;border-radius:11px;border:1px solid var(--line);background:var(--surface);cursor:pointer;color:var(--ink-2)}
.icon-btn:hover{border-color:var(--muted)}

/* hero */
.hero{padding:26px 0 8px;display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:12px}
h1{margin:0;font-size:26px;line-height:1.25;letter-spacing:.2px}
.stamp{color:var(--muted);font-size:13px}
.notice{display:flex;gap:10px;align-items:flex-start;background:var(--warn-soft);color:var(--ink);border:1px solid color-mix(in srgb,var(--warn) 35%,transparent);
  border-radius:12px;padding:12px 14px;font-size:13.5px;margin:14px 0 0}
.notice[hidden]{display:none}
.notice svg{color:var(--warn);margin-top:2px}

.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:18px 0 22px}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:16px 18px;box-shadow:var(--shadow)}
.kpi .n{font-size:30px;font-weight:700;line-height:1.1;font-variant-numeric:tabular-nums}
.kpi .l{color:var(--muted);font-size:13px;margin-top:6px}
.kpi.s .n{color:var(--search)} .kpi.a .n{color:var(--ai)}

/* toolbar */
.tools{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:22px}
.search{flex:1;min-width:220px;position:relative}
.search svg{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)}
.search input{width:100%;height:44px;border-radius:12px;border:1px solid var(--line);background:var(--surface);color:var(--ink);padding:0 14px 0 40px;font:inherit}
.search input::placeholder{color:var(--muted)}
select{height:44px;border-radius:12px;border:1px solid var(--line);background:var(--surface);color:var(--ink);padding:0 12px;font:inherit;cursor:pointer}

/* trends */
.trends{display:grid;grid-template-columns:2fr 1.4fr;gap:14px;margin-bottom:34px}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:18px;box-shadow:var(--shadow)}
.panel h3{margin:0 0 12px;font-size:14px;font-weight:700;display:flex;align-items:center;gap:8px;color:var(--ink-2)}
.days{display:flex;align-items:flex-end;gap:10px;height:150px}
.day{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:4px;height:100%;font-size:12px;color:var(--muted)}
.stack{width:100%;max-width:56px;display:flex;flex-direction:column;justify-content:flex-end;border-radius:6px 6px 2px 2px;overflow:hidden}
.stack i{display:block;transition:height .35s ease}
.stack .s{background:var(--search)} .stack .a{background:var(--ai)}
.day b{color:var(--ink);font-variant-numeric:tabular-nums;font-size:12px}
.day{cursor:default;border-radius:8px;transition:opacity .15s}
.day:hover .stack,.day:focus-visible .stack{filter:brightness(1.12);box-shadow:0 0 0 2px var(--surface),0 0 0 4px var(--muted)}
.tip{position:fixed;z-index:60;pointer-events:none;opacity:0;transform:translate(-50%,4px);transition:opacity .12s,transform .12s;
  background:var(--ink);color:var(--bg);border-radius:10px;padding:9px 12px;min-width:150px;font-size:12.5px;line-height:1.5;
  box-shadow:0 8px 24px rgba(0,0,0,.28)}
.tip.on{opacity:1;transform:translate(-50%,0)}
.tip::after{content:"";position:absolute;left:50%;bottom:-5px;width:10px;height:10px;background:inherit;transform:translateX(-50%) rotate(45deg);border-radius:2px}
.tip .th{font-weight:700;margin-bottom:4px;font-size:13px}
.tip .tr{display:flex;align-items:center;gap:8px}
.tip .tr i{width:9px;height:9px;border-radius:3px;display:inline-block}
.tip .tr b{margin-left:auto;font-variant-numeric:tabular-nums;padding-left:14px}
.tip .tt{border-top:1px solid color-mix(in srgb,var(--bg) 30%,transparent);margin-top:5px;padding-top:5px;opacity:.85}
.legend{display:flex;gap:14px;margin-top:10px;font-size:12.5px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{width:10px;height:10px;border-radius:3px;display:inline-block}
.kw{display:flex;flex-direction:column;gap:6px}
.kwrow{display:grid;grid-template-columns:110px 1fr 28px;gap:8px;align-items:center;font-size:13px;background:none;border:0;padding:3px 0;cursor:pointer;text-align:left;border-radius:6px}
.kwrow:hover .kwl{color:var(--search)}
.kwl{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kwt{height:8px;border-radius:5px;background:var(--search-soft);overflow:hidden}
.kwt i{display:block;height:100%;background:var(--search);border-radius:5px}
.kwn{text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}

/* sections */
section.sec{margin-bottom:44px}
.sec-head{display:flex;flex-wrap:wrap;align-items:center;gap:14px;margin-bottom:14px;padding-left:16px;border-left:5px solid var(--c)}
.sec.s{--c:var(--search);--soft:var(--search-soft);--cink:var(--search-ink)}
.sec.a{--c:var(--ai);--soft:var(--ai-soft);--cink:var(--ai-ink)}
.sec-head h2{margin:0;font-size:21px;line-height:1.25}
.sec-head p{margin:2px 0 0;color:var(--muted);font-size:13.5px}
.sec-head .ct{margin-left:auto;font-size:13px;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
.chip{display:inline-flex;align-items:center;gap:7px;min-height:40px;padding:0 14px;border-radius:999px;border:1px solid var(--line);
  background:var(--surface);cursor:pointer;font-size:13.5px;font-weight:600;color:var(--ink-2);transition:background .18s,border-color .18s}
.chip:hover{border-color:var(--c)}
.chip[aria-pressed="true"]{background:var(--c);border-color:var(--c);color:#fff}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]) .chip[aria-pressed="true"]{color:#0b1020}}
:root[data-theme="dark"] .chip[aria-pressed="true"]{color:#0b1020}
.chip .cn{font-size:12px;font-weight:700;background:var(--soft);color:var(--cink);border-radius:999px;padding:0 7px;min-width:22px;text-align:center}
.chip[aria-pressed="true"] .cn{background:rgba(255,255,255,.22);color:inherit}

.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:14px}
.card{background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--c);border-radius:var(--r);padding:16px 18px;
  box-shadow:var(--shadow);display:flex;flex-direction:column;gap:8px;transition:transform .18s,box-shadow .18s}
.card:hover{transform:translateY(-2px)}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:12.5px;color:var(--muted)}
.tag{background:var(--soft);color:var(--cink);font-weight:700;border-radius:6px;padding:2px 8px;font-size:12px}
.meter{display:inline-flex;align-items:center;gap:6px;margin-left:auto;font-weight:700;color:var(--ink-2);font-variant-numeric:tabular-nums}
.pips{display:inline-flex;gap:2px}
.pips i{width:6px;height:12px;border-radius:2px;background:var(--line)}
.pips i.on{background:var(--c)}
.card h4{margin:0;font-size:16px;line-height:1.4}
.card h4 a{color:var(--ink);text-decoration:none}
.card h4 a:hover{color:var(--c);text-decoration:underline}
.card h4 .en{font-size:13.5px;margin-top:2px;font-weight:500}
.sum{font-size:14px;color:var(--ink-2);margin:0}
.sum.en{color:var(--muted);font-size:13.5px}
.why{display:flex;gap:8px;background:var(--soft);border-radius:10px;padding:9px 11px;font-size:13.5px;color:var(--ink)}
.why svg{color:var(--c);margin-top:3px}
.why div{flex:1}
.why .en{color:var(--muted);font-size:13px;margin-top:2px}
.foot{display:flex;align-items:center;justify-content:space-between;margin-top:auto;padding-top:4px;font-size:12.5px;color:var(--muted)}
.open{display:inline-flex;align-items:center;gap:6px;color:var(--c);font-weight:700;text-decoration:none;min-height:36px}
.open:hover{text-decoration:underline}
.more{display:block;margin:16px auto 0;min-height:44px;padding:0 22px;border-radius:12px;border:1px solid var(--line);background:var(--surface);cursor:pointer;font-weight:600}
.more:hover{border-color:var(--c)}

/* daily volume chart (svg) */
.chart-sum{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:12.5px;color:var(--muted);margin:0 0 6px}
.chart-sum b{color:var(--ink);font-variant-numeric:tabular-nums;font-weight:700}
.chart-sum .sw{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:5px;vertical-align:0}
.chartbox{position:relative;height:250px}
.chartbox svg{display:block;overflow:visible}
.chartbox .gl{stroke:var(--line);stroke-width:1;stroke-dasharray:3 4}
.chartbox .gl.g0{stroke-dasharray:none;stroke:color-mix(in srgb,var(--muted) 45%,transparent)}
.chartbox .ytick,.chartbox .xtick{fill:var(--muted);font-size:11px;font-variant-numeric:tabular-nums}
.chartbox .bs{fill:var(--search)}
.chartbox .ba{fill:var(--ai)}
.chartbox .hl{fill:var(--ink);opacity:0;transition:opacity .12s}
.chartbox .hl.on{opacity:.07}
.chartbox .ma{fill:none;stroke:var(--warn);stroke-width:2;stroke-dasharray:5 4;stroke-linejoin:round;stroke-linecap:round;pointer-events:none}
.chartbox .hit{fill:transparent;cursor:pointer;outline:none}
.ctip{position:absolute;left:0;top:0;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:10px 12px;
  box-shadow:0 12px 30px rgba(15,23,42,.18);font-size:12.5px;line-height:1.55;min-width:180px;opacity:0;transform:translateY(4px);transition:opacity .12s,transform .12s;z-index:5}
.ctip.on{opacity:1;transform:none}
.ctip .th{font-weight:700;margin-bottom:4px}
.ctip .th .en{color:var(--muted);font-weight:500;margin-left:6px}
.ctip .tr{display:flex;align-items:center;gap:8px}
.ctip .tr i{width:9px;height:9px;border-radius:3px;display:inline-block}
.ctip .tr .en{color:var(--muted)}
.ctip .tr b{margin-left:auto;padding-left:16px;font-variant-numeric:tabular-nums}
.ctip .tt{border-top:1px solid var(--line);margin-top:5px;padding-top:5px}
.legend .lg-ma{width:16px;height:0;border-top:2px dashed var(--warn);border-radius:0;display:inline-block}
#maLegend[hidden]{display:none}
@media (max-width:480px){.chartbox{height:210px}}
/* chart window */
.tseg{margin-left:auto;display:inline-flex;background:var(--surface-2);border:1px solid var(--line);border-radius:9px;padding:2px}
.tseg button{border:0;background:transparent;padding:4px 10px;border-radius:7px;font-size:12px;font-weight:700;color:var(--muted);cursor:pointer;min-height:30px;white-space:nowrap}
.tseg button[aria-pressed="true"]{background:var(--ink);color:var(--bg)}
.days.dense{gap:3px}
.days.dense .day b{display:none}
.days.dense .day span{font-size:10.5px;white-space:nowrap}
.days.dense .stack{max-width:none}
/* archive bar */
.archive{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:0 0 14px;padding:10px 14px;background:var(--surface);border:1px dashed var(--line);border-radius:12px}
.archive[hidden]{display:none}
.archive .al{font-weight:700;font-size:13px;color:var(--ink-2)}
.archive .an{font-size:12px;color:var(--muted);margin-left:auto}
.archbtn:disabled{opacity:.75;cursor:default}
/* per-section date filter */
.chip-label{display:inline-flex;align-items:center;font-size:12.5px;font-weight:700;color:var(--muted);min-width:34px}
.chips.dates{margin-bottom:10px}
.dsep{grid-column:1/-1;display:flex;align-items:center;gap:10px;font-weight:700;font-size:14px;color:var(--cink);padding:8px 2px 4px;border-bottom:2px solid var(--c);margin-top:6px}
.dsep:first-child{margin-top:0}
.dsep .dn{font-size:12px;background:var(--soft);color:var(--cink);border-radius:999px;padding:0 8px}
.datepick{display:inline-flex;align-items:center;gap:8px;font-size:12.5px;font-weight:700;color:var(--muted);margin-left:4px}
.datepick input{height:40px;border-radius:10px;border:1px solid var(--line);background:var(--surface);color:var(--ink);padding:0 10px;font:inherit;font-size:13px;cursor:pointer;color-scheme:light dark}
.chips.dates .datepick{flex:none}
.sec-sort{height:40px;border-radius:10px;font-size:13px;border:1px solid var(--line);background:var(--surface);color:var(--ink);padding:0 10px;cursor:pointer}
@media (max-width:640px){
  .chips.dates{flex-wrap:nowrap;overflow-x:auto;padding-bottom:6px;scrollbar-width:thin}
  .chips.dates .chip,.chips.dates .chip-label{flex:none}
  .sec-head .ct{margin-left:0}
  .sec-sort{width:100%}
}
/* two-section insights */
.isec{margin-bottom:28px}
.isec.s{--c:var(--search);--soft:var(--search-soft);--cink:var(--search-ink)}
.isec.a{--c:var(--ai);--soft:var(--ai-soft);--cink:var(--ai-ink)}
.ihead{background:var(--soft);border:1px solid var(--line);border-left:6px solid var(--c);border-radius:var(--r);padding:18px 22px;margin-bottom:14px}
.ilabel{display:flex;align-items:center;flex-wrap:wrap;gap:8px;font-size:13px;font-weight:800;color:var(--cink);letter-spacing:.3px;margin-bottom:8px}
.ilabel .idesc{font-weight:500;color:var(--muted);margin-left:6px}
.ihead h3{margin:0 0 10px;font-size:18px;line-height:1.5}
.ihead h3 .en{font-size:14.5px;margin-top:3px}
.ov p{margin:0 0 8px;font-size:14.5px;line-height:1.75;color:var(--ink)}
.ov p.en{color:var(--ink-2);font-size:14px}
details.srcs{margin-top:14px}
details.srcs summary{cursor:pointer;font-size:13px;font-weight:700;color:var(--muted);padding:8px 0;min-height:40px;list-style:revert}
details.srcs summary:hover{color:var(--ink)}
details.srcs ol{margin-top:8px}
/* refresh */
.rbtn{display:inline-flex;align-items:center;gap:8px;height:40px;padding:0 14px;border-radius:11px;border:1px solid var(--ink);background:var(--ink);color:var(--bg);font-weight:700;font-size:13.5px;cursor:pointer;white-space:nowrap}
.rbtn:hover{filter:brightness(1.15)}
.rbtn:disabled{opacity:.7;cursor:progress}
.rbtn.spin svg{animation:spin 1s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion: reduce){.rbtn.spin svg{animation:none}}
.pop{position:absolute;top:calc(100% + 8px);right:20px;width:min(400px,calc(100vw - 32px));background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:0 14px 40px rgba(0,0,0,.28);z-index:50;max-height:calc(100vh - 90px);overflow:auto}
.pop[hidden]{display:none}
.pop h3{margin:0 0 8px;font-size:15px}
.pop p{margin:0 0 8px;font-size:13px;color:var(--ink-2);line-height:1.6}
.pop p.en,.pop .sub{color:var(--muted)}
.pop .steps{margin:8px 0 12px;padding-left:20px;font-size:13px;color:var(--ink-2);line-height:1.6}
.pop .steps li{margin-bottom:6px}
.pop a{color:var(--search)}
.pop input{width:100%;height:42px;border-radius:10px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink);padding:0 12px;font:inherit}
.pop-act{display:flex;align-items:center;gap:8px;margin:10px 0}
.btn1,.btn2{height:38px;padding:0 16px;border-radius:10px;font-weight:700;cursor:pointer;border:1px solid var(--line)}
.btn1{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.btn2{background:var(--surface);color:var(--ink)}
.tokstate{font-size:12.5px;color:var(--muted)}
.pop .fine{font-size:12px;color:var(--muted);margin:6px 0 0}
.toast{position:fixed;left:50%;bottom:26px;transform:translate(-50%,16px);z-index:70;max-width:min(560px,calc(100vw - 32px));background:var(--ink);color:var(--bg);padding:12px 16px;border-radius:12px;font-size:13.5px;line-height:1.55;box-shadow:0 10px 30px rgba(0,0,0,.3);opacity:0;visibility:hidden;transition:opacity .2s,transform .2s,visibility .2s}
.toast.show{opacity:1;visibility:visible;transform:translate(-50%,0)}
.toast .en{opacity:.8;font-size:12.5px}
@media (max-width:480px){.rbtn .lbl{display:none}.pop{right:16px}}
/* back to top */
.totop{position:fixed;right:20px;bottom:24px;z-index:40;width:48px;height:48px;border-radius:50%;border:1px solid var(--line);
  background:var(--ink);color:var(--bg);display:grid;place-items:center;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.25);
  opacity:0;visibility:hidden;transform:translateY(10px);transition:opacity .2s,transform .2s,visibility .2s}
.totop.show{opacity:1;visibility:visible;transform:none}
.totop:hover{filter:brightness(1.15)}
.totop svg{width:22px;height:22px}
@media (max-width:480px){.totop{right:14px;bottom:16px}}

/* insights */
.ins{--c:var(--ink-2);--soft:var(--surface-2);--cink:var(--ink-2)}
.ins-top{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-bottom:14px}
.ins-top .seg button{min-height:38px;padding:6px 16px}
.ins-meta{color:var(--muted);font-size:12.5px;margin-left:auto}
.ins-head{background:linear-gradient(135deg,var(--search-soft),var(--ai-soft));border:1px solid var(--line);border-radius:var(--r);padding:18px 20px;margin-bottom:14px}
.ins-head h3{margin:0;font-size:18px;line-height:1.45}
.ins-head .en{font-size:14.5px;margin-top:4px}
.ins-cols{display:grid;grid-template-columns:1.6fr 1fr;gap:14px;align-items:start}
.sub-h{margin:0 0 10px;font-size:13px;font-weight:700;letter-spacing:.3px;color:var(--muted);text-transform:uppercase}
.tcs{display:grid;gap:12px}
.tc{background:var(--surface);border:1px solid var(--line);border-left:5px solid var(--c);border-radius:var(--r);padding:15px 18px;box-shadow:var(--shadow)}
.tc.s{--c:var(--search);--soft:var(--search-soft);--cink:var(--search-ink)}
.tc.a{--c:var(--ai);--soft:var(--ai-soft);--cink:var(--ai-ink)}
.tc h4{margin:6px 0 6px;font-size:15.5px;line-height:1.45}
.tc h4 .en{font-size:13.5px;font-weight:500;color:var(--muted)}
.tc p{margin:0 0 6px;font-size:14px;color:var(--ink-2)}
.tc p.en{color:var(--muted);font-size:13.5px}
.refs{display:inline-flex;flex-wrap:wrap;gap:4px;margin-top:4px}
.ref{display:inline-grid;place-items:center;min-width:26px;height:24px;padding:0 6px;border-radius:7px;background:var(--soft);color:var(--cink);
  font-size:12px;font-weight:700;text-decoration:none;border:1px solid transparent}
.ref:hover{border-color:var(--c)}
.il{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.il li{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;font-size:14px}
.il li .en{color:var(--muted);font-size:13.5px;margin-top:3px}
.il.act li{border-left:4px solid var(--warn)}
.srcs{margin-top:18px}
.srcs ol{margin:0;padding:0;list-style:none;display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:8px}
.srcs li{display:flex;gap:10px;align-items:flex-start;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:9px 12px;font-size:13px}
.srcs li b{flex:none;min-width:26px;text-align:center;background:var(--surface-2);border-radius:6px;padding:1px 4px;color:var(--ink-2)}
.srcs a{color:var(--ink);text-decoration:none}
.srcs a:hover{text-decoration:underline;color:var(--search)}
.srcs small{display:block;color:var(--muted)}
@media (max-width:900px){.ins-cols{grid-template-columns:1fr}.ins-meta{margin-left:0;width:100%}}
.empty{grid-column:1/-1;text-align:center;color:var(--muted);padding:34px 0;border:1px dashed var(--line);border-radius:var(--r)}
footer{color:var(--muted);font-size:12.5px;text-align:center;margin-top:20px}

@media (max-width:900px){.trends{grid-template-columns:1fr}.nav{display:none}}
@media (max-width:480px){
  .wrap,.bar-in{padding-left:16px;padding-right:16px}
  .cards{grid-template-columns:1fr}
  h1{font-size:22px}
  .kwrow{grid-template-columns:90px 1fr 26px}
}
@media (prefers-reduced-motion: reduce){*{transition:none!important;scroll-behavior:auto!important}}
</style>
</head>
<body data-lang="both">
<svg width="0" height="0" style="position:absolute" aria-hidden="true">
  <symbol id="i-search" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></symbol>
  <symbol id="i-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></symbol>
  <symbol id="i-radar" viewBox="0 0 24 24"><path d="M19.1 4.9A10 10 0 1 0 22 12"/><path d="M15.5 8.5A5 5 0 1 0 17 12"/><path d="M12 12 19 5"/><circle cx="12" cy="12" r="1"/></symbol>
  <symbol id="i-link" viewBox="0 0 24 24"><path d="M7 17 17 7M8 7h9v9"/></symbol>
  <symbol id="i-bulb" viewBox="0 0 24 24"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.2 1 2V17h6v-.3c0-.8.4-1.5 1-2A7 7 0 0 0 12 2Z"/></symbol>
  <symbol id="i-alert" viewBox="0 0 24 24"><path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/></symbol>
  <symbol id="i-chart" viewBox="0 0 24 24"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/></symbol>
  <symbol id="i-cpu" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/></symbol>
  <symbol id="i-up" viewBox="0 0 24 24"><path d="M12 19V5M5 12l7-7 7 7"/></symbol>
  <symbol id="i-refresh" viewBox="0 0 24 24"><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5M3 21v-5h5"/></symbol>
  <symbol id="i-gear" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/></symbol>
  <symbol id="i-globe" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20"/></symbol>
</svg>

<header class="bar">
  <div class="bar-in">
    <div class="brand"><span class="logo"><svg class="i"><use href="#i-radar"/></svg></span>
      <span>AI Search Radar</span></div>
    <nav class="nav" aria-label="Sections">
      <a href="#insights"><svg class="i"><use href="#i-bulb"/></svg><span class="zh">洞察</span><span class="en">Insights</span></a>
      <a href="#search"><svg class="i"><use href="#i-globe"/></svg><span class="zh">搜尋能見度</span><span class="en">Search</span></a>
      <a href="#ai"><svg class="i"><use href="#i-cpu"/></svg><span class="zh">AI 動態</span><span class="en">AI News</span></a>
    </nav>
    <div class="seg" role="group" aria-label="Language">
      <button data-l="both" aria-pressed="true">中 / EN</button>
      <button data-l="zh" aria-pressed="false">中文</button>
      <button data-l="en" aria-pressed="false">EN</button>
    </div>
    <button class="rbtn" id="refresh" aria-label="Refresh / 更新"><svg class="i"><use href="#i-refresh"/></svg><span class="lbl"><span class="zh">更新</span><span class="en">Refresh</span></span></button>
    <button class="icon-btn" id="rset" aria-label="Update settings / 更新設定" aria-expanded="false" title="更新設定 Update settings"><svg class="i"><use href="#i-gear"/></svg></button>
    <button class="icon-btn" id="theme" aria-label="Toggle theme"><svg class="i"><use href="#i-sun"/></svg></button>
  </div>
  <div class="pop" id="pop" hidden role="dialog" aria-label="Update settings">
    <h3><span class="zh">立即更新設定</span><span class="en sub">Update on demand</span></h3>
    <p class="zh">「更新」按鈕預設只會重新載入網站上最新的資料。若要按下去就立刻抓取新聞並重新分析，需要一組只能操作這個 repo 的 GitHub 權杖。</p>
    <p class="en">By default Refresh only reloads the latest published data. To also collect and analyze new news on click, add a GitHub token that can only run this repo's workflow.</p>
    <ol class="steps">
      <li><span class="zh">開啟 <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">建立細粒度權杖</a>，Repository access 只選這個 repo。</span><span class="en sub">Open the fine-grained token page and select only this repository.</span></li>
      <li><span class="zh">Repository permissions → <b>Actions: Read and write</b>，其餘都不要勾。</span><span class="en sub">Repository permissions: Actions = Read and write, nothing else.</span></li>
      <li><span class="zh">把產生的權杖貼在下面並儲存。</span><span class="en sub">Paste the token below and save.</span></li>
    </ol>
    <input id="tok" type="password" autocomplete="off" spellcheck="false" placeholder="github_pat_..." aria-label="GitHub token">
    <div class="pop-act"><button class="btn1" id="tokSave"><span class="zh">儲存</span><span class="en">Save</span></button><button class="btn2" id="tokClear"><span class="zh">清除</span><span class="en">Clear</span></button><span id="tokState" class="tokstate"></span></div>
    <p class="fine"><span class="zh">權杖只存在這個瀏覽器的 localStorage，只會傳給 api.github.com，不會寫進網站或 repo。可隨時在 GitHub 撤銷。</span><span class="en sub">The token stays in this browser's localStorage, is only sent to api.github.com, and is never written to the site or repo. Revoke it on GitHub any time.</span></p>
  </div>
</header>

<main class="wrap">
  <div class="hero">
    <div>
      <h1><span class="zh">AI 與搜尋能見度情報</span><span class="en sub">AI &amp; Search Visibility Intelligence</span></h1>
    </div>
    <div class="stamp"><span class="zh">更新時間</span><span class="en"> Updated</span> · <span id="stamp">__GENERATED__</span></div>
  </div>
  <div class="notice" id="notice" hidden>
    <svg class="i"><use href="#i-alert"/></svg>
    <div id="noticeText"></div>
  </div>

  <div class="kpis" id="kpis"></div>

  <div class="archive" id="archiveBar" hidden></div>

  <div class="tools">
    <label class="search"><svg class="i"><use href="#i-search"/></svg>
      <input id="q" type="search" placeholder="搜尋標題、內容、網址或來源 Search title, text, URL or source…" aria-label="Search">
    </label>
    <select id="range" aria-label="Overview date range" title="整體範圍：統計卡、圖表與各區塊的「範圍內」 / Overview range, also used by each section's In range">
      <option value="1">24h</option><option value="3" selected>3d</option><option value="7">7d</option><option value="0">All</option>
    </select>
    <select id="minscore" aria-label="Minimum score">
      <option value="0">Score ≥ 0</option><option value="5">Score ≥ 5</option><option value="7">Score ≥ 7</option>
    </select>
  </div>

  <div class="trends">
    <div class="panel">
      <h3><svg class="i"><use href="#i-chart"/></svg><span class="zh">每日新增</span><span class="en">Daily volume</span><span class="tseg" role="group" aria-label="Window"><button data-t="7" aria-pressed="false">7天 7d</button><button data-t="30" aria-pressed="false">30天 30d</button><button data-t="all" aria-pressed="true">全部 All</button></span></h3>
      <div class="chart-sum" id="chartSum"></div>
      <div class="chartbox" id="days"></div>
      <div class="legend">
        <span><i style="background:var(--search)"></i><span class="zh">搜尋能見度</span><span class="en">Search</span></span>
        <span><i style="background:var(--ai)"></i><span class="zh">AI 動態</span><span class="en">AI News</span></span>
        <span id="maLegend"><i class="lg-ma"></i><span class="zh">7 日平均（合計）</span><span class="en">7-day average (total)</span></span>
      </div>
    </div>
    <div class="panel">
      <h3><svg class="i"><use href="#i-search"/></svg><span class="zh">熱門關鍵字（點擊搜尋）</span><span class="en">Top keywords</span><span class="tseg" role="group" aria-label="Window"><button data-t="7" aria-pressed="false">7天 7d</button><button data-t="30" aria-pressed="false">30天 30d</button><button data-t="all" aria-pressed="true">全部 All</button></span></h3>
      <div class="kw" id="kw"></div>
    </div>
  </div>

  <section class="sec ins" id="insights" aria-labelledby="h-ins">
    <div class="sec-head" style="--c:var(--ink-2)"><div>
      <h2 id="h-ins"><span class="zh">洞察摘要</span><span class="en sub">Insights &amp; Trends</span></h2>
      <p><span class="zh">每日 · 每週 · 每月趨勢，附來源編號</span><span class="en"> Daily · Weekly · Monthly, with numbered sources</span></p></div></div>
    <div class="ins-top">
      <div class="seg" role="group" aria-label="Period" id="insTabs">
        <button data-p="daily" aria-pressed="true"><span class="zh">每日</span><span class="en">Daily</span></button>
        <button data-p="weekly" aria-pressed="false"><span class="zh">每週</span><span class="en">Weekly</span></button>
        <button data-p="monthly" aria-pressed="false"><span class="zh">每月</span><span class="en">Monthly</span></button>
      </div>
      <select id="insKey" aria-label="Period"></select>
      <span class="ins-meta" id="insMeta"></span>
    </div>
    <div id="insBody"></div>
  </section>

  <section class="sec s" id="search" aria-labelledby="h-search"></section>
  <section class="sec a" id="ai" aria-labelledby="h-ai"></section>
  <footer>AI Search Radar · __COUNT__ items in database</footer>
</main>

<div class="toast" id="toast" role="status" aria-live="polite"></div>
<button class="totop" id="totop" aria-label="Back to top / 回到頂部" title="回到頂部 Back to top"><svg class="i"><use href="#i-up"/></svg></button>
<script id="data" type="application/json">__DATA__</script>
<script>
let D = JSON.parse(document.getElementById('data').textContent);
const SECTIONS = [
  {id:'search', cls:'s', zh:'搜尋能見度', en:'Search Visibility', desc:'SEO · GEO · AIO · AEO · SXO',
   topics:[['SEO','傳統搜尋優化'],['GEO','生成式引擎優化'],['AIO','AI 概覽'],['AEO','答案引擎優化'],['SXO','搜尋體驗優化']]},
  {id:'ai', cls:'a', zh:'AI 動態', en:'AI News', desc:'LLM · Company · Tools · Research · Policy',
   topics:[['LLM Updates','模型更新'],['Company News','公司動態'],['AI Products & Tools','產品與工具'],['Research','研究'],['Policy & Safety','政策與安全'],['Other AI','其他 AI']]},
];
const state = {lang:'both', q:'', range:3, min:0, topic:{search:'', ai:''}, limit:{search:12, ai:12},
  date:{search:'range', ai:'range'}, sort:{search:'score', ai:'score'}, trend:'all'};
const HK = 8*3600e3, dayKey = ts => new Date(ts + HK).toISOString().slice(0,10);
const WD_ZH = ['日','一','二','三','四','五','六'], WD_EN = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
function dayLabel(k){
  const w = new Date(k + 'T00:00:00Z').getUTCDay(), md = k.slice(5);
  const today = dayKey(Date.now()), yest = dayKey(Date.now() - 864e5);
  return k === today ? [`今天 ${md}`, `Today ${md}`] : k === yest ? [`昨天 ${md}`, `Yesterday ${md}`] : [`${md} 週${WD_ZH[w]}`, `${md} ${WD_EN[w]}`];
}
const $ = id => document.getElementById(id);
const esc = s => String(s==null?'':s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const icon = n => `<svg class="i"><use href="#i-${n}"/></svg>`;
const store = {get(k){try{return localStorage.getItem(k)}catch(e){return null}}, set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};

// ---------- normalize items (heuristic fallback when not yet analyzed)
const SEARCH_RE = /\b(seo|geo|aeo|sxo|aio)\b|ai overview|ai mode|generative engine|core update|search console|serp|backlink|schema|google search|ranking|organic/i;
function guess(it){
  const t = (it.title||'') + ' ' + (it.snippet||'');
  if (/generative engine|\bgeo\b|llm.*(citation|visibility)|chatgpt.*(cite|rank)/i.test(t)) return ['search','GEO'];
  if (/ai overview|ai mode/i.test(t)) return ['search','AIO'];
  if (/\baeo\b|answer engine|featured snippet/i.test(t)) return ['search','AEO'];
  if (/\bsxo\b|search experience/i.test(t)) return ['search','SXO'];
  if (SEARCH_RE.test(t)) return ['search','SEO'];
  return ['ai','Other AI'];
}
let items = [], analyzedCount = 0, byId = {}, sums = [], archiveItems = [];
function setData(P){
  D = P;
  items = P.items.concat(archiveItems).map(it => {
    const o = {...it};
    o.ts = Date.parse(it.published || it.fetched_at || '') || 0;
    o.guessed = !it.analyzed;
    if (!it.analyzed || !it.section) { const g = guess(it); o.section = g[0]; o.topic = g[1]; }
    return o;
  }).filter(o => o.section === 'search' || o.section === 'ai');
  analyzedCount = P.items.filter(i => i.analyzed).length;
  byId = {}; P.items.concat(archiveItems).forEach(i => byId[i.id] = i);
  sums = P.summaries || [];
  noticeUpdate();
  $('stamp').textContent = P.generated || '';
}

// ---------- theme / language
try{const t=store.get('theme'); if(t) document.documentElement.dataset.theme=t;}catch(e){}
$('theme').onclick = () => {
  const dark = matchMedia('(prefers-color-scheme: dark)').matches;
  const cur = document.documentElement.dataset.theme || (dark?'dark':'light');
  const next = cur==='dark'?'light':'dark';
  document.documentElement.dataset.theme = next; store.set('theme', next);
};
function setLang(l){
  state.lang = l; document.body.dataset.lang = l; store.set('lang', l);
  document.querySelectorAll('.seg button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.l===l)));
}
document.querySelectorAll('.seg button').forEach(b => b.onclick = () => setLang(b.dataset.l));
const sl = store.get('lang'); if (sl) setLang(sl);

// ---------- notice
function noticeUpdate(){
const unanalyzed = D.items.length - analyzedCount;
if (!analyzedCount) {
  $('notice').hidden = false;
  $('noticeText').innerHTML = '<span class="zh">尚未完成 AI 分析：目前分類為依關鍵字自動推測，無評分與中英摘要。執行分析後會自動更新。</span><span class="en sub">AI analysis has not run yet: sections are keyword guesses, with no scores or bilingual summaries.</span>';
} else if (unanalyzed > 0) {
  $('notice').hidden = false;
  $('noticeText').innerHTML = `<span class="zh">${unanalyzed} 篇尚未分析，以關鍵字推測分類。</span><span class="en sub">${unanalyzed} items not analyzed yet; sections are keyword guesses.</span>`;
} else {
  $('notice').hidden = true;
}
}

// ---------- filters
function matches(i){
  const q = state.q.trim().toLowerCase();
  return (i.guessed || (i.score||0) >= state.min) &&
    (!q || ((i.title||'')+' '+(i.title_zh||'')+' '+(i.snippet||'')+' '+(i.summary_zh||'')+' '+(i.summary_en||'')+' '+(i.url||'')+' '+(i.source||'')).toLowerCase().includes(q));
}
function base(){
  const now = Date.now(), q = state.q.trim();
  return items.filter(i => (!state.range || q || now - i.ts <= state.range*864e5 || !i.ts) && matches(i));
}
const baseAll = () => items.filter(matches);

// ---------- renders
function kpis(rows){
  const s = rows.filter(r=>r.section==='search').length, a = rows.filter(r=>r.section==='ai').length;
  const scored = rows.filter(r=>r.score);
  const avg = scored.length ? (scored.reduce((x,r)=>x+r.score,0)/scored.length).toFixed(1) : '—';
  const top = rows.filter(r=>(r.score||0)>=8).length;
  const k = [
    ['', rows.length, '目前範圍文章','Articles in range'],
    ['s', s, '搜尋能見度','Search Visibility'],
    ['a', a, 'AI 動態','AI News'],
    ['', top || '—', '重點（評分 ≥ 8）','Top stories (≥ 8)'],
    ['', avg, '平均評分','Avg. score'],
  ];
  $('kpis').innerHTML = k.map(([c,n,zh,en]) => `<div class="kpi ${c}"><div class="n">${n}</div><div class="l"><span class="zh">${zh}</span><span class="en">${en}</span></div></div>`).join('');
}
function trendKeys(){
  const ks = Object.keys((D.stats && D.stats.days) || {}).sort();
  return state.trend === 'all' ? ks : ks.slice(-(+state.trend));
}
function days(){
  const box = $('days'), st = (D.stats && D.stats.days) || {}, ks = trendKeys();
  if (!ks.length) { box.innerHTML = '<div class="empty">—</div>'; $('chartSum').innerHTML = ''; return; }
  const W = Math.max(280, box.clientWidth), H = box.clientHeight || 250;
  const m = {l: 38, r: 10, t: 14, b: 28}, iw = W - m.l - m.r, ih = H - m.t - m.b, base = m.t + ih;
  const tot = ks.map(k => st[k].s + st[k].a), top = niceMax(Math.max(...tot));
  const band = iw / ks.length, bw = Math.max(4, Math.min(30, band * 0.64)), r = Math.min(4, bw / 3);
  const y = v => base - v / top * ih, cx = i => m.l + band * i + band / 2;
  let g = '';
  [0, .25, .5, .75, 1].forEach(f => {                                   // light gridlines + y labels
    const v = Math.round(top * f), yy = y(v).toFixed(1);
    g += `<line class="gl${f ? '' : ' g0'}" x1="${m.l}" x2="${W - m.r}" y1="${yy}" y2="${yy}"/><text class="ytick" x="${m.l - 8}" y="${+yy + 4}" text-anchor="end">${v}</text>`;
  });
  const step = ks.length <= 10 ? 1 : ks.length <= 16 ? 2 : 7;
  ks.forEach((k, i) => {
    const s = st[k].s, a = st[k].a, x = (cx(i) - bw / 2).toFixed(1);
    g += `<rect class="hl" data-i="${i}" x="${(m.l + band * i).toFixed(1)}" y="${m.t}" width="${band.toFixed(1)}" height="${ih}" rx="6"/>`;
    if (a) g += `<path class="ba" d="${roundTop(+x, y(s + a), bw, Math.max(0, y(s) - y(s + a) - (s ? 1.5 : 0)), r)}"/>`;
    if (s) g += a ? `<rect class="bs" x="${x}" y="${y(s).toFixed(1)}" width="${bw.toFixed(1)}" height="${(base - y(s)).toFixed(1)}"/>`
                  : `<path class="bs" d="${roundTop(+x, y(s), bw, base - y(s), r)}"/>`;
    if ((ks.length - 1 - i) % step === 0) g += `<text class="xtick" x="${cx(i).toFixed(1)}" y="${H - 8}" text-anchor="middle">${+k.slice(5, 7)}/${+k.slice(8)}</text>`;
  });
  if (ks.length >= 10) {                                                 // 7-day moving average of the total
    const pts = ks.map((k, i) => { const w = tot.slice(Math.max(0, i - 6), i + 1); return `${cx(i).toFixed(1)},${y(w.reduce((p, q) => p + q, 0) / w.length).toFixed(1)}`; });
    g += `<polyline class="ma" points="${pts.join(' ')}"/>`;
  }
  ks.forEach((k, i) => { g += `<rect class="hit" tabindex="0" data-i="${i}" x="${(m.l + band * i).toFixed(1)}" y="${m.t}" width="${band.toFixed(1)}" height="${ih}" aria-label="${k}: Search ${st[k].s}, AI ${st[k].a}"/>`; });
  box.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Daily article volume">${g}</svg><div class="ctip" role="tooltip"></div>`;
  chart = {ks, st, y, cx, W, box};

  // summary line
  const S = ks.reduce((p, k) => p + st[k].s, 0), A = ks.reduce((p, k) => p + st[k].a, 0), T = S + A;
  const pct = n => T ? Math.round(n / T * 100) : 0;
  $('chartSum').innerHTML = `<span><span class="zh">${ks.length} 天合計</span><span class="en">${ks.length}-day total</span> <b>${T}</b></span>
    <span><span class="zh">日均</span><span class="en">Daily avg</span> <b>${Math.round(T / ks.length)}</b></span>
    <span><i class="sw" style="background:var(--search)"></i><span class="zh">搜尋</span><span class="en">Search</span> <b>${S}</b> (${pct(S)}%)</span>
    <span><i class="sw" style="background:var(--ai)"></i>AI <b>${A}</b> (${pct(A)}%)</span>`;
  $('maLegend').hidden = ks.length < 10;
}
function niceMax(v){
  if (v <= 5) return 5;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  for (const f of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (f * p >= v) return f * p;
  return 10 * p;
}
function roundTop(x, y0, w, h, r){
  r = Math.min(r, w / 2, h);
  return `M${x.toFixed(1)},${(y0 + h).toFixed(1)}V${(y0 + r).toFixed(1)}Q${x.toFixed(1)},${y0.toFixed(1)} ${(x + r).toFixed(1)},${y0.toFixed(1)}H${(x + w - r).toFixed(1)}Q${(x + w).toFixed(1)},${y0.toFixed(1)} ${(x + w).toFixed(1)},${(y0 + r).toFixed(1)}V${(y0 + h).toFixed(1)}Z`;
}
let chart = null, rzT = 0;
function chartTip(i){
  if (!chart) return;
  const {ks, st, y, cx, W, box} = chart, k = ks[i], s = st[k].s, a = st[k].a, t = s + a;
  box.querySelectorAll('.hl').forEach(h => h.classList.toggle('on', +h.dataset.i === i));
  const tip = box.querySelector('.ctip'), [zh, en] = dayLabel(k);
  tip.innerHTML = `<div class="th"><span class="zh">${zh}</span><span class="en">${en}</span></div>
    <div class="tr"><i style="background:var(--search)"></i><span class="zh">搜尋能見度</span><span class="en">Search</span><b>${s}</b></div>
    <div class="tr"><i style="background:var(--ai)"></i><span class="zh">AI 動態</span><span class="en">AI News</span><b>${a}</b></div>
    <div class="tr tt"><span class="zh">合計</span><span class="en">Total</span><b>${t}</b></div>`;
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  let left = Math.min(Math.max(cx(i) - tw / 2, 0), W - tw), top = y(t) - th - 12;
  if (top < 0) {            // tall bar: no room above, so sit beside the bar instead of covering it
    left = cx(i) + 16 + tw <= W ? cx(i) + 16 : cx(i) - 16 - tw;
    top = Math.min(Math.max(y(t), 0), box.clientHeight - th);
  }
  tip.style.left = Math.max(0, left) + 'px'; tip.style.top = Math.max(0, top) + 'px';
  tip.classList.add('on');
}
function chartTipOff(){ if (!chart) return; chart.box.querySelectorAll('.hl.on').forEach(h => h.classList.remove('on')); const t = chart.box.querySelector('.ctip'); if (t) t.classList.remove('on'); }
$('days').addEventListener('pointerover', e => { const h = e.target.closest('.hit'); if (h) chartTip(+h.dataset.i); });
$('days').addEventListener('pointerleave', chartTipOff);
$('days').addEventListener('focusin', e => { const h = e.target.closest('.hit'); if (h) chartTip(+h.dataset.i); });
$('days').addEventListener('focusout', chartTipOff);
new ResizeObserver(() => { clearTimeout(rzT); rzT = setTimeout(() => { if (D && D.stats) days(); }, 120); }).observe($('days'));
function syncTrend(){ document.querySelectorAll('.tseg button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.t === state.trend))); }

// ---------- insights (daily / weekly / monthly summaries)
const ins = {period:'daily', key:null};
function insRender(){
  const list = sums.filter(s => s.period === ins.period).sort((a,b) => b.key.localeCompare(a.key));
  const sel = $('insKey');
  sel.innerHTML = list.map(s => `<option value="${esc(s.key)}">${esc(s.key)}</option>`).join('');
  sel.hidden = !list.length;
  if (!list.length) {
    $('insMeta').textContent = '';
    $('insBody').innerHTML = `<div class="empty" style="border:1px dashed var(--line);border-radius:14px;padding:30px"><span class="zh">尚無此期間的摘要。每日摘要會在每次執行時產生，每週摘要在週一產生，每月摘要在每月 1 日產生。</span><span class="en">No summary for this period yet. Daily summaries are written on every run, weekly on Mondays, monthly on the 1st.</span></div>`;
    return;
  }
  if (!list.some(s => s.key === ins.key)) ins.key = list[0].key;
  sel.value = ins.key;
  const S = list.find(s => s.key === ins.key).data;
  const limited = S.coverage_days < S.window_days;
  const pz = ({daily:'每日',weekly:'每週',monthly:'每月'})[S.period];
  $('insMeta').innerHTML = `<span class="zh">涵蓋 ${S.coverage_days} 天資料 · ${S.item_count} 篇來源 · 產生於 ${esc(S.generated_at)}</span><span class="en"> ${S.coverage_days} day(s) of data · ${S.item_count} sources · generated ${esc(S.generated_at)}</span>`;
  const note = limited ? `<div class="notice" style="margin:0 0 14px"><svg class="i"><use href="#i-alert"/></svg><div><span class="zh">注意：資料庫目前只有 ${S.coverage_days} 天的歷史資料，此${pz}摘要的時間範圍有限。</span><span class="en sub">Note: only ${S.coverage_days} day(s) of history are available, so this ${S.period} view covers a limited window.</span></div></div>` : '';
  $('insBody').innerHTML = note + ['search','ai'].map(id => secBlock(id, (S.sections||{})[id])).join('');
}
function secBlock(id, X){
  const meta = SECTIONS.find(s => s.id === id);
  const head = `<div class="ilabel"><svg class="i"><use href="#i-${id==='ai'?'cpu':'globe'}"/></svg><span class="zh">${meta.zh}</span><span class="en">${meta.en}</span><span class="idesc">${meta.desc}</span></div>`;
  if (!X) return `<div class="isec ${meta.cls}"><div class="ihead">${head}<p class="sum"><span class="zh">此期間沒有足夠的相關文章可產生摘要。</span><span class="en sub">Not enough qualifying articles in this period to write a summary.</span></p></div></div>`;
  const order = [], num = i => { let k = order.indexOf(i); if (k < 0) { order.push(i); k = order.length - 1; } return k + 1; };
  const refs = ids => `<span class="refs">${(ids||[]).map(i => { const it = byId[i]; if (!it) return ''; return `<a class="ref" href="${esc(it.url)}" target="_blank" rel="noopener" title="${esc(it.source)}: ${esc(it.title)}">${num(i)}</a>`; }).join('')}</span>`;
  const ov = `<div class="ov"><p class="zh">${esc(X.overview_zh)}</p><p class="en">${esc(X.overview_en)}</p>${refs(X.overview_source_ids)}</div>`;
  const trends = (X.trends||[]).map(t => `<article class="tc ${meta.cls}"><h4><span class="zh">${esc(t.title_zh)}</span><span class="en sub">${esc(t.title_en)}</span></h4><p class="zh">${esc(t.body_zh)}</p><p class="en">${esc(t.body_en)}</p>${refs(t.source_ids)}</article>`).join('');
  const insights = (X.insights||[]).map(x => `<li><div class="zh">${esc(x.zh)}</div><div class="en">${esc(x.en)}</div>${refs(x.source_ids)}</li>`).join('');
  const actions = (X.actions||[]).map(x => `<li><div class="zh">${esc(x.zh)}</div><div class="en">${esc(x.en)}</div></li>`).join('');
  const srcs = order.map((i,k) => { const it = byId[i]; return `<li><b>${k+1}</b><div><a href="${esc(it.url)}" target="_blank" rel="noopener"><span class="zh">${esc(it.title_zh||it.title)}</span><span class="en ${it.title_zh?'sub':''}">${esc(it.title)}</span></a><small>${esc(it.source)} · ${esc((it.published||it.fetched_at||'').slice(0,10))}</small></div></li>`; }).join('');
  return `<div class="isec ${meta.cls}" id="ins-${id}">
    <div class="ihead">${head}
      <h3><span class="zh">${esc(X.headline_zh)}</span><span class="en sub">${esc(X.headline_en)}</span></h3>${ov}</div>
    <div class="ins-cols">
      <div><h4 class="sub-h"><span class="zh">趨勢</span><span class="en">Trends</span></h4><div class="tcs">${trends}</div></div>
      <div>
        <h4 class="sub-h"><span class="zh">洞察（解讀）</span><span class="en">Insights (interpretation)</span></h4><ul class="il">${insights}</ul>
        <h4 class="sub-h" style="margin-top:18px"><span class="zh">建議行動</span><span class="en">Suggested actions</span></h4><ul class="il act">${actions}</ul>
      </div>
    </div>
    <details class="srcs"><summary><span class="zh">來源參考（${order.length}）</span><span class="en">Sources (${order.length})</span></summary><ol>${srcs}</ol></details>
  </div>`;
}
document.getElementById('insTabs').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  ins.period = b.dataset.p; ins.key = null;
  document.querySelectorAll('#insTabs button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  insRender();
});
$('insKey').onchange = e => { ins.key = e.target.value; insRender(); };
function keywords(){
  const kw = (D.stats && D.stats.kw) || {}, tot = {};
  trendKeys().forEach(d => Object.entries(kw[d] || {}).forEach(([k, n]) => tot[k] = (tot[k] || 0) + n));
  const c = Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, 8);
  const mx = Math.max(1, ...c.map(x => x[1]));
  $('kw').innerHTML = c.map(([k,n]) => `<button class="kwrow" data-k="${esc(k)}"><span class="kwl">${esc(k)}</span><span class="kwt"><i style="width:${n/mx*100}%"></i></span><span class="kwn">${n}</span></button>`).join('') || '—';
}
function card(r){
  const sc = r.score || 0, pips = Array.from({length:5}, (_,i) => `<i class="${sc >= (i+1)*2 ? 'on':''}"></i>`).join('');
  const d = r.ts ? dayKey(r.ts) : '';
  const zhT = r.title_zh || r.title, hasBoth = r.title_zh && r.title_zh !== r.title;
  return `<article class="card">
    <div class="meta"><span class="tag">${esc(r.topic)}</span>${r.guessed ? '<span>·</span><span class="zh">未分析</span><span class="en">unanalyzed</span>' : ''}
      ${sc ? `<span class="meter" title="Score ${sc}/10"><span class="pips" aria-hidden="true">${pips}</span>${sc}/10</span>` : ''}</div>
    <h4><a href="${esc(r.url)}" target="_blank" rel="noopener"><span class="zh">${esc(zhT)}</span><span class="en ${hasBoth?'sub':''}">${esc(r.title)}</span></a></h4>
    ${r.summary_zh ? `<p class="sum zh">${esc(r.summary_zh)}</p><p class="sum en">${esc(r.summary_en)}</p>` : `<p class="sum">${esc((r.snippet||'').slice(0,200))}</p>`}
    ${r.why_zh ? `<div class="why">${icon('bulb')}<div><span class="zh">${esc(r.why_zh)}</span><div class="en">${esc(r.why_en)}</div></div></div>` : ''}
    <div class="foot"><span>${esc(r.source)} · ${d}</span><a class="open" href="${esc(r.url)}" target="_blank" rel="noopener"><span class="zh">閱讀原文</span><span class="en">Read</span>${icon('link')}</a></div>
  </article>`;
}
function section(S, all){
  const q = state.q.trim().toLowerCase(), now = Date.now();
  const mine = all.filter(r => r.section === S.id);
  const selT = state.topic[S.id], selD = state.date[S.id], sort = state.sort[S.id];
  const specific = selD !== 'range' && selD !== 'all';
  const inDate = (r, d) => d === 'all' ? true
    : d === 'range' ? (!state.range || q || !r.ts || now - r.ts <= state.range*864e5)
    : !!r.ts && dayKey(r.ts) === d;
  const byTopic = r => !selT || r.topic === selT;
  const byDate = r => inDate(r, selD);
  const shown = mine.filter(r => byTopic(r) && byDate(r)).sort(sort === 'time'
    ? (a,b) => b.ts - a.ts
    : (a,b) => (b.score||0) - (a.score||0) || b.ts - a.ts);
  const lim = state.limit[S.id];

  // topic chips (counts respect the date filter)
  const dated = mine.filter(byDate);
  const chips = [['', '全部','All']].concat(S.topics.map(t => [t[0], t[1], t[0]])).map(([k,zh,en]) => {
    const n = k ? dated.filter(r => r.topic === k).length : dated.length;
    return `<button class="chip" data-s="${S.id}" data-t="${esc(k)}" aria-pressed="${selT===k}"><span class="zh">${k?esc(k)+' '+esc(zh):zh}</span><span class="en">${k?esc(k):en}</span><span class="cn">${n}</span></button>`;
  }).join('');

  // date chips (counts respect the topic filter)
  const topicRows = mine.filter(byTopic);
  // a date picker reaches any older day that has news
  const allKeys = [...new Set(mine.filter(r => r.ts).map(r => dayKey(r.ts)))].sort();
  const arch = D.archive || [], minKey = [allKeys[0], arch.length ? arch[0].from : null].filter(Boolean).sort()[0];
  const maxKey = [allKeys[allKeys.length - 1], arch.length ? arch[arch.length - 1].to : null].filter(Boolean).sort().pop() || '';
  const picker = `<label class="datepick"><span class="zh">選擇日期</span><span class="en">Pick a date</span><input type="date" data-s="${S.id}" min="${minKey || ''}" max="${maxKey}" value="${specific ? selD : ''}" aria-label="Pick a date for ${S.en}"></label>`;
  const dchips = [
    ['range', '範圍內', 'In range', topicRows.filter(r => inDate(r, 'range')).length],
    ['all', '全部日期', 'All dates', topicRows.length],
  ]
    .map(([k, zh, en, n]) => `<button class="chip dchip" data-s="${S.id}" data-d="${esc(k)}" aria-pressed="${selD===k}"><span class="zh">${zh}</span><span class="en">${en}</span><span class="cn">${n}</span></button>`).join('');

  // cards, with a date heading per day when sorted by time
  let cards = '', last = null;
  shown.slice(0, lim).forEach(r => {
    if (sort === 'time' && !specific) {
      const k = r.ts ? dayKey(r.ts) : '';
      if (k !== last) {
        last = k;
        const [zh, en] = k ? dayLabel(k) : ['日期不明', 'Unknown date'];
        const n = shown.filter(x => (x.ts ? dayKey(x.ts) : '') === k).length;
        cards += `<div class="dsep"><span class="zh">${zh}</span><span class="en">${en}</span><span class="dn">${n}</span></div>`;
      }
    }
    cards += card(r);
  });

  $(S.id).innerHTML = `
    <div class="sec-head"><div><h2 id="h-${S.id}"><span class="zh">${S.zh}</span><span class="en sub">${S.en}</span></h2><p>${S.desc}</p></div>
      <span class="ct">${shown.length}</span>
      <select class="sec-sort" data-s="${S.id}" aria-label="Sort ${S.en}">
        <option value="score" ${sort==='score'?'selected':''}>評分優先 · By score</option>
        <option value="time" ${sort==='time'?'selected':''}>時間優先 · Newest first</option>
      </select></div>
    <div class="chips dates" role="group" aria-label="${S.en} dates"><span class="chip-label"><span class="zh">日期</span><span class="en">Date</span></span>${dchips}${picker}</div>
    <div class="chips" role="group" aria-label="${S.en} topics"><span class="chip-label"><span class="zh">主題</span><span class="en">Topic</span></span>${chips}</div>
    <div class="cards">${cards || '<div class="empty"><span class="zh">此條件下沒有文章</span><span class="en">No articles match these filters</span></div>'}</div>
    ${shown.length > lim ? `<button class="more" data-more="${S.id}"><span class="zh">顯示更多（還有 ${shown.length-lim} 篇）</span><span class="en">Show more (${shown.length-lim})</span></button>` : ''}`;
}
function render(){
  archiveBar();
  kpis(base()); days(); keywords();   // cards follow the global range; chart and keywords have their own window
  const all = baseAll();                           // sections apply their own date filter
  SECTIONS.forEach(S => section(S, all));
}
$('q').oninput = e => { state.q = e.target.value; render(); };
$('range').onchange = e => { state.range = +e.target.value; render(); };
$('minscore').onchange = e => { state.min = +e.target.value; render(); };
document.addEventListener('click', e => {
  const tb = e.target.closest('.tseg button'); if (tb) { state.trend = tb.dataset.t; syncTrend(); days(); keywords(); return; }
  const dc = e.target.closest('.dchip'); if (dc) { state.date[dc.dataset.s] = dc.dataset.d; state.limit[dc.dataset.s] = 12; render(); return; }
  const c = e.target.closest('.chip'); if (c) { state.topic[c.dataset.s] = c.dataset.t; state.limit[c.dataset.s] = 12; render(); return; }
  const m = e.target.closest('[data-more]'); if (m) { state.limit[m.dataset.more] += 12; render(); return; }
  const k = e.target.closest('.kwrow'); if (k) { state.q = k.dataset.k; $('q').value = k.dataset.k; render(); $('search').scrollIntoView(); }
});
document.addEventListener('change', e => {
  const so = e.target.closest('.sec-sort'); if (so) { state.sort[so.dataset.s] = so.value; state.limit[so.dataset.s] = 12; render(); }
  const dp = e.target.closest('.datepick input');
  if (dp) {
    const v = dp.value, sec = dp.dataset.s;
    const arch = (D.archive || []).find(a => v && v.slice(0, 7) === a.month);
    const go = () => { state.date[sec] = v || 'range'; state.limit[sec] = 12; render(); };
    if (arch && !loadedMonths.has(arch.month)) loadMonth(arch.month).then(ok => ok && go()); else go();
  }
});
// ---------- older news (monthly archive files stored in the repo)
const loadedMonths = new Set(), loadingMonths = new Set();
function archiveBar(){
  const el = $('archiveBar'), arch = D.archive || [];
  if (!arch.length) { el.hidden = true; return; }
  el.hidden = false;
  el.innerHTML = `<span class="al"><span class="zh">更早的新聞</span><span class="en">Older news</span></span>` + arch.map(a => {
    const on = loadedMonths.has(a.month), busy = loadingMonths.has(a.month);
    return `<button class="chip archbtn" data-m="${esc(a.month)}" ${on || busy ? 'disabled' : ''} aria-pressed="${on}"><span class="zh">${esc(a.month)}（${a.count} 篇）${on ? ' ✓ 已載入' : busy ? ' 載入中…' : ' 載入'}</span><span class="en">${esc(a.month)} (${a.count})${on ? ' ✓ loaded' : busy ? ' loading…' : ' load'}</span></button>`;
  }).join('') + `<span class="an"><span class="zh">搜尋與日期選擇只涵蓋已載入的資料。</span><span class="en">Search and the date picker only cover loaded data.</span></span>`;
}
async function loadMonth(m){
  if (loadedMonths.has(m)) return true;
  const base = GH ? `https://raw.githubusercontent.com/${GH.owner}/${GH.repo}/HEAD/archive/` : null;
  if (!base) { toast('封存資料只能在 GitHub Pages 網址上載入。', 'Archive data can only be loaded on the GitHub Pages site.'); return false; }
  loadingMonths.add(m); archiveBar();
  try {
    const r = await fetch(`${base}${m}.json?ts=${Date.now()}`, {cache:'no-store'});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const P = await r.json();
    const known = new Set(D.items.concat(archiveItems).map(i => i.id));
    archiveItems = archiveItems.concat(P.items.filter(i => !known.has(i.id)));
    loadedMonths.add(m);
    setData(D); render(); insRender();
    toast(`已載入 ${m} 的 ${P.items.length} 篇新聞。`, `Loaded ${P.items.length} articles from ${m}.`);
    return true;
  } catch (e) {
    toast(`無法載入 ${m} 的資料，請稍後再試。`, `Could not load ${m}. Please try again later.`);
    return false;
  } finally { loadingMonths.delete(m); archiveBar(); }
}
document.addEventListener('click', e => { const b = e.target.closest('.archbtn'); if (b && !b.disabled) loadMonth(b.dataset.m); });

// ---------- refresh (reload latest data, or run the workflow first when a token is saved)
const sleep = ms => new Promise(r => setTimeout(r, ms));
const btn = $('refresh'), lbl = btn.querySelector('.lbl');
const GH = (() => { const m = location.hostname.match(/^([^.]+)\.github\.io$/), seg = location.pathname.split('/').filter(Boolean)[0]; return m && seg ? {owner:m[1], repo:seg} : null; })();
const WORKFLOW = 'daily-digest.yml';
let busy = false, toastT = null;
function toast(zh, en, ms){
  const t = $('toast'); t.innerHTML = `<div class="zh">${esc(zh)}</div><div class="en">${esc(en)}</div>`;
  t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), ms || 6000);
}
function setBusy(b, zh, en){
  busy = b; btn.disabled = b; btn.classList.toggle('spin', b);
  lbl.innerHTML = b ? `<span class="zh">${zh}</span><span class="en">${en}</span>` : '<span class="zh">更新</span><span class="en">Refresh</span>';
}
async function fetchLatest(){
  const r = await fetch('data.json?ts=' + Date.now(), {cache:'no-store'});
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}
function applyPayload(P){
  const before = D.generated, known = new Set(D.items.map(i => i.id));
  const fresh = P.items.filter(i => !known.has(i.id)).length;
  setData(P); render(); insRender();
  return {changed: P.generated !== before, fresh};
}
const token = () => store.get('ghToken');
async function runUpdate(tok){
  const api = (path, opt = {}) => fetch(`https://api.github.com/repos/${GH.owner}/${GH.repo}${path}`, {...opt, headers:{Authorization:'Bearer ' + tok, Accept:'application/vnd.github+json', 'X-GitHub-Api-Version':'2022-11-28'}});
  const t0 = Date.now() - 20000, fmt = s => Math.floor(s/60) + ':' + String(s % 60).padStart(2, '0');
  setBusy(true, '啟動中', 'Starting');
  const info = await api('');
  if (!info.ok) throw Object.assign(new Error('auth'), {auth:true});
  const branch = (await info.json()).default_branch;
  const d = await api(`/actions/workflows/${WORKFLOW}/dispatches`, {method:'POST', body: JSON.stringify({ref: branch})});
  if (d.status !== 204) throw Object.assign(new Error('dispatch ' + d.status), {auth: d.status === 401 || d.status === 403 || d.status === 404});
  const started = Date.now();
  for (let i = 0; i < 90; i++) {
    await sleep(8000);
    const el = fmt(Math.round((Date.now() - started) / 1000));
    const j = await (await api('/actions/runs?event=workflow_dispatch&per_page=5')).json();
    const run = (j.workflow_runs || []).find(x => Date.parse(x.created_at) >= t0);
    if (!run) { setBusy(true, `排隊中 ${el}`, `Queued ${el}`); continue; }
    setBusy(true, `執行中 ${el}`, `Running ${el}`);
    if (run.status === 'completed') {
      if (run.conclusion !== 'success') throw new Error('workflow ' + run.conclusion);
      break;
    }
    if (i === 89) throw new Error('timeout');
  }
  setBusy(true, '發布中', 'Publishing');
  for (let k = 0; k < 12; k++) {          // wait for GitHub Pages to serve the new data
    const P = await fetchLatest();
    if (P.generated !== D.generated) return P;
    await sleep(6000);
  }
  return fetchLatest();
}
async function refreshNow(){
  if (busy) return;
  if (location.protocol === 'file:') { location.reload(); return; }
  const tok = GH && token();
  try {
    let P;
    if (tok) P = await runUpdate(tok); else { setBusy(true, '載入中', 'Loading'); P = await fetchLatest(); }
    const r = applyPayload(P);
    if (r.changed) toast(`已載入新資料：新增 ${r.fresh} 篇文章（更新於 ${P.generated}）`, `Loaded new data: ${r.fresh} new article(s) (updated ${P.generated})`);
    else toast(`目前已是最新版本（更新於 ${P.generated}）。${tok ? '' : '想按下去就立即抓取新聞，請到右側齒輪設定權杖。'}`, `Already up to date (updated ${P.generated}). ${tok ? '' : 'To collect new news on click, add a token in the gear menu.'}`);
  } catch (e) {
    if (e.auth) { toast('GitHub 權杖無效或權限不足，請到齒輪設定重新建立（需要 Actions: Read and write）。', 'GitHub token is invalid or lacks permission. Recreate it in the gear menu (Actions: Read and write).', 9000); openPop(true); }
    else toast('更新失敗，請稍後再試。', 'Refresh failed. Please try again later.');
  } finally { setBusy(false); }
}
btn.onclick = refreshNow;

// settings popover
const pop = $('pop'), gear = $('rset');
function openPop(open){
  pop.hidden = !open; gear.setAttribute('aria-expanded', String(open));
  if (open) { $('tok').value = ''; tokState(); }
}
function tokState(){
  $('tokState').innerHTML = !GH ? '<span class="zh">僅在 GitHub Pages 網址上可用</span><span class="en"> Only on the GitHub Pages site</span>'
    : token() ? '<span class="zh">已儲存權杖 ✓</span><span class="en"> Token saved</span>' : '<span class="zh">尚未設定</span><span class="en"> Not set</span>';
}
gear.onclick = e => { e.stopPropagation(); openPop(pop.hidden); };
document.addEventListener('click', e => { if (!pop.hidden && !pop.contains(e.target) && e.target !== gear) openPop(false); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !pop.hidden) { openPop(false); gear.focus(); } });
$('tokSave').onclick = async () => {
  const v = $('tok').value.trim(); if (!v || !GH) return;
  const r = await fetch(`https://api.github.com/repos/${GH.owner}/${GH.repo}/actions/workflows/${WORKFLOW}`, {headers:{Authorization:'Bearer ' + v, Accept:'application/vnd.github+json'}}).catch(() => null);
  if (!r || !r.ok) { toast('這組權杖無法存取此 repo 的 Actions，請檢查權限。', 'This token cannot access the Actions of this repo. Check its permissions.', 8000); return; }
  store.set('ghToken', v); $('tok').value = ''; tokState();
  toast('已儲存。之後按「更新」會立即抓取新聞並重新分析（約數分鐘）。', 'Saved. Refresh will now collect and analyze new news (takes a few minutes).', 8000);
};
$('tokClear').onclick = () => { try { localStorage.removeItem('ghToken'); } catch (e) {} tokState(); toast('已清除權杖。', 'Token removed.'); };

// ---------- back to top
const topBtn = $('totop');
addEventListener('scroll', () => topBtn.classList.toggle('show', scrollY > 600), {passive:true});
topBtn.onclick = () => scrollTo({top:0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});

// ---------- first render (last, so every const above is initialised)
setData(D);
render();
insRender();
</script>
</body>
</html>
"""


SEARCH_RE = re.compile(r"\b(seo|geo|aeo|sxo|aio)\b|ai overview|ai mode|generative engine|core update|search console|serp|backlink|schema|google search|ranking|organic", re.I)


def hk_day(ts):
    """Hong Kong calendar day (YYYY-MM-DD) of a stored timestamp."""
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00").replace(" ", "T", 1))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (dt + timedelta(hours=8)).strftime("%Y-%m-%d")
    except ValueError:
        return ts[:10] if len(ts) >= 10 else None


def build_stats(conn, keywords):
    """Per-day article counts (Search vs AI) and per-day keyword counts over the whole database."""
    kws = [k.lower() for k in keywords]
    days, kw = {}, {}
    for r in conn.execute("SELECT published, fetched_at, title, snippet, section, analyzed FROM items "
                          "WHERE NOT (analyzed=1 AND section='other')"):
        day = hk_day(r["published"] or r["fetched_at"])
        if not day:
            continue
        text = ((r["title"] or "") + " " + (r["snippet"] or "")).lower()
        if r["analyzed"] and r["section"] in ("search", "ai"):
            section = r["section"]
        else:
            section = "search" if SEARCH_RE.search(text) else "ai"
        d = days.setdefault(day, {"s": 0, "a": 0})
        d["s" if section == "search" else "a"] += 1
        for k in kws:
            if k in text:
                kd = kw.setdefault(day, {})
                kd[k] = kd.get(k, 0) + 1
    return {"days": days, "kw": kw}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--full', action='store_true', help='larger page (14 days, 900 items) for real browsers')
    ap.add_argument('--out', help='output path (default data/dashboard.html)')
    ap.add_argument('--days', type=int, help='how many days back to include')
    ap.add_argument('--cap', type=int, help='maximum number of items')
    ap.add_argument('--archive-dir', help='write items older than the page window to monthly JSON files here')
    ap.add_argument('--per-day', type=int, help='keep only the top N items per day (small previews that still span many days)')
    args = ap.parse_args()
    out = Path(args.out) if args.out else OUT
    days, cap = (60, 2500) if args.full else (7, 200)
    days, cap = args.days or days, args.cap or cap
    if not DB.exists():
        sys.exit("No database yet. Run: python main.py --collect-only")
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(items)")}
    want = ["id", "url", "title", "source", "published", "fetched_at", "snippet", "score", "topic", "analyzed",
            "section", "title_zh", "summary_zh", "summary_en", "why_zh", "why_en"]
    sel = ", ".join(c if c in cols else f"NULL AS {c}" for c in want)
    total = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    # keep the page small: recent, relevant items only (the full history stays in the database)
    items = [dict(r) for r in conn.execute(
        f"SELECT {sel} FROM items WHERE NOT (analyzed=1 AND section='other') "
        "AND datetime(COALESCE(published, fetched_at)) >= datetime('now','-" + str(days) + " days') "
        "ORDER BY COALESCE(published, fetched_at) DESC LIMIT " + str(cap))]
    archive = []
    if args.archive_dir:
        adir = Path(args.archive_dir)
        adir.mkdir(parents=True, exist_ok=True)
        # everything relevant that did not make it into the page itself (older than the window, or beyond the cap)
        in_page = {i["id"] for i in items}
        old = [dict(r) for r in conn.execute(
            f"SELECT {sel} FROM items WHERE NOT (analyzed=1 AND section='other') "
            "ORDER BY COALESCE(published, fetched_at) DESC") if r["id"] not in in_page]
        by_month = {}
        for i in old:
            d = (i["published"] or i["fetched_at"] or "")[:10]
            i["snippet"] = (i["snippet"] or "")[: 100 if i["analyzed"] else 240]
            if len(d) == 10:
                by_month.setdefault(d[:7], []).append((d, i))
        for month, rows in sorted(by_month.items()):
            days_seen = sorted(d for d, _ in rows)
            (adir / f"{month}.json").write_text(
                json.dumps({"month": month, "items": [i for _, i in rows]}, ensure_ascii=False), encoding="utf-8")
            archive.append({"month": month, "count": len(rows), "from": days_seen[0], "to": days_seen[-1]})
    summaries = []
    if conn.execute("SELECT name FROM sqlite_master WHERE name='summaries'").fetchone():
        for r in conn.execute("SELECT period, key, data FROM summaries ORDER BY key DESC"):
            summaries.append({"period": r["period"], "key": r["key"], "data": json.loads(r["data"])})
    # make sure every item cited by a summary is present, even if it is older
    have = {i["id"] for i in items}
    cited = set()
    for s in summaries:
        for sec in (s["data"].get("sections") or {}).values():
            if not sec:
                continue
            cited.update(sec.get("overview_source_ids", []))
            for k in ("trends", "insights"):
                for x in sec.get(k, []):
                    cited.update(x.get("source_ids", []))
    for sid in cited - have:
        row = conn.execute(f"SELECT {sel} FROM items WHERE id=?", (sid,)).fetchone()
        if row:
            items.append(dict(row))
    conn.close()
    if args.per_day:
        seen, kept = {}, []
        for i in sorted(items, key=lambda x: -(x["score"] or 0)):
            d = (i["published"] or i["fetched_at"] or "")[:10]
            seen[d] = seen.get(d, 0) + 1
            if seen[d] <= args.per_day:
                kept.append(i)
        items = kept
    for i in items:  # shorter snippets: analyzed items already have summaries
        i["snippet"] = (i["snippet"] or "")[: 100 if i["analyzed"] else 240]
    with open(ROOT / "sources.yaml", encoding="utf-8") as f:
        keywords = yaml.safe_load(f).get("keywords", [])
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    sconn = sqlite3.connect(DB)
    sconn.row_factory = sqlite3.Row
    stats = build_stats(sconn, keywords)
    sconn.close()
    data = {"items": items, "keywords": keywords, "summaries": summaries, "generated": generated, "archive": archive, "stats": stats}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = (TEMPLATE.replace("__DATA__", payload)
            .replace("__GENERATED__", generated)
            .replace("__COUNT__", str(total)))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    # the page re-fetches this file when the Refresh button is pressed
    out.with_name("data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"Dashboard saved: {out}")


if __name__ == "__main__":
    main()
