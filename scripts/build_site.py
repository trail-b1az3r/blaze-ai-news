#!/usr/bin/env python3
"""Build the static site into _site/ from content/ and data/.

    python scripts/build_site.py
"""
from __future__ import annotations

import html
import json
import re
import shutil
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config" / "site.json").read_text())
OUT = ROOT / "_site"
FAM = CFG["families"]
BNAME = CFG.get("benchmark_names", {})


def bname(b: str) -> str:
    return BNAME.get(b, b.replace("_external", "").replace("_", " "))


CAT_LABEL = {"ai-news": "AI News", "models": "Models", "hypernix": "HyperNix"}
E = html.escape


def load(name: str, default):
    p = ROOT / "data" / name
    return json.loads(p.read_text()) if p.exists() else default


def fmt_date(iso: str, long: bool = False) -> str:
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    return d.strftime("%B %-d, %Y" if long else "%b %d, %Y")


# ---------------------------------------------------------------- layout
NAV = [("", "News"), ("blog/", "Blog"), ("papers/", "Papers"), ("benchmarks/", "Benchmarks"), ("graphs/", "Graphs")]


def page(rel: str, active: str, title: str, body: str, extra_head: str = "", scripts: str = "") -> str:
    links = "".join(f'<a href="{rel}{h}" class="{"active" if h == active else ""}">{n}</a>' for h, n in NAV)
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)} · {E(CFG['title'])}</title>
<meta name="description" content="{E(CFG['tagline'])}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{rel}assets/style.css">
<link rel="alternate" type="application/rss+xml" title="{E(CFG['title'])}" href="{rel}feed.xml">
{extra_head}</head><body>
<div class="announce">Benchmarks and prices refresh daily from their sources. <a href="{rel}graphs/">See the graphs ↗</a></div>
<header class="site-header"><nav class="nav">
<a class="brand" href="{rel}"><span class="brand-mark"></span>{E(CFG['title'])}</a>
<div class="nav-links">{links}</div>
<div class="nav-right"><a class="btn ghost" href="{rel}feed.xml">RSS</a>
<a class="btn" href="https://github.com/trail-b1az3r/blaze-ai-news">GitHub</a></div>
</nav></header>
<main>{body}</main>
<footer class="site-footer"><div class="wrap foot-grid">
<div><a class="brand" href="{rel}"><span class="brand-mark"></span>{E(CFG['title'])}</a>
<p>{E(CFG['tagline'])}</p><p>© {datetime.now(timezone.utc).year} Blaze Industries</p></div>
<div><h5>Read</h5><a href="{rel}">News</a><a href="{rel}blog/">Blog</a><a href="{rel}papers/">Papers</a></div>
<div><h5>Data</h5><a href="{rel}benchmarks/">RSOSTBTEST-pro</a><a href="{rel}graphs/">Graphs</a><a href="{rel}data/">Raw data</a></div>
<div><h5>Sources</h5><a href="https://epoch.ai/benchmarks">Epoch AI benchmarks</a><a href="https://openrouter.ai/models">OpenRouter prices</a><a href="{CFG['sources']['rsostbtest_page']}">RSOSTBTEST-pro Space</a></div>
</div></footer>
<script>addEventListener('scroll',()=>document.querySelector('.site-header').classList.toggle('scrolled',scrollY>4));</script>
{scripts}</body></html>"""


def head(eyebrow: str, word: str, desc: str) -> str:
    return (f'<div class="wrap"><section class="page-head"><div class="eyebrow">{E(eyebrow)}</div>'
            f'<h1>{E(word)}<span class="dot">.</span></h1><p>{E(desc)}</p></section><hr class="rule-thick"></div>')


# ------------------------------------------------------------ title card
def wrap_words(text: str, width: int) -> list[str]:
    lines, cur = [], ""
    words = []
    for w in text.split():
        words += [w[i:i + width] for i in range(0, len(w), width)] or [w]
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    return lines


def title_card(a: dict) -> str:
    lines = wrap_words(a["title"], 28)[:3]
    if len(wrap_words(a["title"], 28)) > 3:
        lines[-1] = lines[-1][:27] + "…"
    y0 = 140 - 16 * (len(lines) - 1)
    txt = "".join(f'<text x="40" y="{y0 + i * 34}" font-size="28" font-weight="700" fill="#0b0b0f">{E(l)}</text>'
                  for i, l in enumerate(lines))
    chips, x = "", 40
    for c in [CAT_LABEL.get(a["category"], a["category"]), fmt_date(a["date"]), a.get("publisher", "")][:3]:
        if not c:
            continue
        w = 14 + 6.4 * len(c)
        chips += (f'<rect x="{x}" y="{y0 + len(lines) * 34}" width="{w:.0f}" height="22" rx="11" fill="#fff" stroke="#e6e8ee"/>'
                  f'<text x="{x + 7}" y="{y0 + len(lines) * 34 + 15}" font-size="10.5" fill="#3f4350">{E(c)}</text>')
        x += w + 8
    return f"""<svg viewBox="0 0 503 282" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Title card: {E(a['title'])}" font-family="Inter,system-ui,sans-serif">
<defs><radialGradient id="g1" cx="85%" cy="10%" r="45%"><stop offset="0" stop-color="#cfe0ff"/><stop offset="1" stop-color="#cfe0ff" stop-opacity="0"/></radialGradient>
<radialGradient id="g2" cx="8%" cy="92%" r="35%"><stop offset="0" stop-color="#fff1c2"/><stop offset="1" stop-color="#fff1c2" stop-opacity="0"/></radialGradient></defs>
<rect width="503" height="282" fill="#f7f9fd"/><rect width="503" height="282" fill="url(#g1)"/><rect width="503" height="282" fill="url(#g2)"/>
<rect x="447" y="24" width="30" height="30" rx="8" fill="#1d4ed8"/><rect x="455" y="32" width="14" height="14" rx="3" fill="#ff7a18"/>
{txt}{chips}<line x1="40" y1="254" x2="463" y2="254" stroke="#e6e8ee"/>
<text x="40" y="270" font-size="8" fill="#9aa0ad">{E(CFG['title'])} · sourced from {E(a.get('publisher') or 'the linked source')}</text></svg>"""


# -------------------------------------------------------------- articles
def read_articles() -> list[dict]:
    arts = []
    for p in sorted((ROOT / "content" / "articles").glob("*.md")):
        t = p.read_text()
        m = re.match(r"---json\n(.*?)\n---\n(.*)", t, re.S)
        if not m:
            continue
        meta = json.loads(m.group(1))
        meta["slug"] = p.stem
        meta["md"] = m.group(2)
        src = (meta.get("sources") or [{}])[0]
        meta["publisher"] = src.get("title", "").split(":")[0]
        arts.append(meta)
    arts.sort(key=lambda a: a["date"], reverse=True)
    return arts


def card_html(a: dict, rel: str, featured: bool = False) -> str:
    flag = '<span class="flag">Featured</span>' if featured else ""
    return (f'<a class="card{" featured" if featured else ""}" href="{rel}blog/{a["slug"]}/" data-cat="{a["category"]}">'
            f'<div class="thumb">{title_card(a)}</div><div class="body"><div><span class="tag">{CAT_LABEL.get(a["category"], a["category"])}</span> {flag}</div>'
            f'<h2>{E(a["title"])}</h2><p>{E(a["summary"])}</p>'
            f'<div class="foot"><span class="date">{fmt_date(a["date"])}</span><span class="arrow">→</span></div></div></a>')


def build_blog(arts: list[dict]) -> None:
    rel = "../"
    btns = '<button aria-pressed="true" data-f="all">All</button>' + "".join(
        f'<button aria-pressed="false" data-f="{k}">{v}</button>' for k, v in CAT_LABEL.items())
    if arts:
        cards = card_html(arts[0], rel, True) + '<div class="grid">' + "".join(card_html(a, rel) for a in arts[1:]) + "</div>"
    else:
        cards = '<div class="empty">No articles yet. The article workflow adds two a day.</div>'
    body = head("Blaze AI Desk Blog", "Blog", "AI news, model releases and HyperNix updates, written from linked sources. Two new articles a day.") + \
        f'<div class="wrap"><div class="meta-row"><span class="total">Total · {len(arts)}</span><div class="filters">{btns}</div></div>{cards}<div class="pager">Page 1 of 1</div></div>'
    js = """<script>document.querySelectorAll('.filters button').forEach(b=>b.onclick=()=>{
document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed',x===b));
document.querySelectorAll('.card').forEach(c=>c.style.display=(b.dataset.f==='all'||c.dataset.cat===b.dataset.f)?'':'none');});</script>"""
    w(OUT / "blog" / "index.html", page(rel, "blog/", "Blog", body, scripts=js))
    for a in arts:
        prose = markdown.markdown(a["md"], extensions=["extra", "sane_lists"])
        gen = "Written from the linked source by a template" if a.get("generated_by") == "template" else \
            f"Drafted by {a.get('generated_by')} from the linked source only; links are checked against the sources list"
        body = (f'<article class="article"><div class="kicker"><span class="tag">{CAT_LABEL.get(a["category"], a["category"])}</span>'
                f'<span class="date">{fmt_date(a["date"], True)}</span></div><h1>{E(a["title"])}</h1>'
                f'<div class="byline"><span class="date">{E(CFG["title"])}</span><span class="date">{E(gen)}</span></div>'
                f'<div class="prose">{prose}</div><p class="note"><a href="../">← All articles</a></p></article>')
        w(OUT / "blog" / a["slug"] / "index.html", page("../../", "blog/", a["title"], body))


def build_front(arts: list[dict], rs: dict, graphs: dict) -> None:
    rel = ""
    if arts:
        a = arts[0]
        lead = (f'<div class="lead"><a href="blog/{a["slug"]}/"><div class="thumb">{title_card(a)}</div></a>'
                f'<div><a class="kick" href="blog/">{CAT_LABEL[a["category"]]}</a><a href="blog/{a["slug"]}/"><h2>{E(a["title"])}</h2></a>'
                f'<p>{E(a["summary"])}</p><span class="when">{fmt_date(a["date"], True)}</span></div></div>')
        stories = "".join(
            f'<div class="story"><div><a class="kick" href="blog/">{CAT_LABEL[x["category"]]}</a><a href="blog/{x["slug"]}/"><h3>{E(x["title"])}</h3></a>'
            f'<p>{E(x["summary"])}</p><span class="when">{fmt_date(x["date"], True)}</span></div>'
            f'<a href="blog/{x["slug"]}/"><div class="thumb">{title_card(x)}</div></a></div>' for x in arts[1:16])
    else:
        lead, stories = '<div class="empty">The first articles arrive with the next article run.</div>', ""
    top = "".join(f'<li><span>{E(e["model"] or "?")}<span class="small">RSOSTB score {e["rsostb_score"]:,.0f} · v{e["benchmark_version"]}</span></span></li>'
                  for e in [x for x in rs.get("entries", []) if x.get("rsostb_score") is not None and x.get("kind") in (None, "model")][:5])
    best = "".join(f'<li><span>{E(p["model"])}<span class="small">{p["family"]} · avg {p["y"]:.1f} · ${p["x"]:.2f}/M tok</span></span></li>'
                   for p in sorted(graphs.get("scatter", {}).get("points", []), key=lambda p: -p["y"])[:5])
    rail = (f'<aside class="rail"><h4>RSOSTBTEST-pro leaders</h4><ol>{top or "<li><span>No data yet</span></li>"}</ol>'
            f'<h4>Top shared-benchmark average</h4><ol>{best or "<li><span>No data yet</span></li>"}</ol>'
            f'<p class="note">Figures link to their sources on the <a href="benchmarks/">benchmarks</a> and <a href="graphs/">graphs</a> pages.</p></aside>')
    body = (f'<div class="wrap"><div class="front-head"><h1>Artificial Intelligence</h1>'
            f'<span class="crumb"><a href="blog/">Blog</a> · <a href="graphs/">Graphs</a> · <a href="benchmarks/">Benchmarks</a></span></div>'
            f'<div class="front"><div>{lead}{stories}</div>{rail}</div></div>')
    w(OUT / "index.html", page(rel, "", "News", body))


def build_feed(arts: list[dict]) -> None:
    base = "https://trail-b1az3r.github.io" + CFG["base_url"]
    items = "".join(f"<item><title>{E(a['title'])}</title><link>{base}/blog/{a['slug']}/</link>"
                    f"<guid>{base}/blog/{a['slug']}/</guid><pubDate>{datetime.fromisoformat(a['date'].replace('Z', '+00:00')).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>"
                    f"<description>{E(a['summary'])}</description></item>" for a in arts[:40])
    w(OUT / "feed.xml", f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>{E(CFG["title"])}</title>'
                        f'<link>{base}/</link><description>{E(CFG["tagline"])}</description>{items}</channel></rss>')


def build_papers() -> None:
    papers = sorted((ROOT / "content" / "papers").glob("*.md"))
    if papers:
        items = "".join(f'<a class="card" href="{p.stem}/"><div class="body"><span class="tag">Paper</span><h2>{E(p.stem.replace("-", " ").title())}</h2></div></a>' for p in papers)
        for p in papers:
            w(OUT / "papers" / p.stem / "index.html",
              page("../../", "papers/", p.stem, f'<article class="article"><div class="prose">{markdown.markdown(p.read_text(), extensions=["extra"])}</div></article>'))
        inner = f'<div class="grid">{items}</div>'
    else:
        inner = '<div class="empty">No papers published yet. HyperNix papers are written only after Rayla approves each topic.</div>'
    body = head("Research", "Papers", "Technical papers on HyperNix: architecture, training on consumer GPUs and evaluation.") + \
        f'<div class="wrap"><div class="meta-row"><span class="total">Total · {len(papers)}</span></div>{inner}</div>'
    w(OUT / "papers" / "index.html", page("../", "papers/", "Papers", body))


# -------------------------------------------------------------- benchmarks
def build_benchmarks(rs: dict) -> None:
    ents = rs.get("entries", [])
    vers = sorted({str(e["benchmark_version"]) for e in ents if e.get("benchmark_version")})
    mets = ["reasoning", "coding", "knowledge", "instruction_following", "agentic", "safety"]
    rows = "".join(
        f'<tr data-v="{e["benchmark_version"]}"><td class="num">{i}</td><td>{E(str(e["model"]))}</td><td>{E(str(e.get("provider") or ""))}</td><td>{E(str(e.get("kind") or ""))}</td>'
        f'<td>v{e["benchmark_version"]}</td><td class="num">{e["rsostb_score"]:,.0f}</td><td class="num">{(e.get("normalized") or 0) * 100:.1f}</td>'
        + "".join(f'<td class="num">{e["metrics"].get(m, float("nan")):.1f}</td>' for m in mets)
        + f'<td class="num">{e.get("n_tasks") or ""}</td><td>{"yes" if e.get("full_run") else "no"}</td></tr>'
        for i, e in enumerate([x for x in ents if x.get("rsostb_score") is not None], 1))
    hdr = "".join(f'<th class="num">{m.replace("_", " ")}</th>' for m in mets)
    opts = '<option value="all">All versions</option>' + "".join(f'<option value="{v}">v{v}</option>' for v in vers)
    fetched = rs.get("fetched_at", "not fetched yet")
    body = head("Benchmarks", "RSOSTBTEST-pro", "Rayofire's Basic Orbital Strike Cannon Test (large): results from the public leaderboard, re-read daily.") + \
        f"""<div class="wrap"><div class="meta-row"><span class="total">Entries · {len(ents)}</span><select id="ver">{opts}</select></div>
<div class="tbl-wrap"><table id="rs"><thead><tr><th class="num">#</th><th>Model</th><th>Provider</th><th>Kind</th><th>Version</th><th class="num">RSOSTB score</th><th class="num">Normalized %</th>{hdr}<th class="num">Tasks</th><th>Full run</th></tr></thead>
<tbody>{rows or '<tr><td colspan="15">No data yet.</td></tr>'}</tbody></table></div>
<p class="note">Source: <a href="{E(rs.get('page', CFG['sources']['rsostbtest_page']))}">RSOSTBTEST-pro leaderboard</a> (<a href="{E(rs.get('source', CFG['sources']['rsostbtest']))}">leaderboard.json</a>), fetched {E(fetched)}. Scores are on the benchmark's own -500 to 150,000 scale; only compare runs of the same version.</p></div>"""
    js = """<script>
const t=document.getElementById('rs');document.getElementById('ver').onchange=e=>{for(const r of t.tBodies[0].rows)r.style.display=(e.target.value==='all'||r.dataset.v===e.target.value)?'':'none'};
t.tHead.onclick=e=>{const th=e.target.closest('th');if(!th)return;const i=[...th.parentNode.children].indexOf(th),num=th.classList.contains('num'),d=th.dataset.d=th.dataset.d==='1'?'-1':'1';
[...t.tBodies[0].rows].sort((a,b)=>{let x=a.cells[i].textContent.replace(/,/g,''),y=b.cells[i].textContent.replace(/,/g,'');return (num?(parseFloat(x)||0)-(parseFloat(y)||0):x.localeCompare(y))*d}).forEach(r=>t.tBodies[0].appendChild(r))};
</script>"""
    w(OUT / "benchmarks" / "index.html", page("../", "benchmarks/", "RSOSTBTEST-pro", body, scripts=js))


# ------------------------------------------------------------------ graphs
VERSION_RX = {
    "GPT": r"gpt-?(\d+(?:\.\d+)?)",
    "Claude": r"claude-(?:(?:opus|sonnet|haiku|instant)-)?(\d)(?:[-.](\d))?(?!\d)",
    "Qwen": r"qwen(\d+(?:\.\d+)?)",
    "DeepSeek": r"deepseek-(?:v|r)(\d+(?:\.\d+)?)",
    "Kimi": r"kimi-k(\d+(?:\.\d+)?)",
    "Gemini": r"gemini-(\d+(?:\.\d+)?)",
}


def version_of(fam: str, name: str) -> float | None:
    n = name.lower().replace(" ", "-").replace("_", "-")
    m = re.search(VERSION_RX[fam], n)
    if not m:
        return None
    if fam == "Claude":
        return float(m.group(1) + ("." + m.group(2) if m.group(2) else ""))
    try:
        return float(m.group(1))
    except ValueError:
        return None


def compute_graphs(bench: dict, pricing: dict) -> dict:
    rows = bench.get("rows", [])
    aliases = CFG.get("aliases", {})
    by_model: dict[str, dict] = defaultdict(lambda: {"scores": {}, "sources": {}})
    for r in rows:
        m = by_model[r["key"]]
        m.update(model=r["model"], family=r["family"], release_date=m.get("release_date") or r.get("release_date"))
        m["scores"][r["benchmark"]] = r["score"]
        m["sources"][r["benchmark"]] = r["source"]
    prices = {}
    pricing = {**pricing, "models": [p for p in pricing.get("models", []) if ":" not in p["id"]]}
    for p in pricing.get("models", []):
        k = aliases.get(p["key"], p["key"])
        if k in by_model and (k not in prices or p["blended_per_mtok"] < prices[k]["blended_per_mtok"]):
            prices[k] = p
    joined = {k: v for k, v in by_model.items() if k in prices}
    print(f"graphs: {len(by_model)} benchmarked models, {len(pricing.get('models', []))} priced, {len(joined)} matched")
    unmatched = sorted({p["key"] for p in pricing.get("models", [])} - set(prices))
    if unmatched:
        print("graphs: priced but unmatched keys (add to config aliases if they should match):", ", ".join(unmatched[:60]))

    # pick the largest benchmark set that enough priced models share
    allowed = set(CFG.get("graph_benchmarks") or [])  # percent-scored benchmarks only
    counts = Counter(b for v in joined.values() for b in v["scores"] if not allowed or b in allowed)
    # choose the benchmark set that covers the most families, then the most models
    from itertools import combinations
    top = [b for b, _ in counts.most_common(8)]
    best_key, shared, members = None, [], []
    for k in range(2, 6):
        for combo in combinations(top, k):
            mem = [key for key, v in joined.items() if all(b in v["scores"] for b in combo)]
            fams = len({joined[x]["family"] for x in mem})
            score = (fams, len(mem) >= 10, k >= 3, len(mem), k)
            if best_key is None or score > best_key:
                best_key, shared, members = score, list(combo), mem
    if not shared and counts:
        shared = [counts.most_common(1)[0][0]]
        members = [key for key, v in joined.items() if shared[0] in v["scores"]]
    points = []
    for key in members:
        v, p = joined[key], prices[key]
        points.append({"model": p.get("name", v["model"]).split(": ", 1)[-1], "epoch_name": v["model"], "family": v["family"], "x": p["blended_per_mtok"],
                       "y": round(statistics.mean(v["scores"][b] for b in shared), 2),
                       "scores": {b: v["scores"][b] for b in shared}, "price_src": p["source"],
                       "input": p["input_per_mtok"], "output": p["output_per_mtok"],
                       "bench_src": [v["sources"][b] for b in shared], "release_date": v.get("release_date")})
    # best model per family on the shared set, for the bar chart
    best = {}
    for pt in points:
        if pt["family"] not in best or pt["y"] > best[pt["family"]]["y"]:
            best[pt["family"]] = pt
    # joke chart: version number vs release date
    joke = []
    for key, v in by_model.items():
        ver = version_of(v["family"], v["model"])
        if ver is not None and 0 < ver <= 10 and v.get("release_date"):
            joke.append({"model": v["model"], "family": v["family"], "v": ver, "date": v["release_date"], "src": "Epoch AI release date"})
    seen = {j["model"].lower() for j in joke}
    for p in pricing.get("models", []):
        ver = version_of(p["family"], p["id"].split("/")[-1])
        if ver is not None and 0 < ver <= 10 and p.get("listed") and p["key"] not in by_model and p["name"].lower() not in seen:
            joke.append({"model": p["name"], "family": p["family"], "v": ver, "date": p["listed"], "src": "date listed on OpenRouter"})
    joke.sort(key=lambda j: j["date"])
    return {"scatter": {"benchmarks": shared, "points": sorted(points, key=lambda p: p["x"])},
            "bars": {"benchmarks": shared, "models": [best[f] for f in FAM if f in best]},
            "joke": joke, "families": {k: v["color"] for k, v in FAM.items()},
            "fetched": {"benchmarks": bench.get("fetched_at"), "pricing": pricing.get("fetched_at")}}


def build_graphs(g: dict, bench: dict, pricing: dict) -> None:
    sb = g["scatter"]["benchmarks"]
    bl = ", ".join(bname(b) for b in sb) or "none yet"
    src_line = (f'Benchmarks: <a href="{CFG["sources"]["benchmarks_page"]}">Epoch AI</a> (CC BY 4.0), fetched {E(str(bench.get("fetched_at")))}. '
                f'Prices: <a href="https://openrouter.ai/models">OpenRouter models API</a>, fetched {E(str(pricing.get("fetched_at")))}.')
    trs = "".join(
        f'<tr><td>{E(p["model"])}</td><td>{p["family"]}</td><td class="num">{p["y"]:.1f}</td>'
        + "".join(f'<td class="num">{p["scores"][b]:.1f}</td>' for b in sb)
        + f'<td class="num">${p["input"]:.2f}</td><td class="num">${p["output"]:.2f}</td><td class="num">${p["x"]:.2f}</td>'
        f'<td><a href="{E(p["price_src"])}">price</a> · ' + " ".join(f'<a href="{E(s)}">b{i + 1}</a>' for i, s in enumerate(p["bench_src"])) + "</td></tr>"
        for p in sorted(g["scatter"]["points"], key=lambda p: -p["y"]))
    legend = "".join(f'<span><i style="background:{c}"></i>{f}</span>' for f, c in g["families"].items())
    body = head("Graphs", "Graphs", "GPT, Claude, Qwen, DeepSeek, Kimi and Gemini compared on price and shared benchmarks. Rebuilt daily from the sources.") + f"""
<div class="wrap" style="padding-top:28px">
<section class="chart-block"><h2>Price vs. shared-benchmark average</h2>
<p class="sub">Each dot is one model. Y is the mean score on the benchmarks every plotted model has results for ({E(bl)}). X is the blended API price, (3 × input + 1 × output) / 4, in USD per million tokens, on a log scale. Where Epoch AI lists several reasoning settings for a model, its best reported score on each benchmark is used.</p>
<div class="legend">{legend}</div><svg class="chart" id="scatter" viewBox="0 0 960 520"></svg><p class="src">{src_line}</p></section>
<section class="chart-block"><h2>Best model per family on the shared benchmarks</h2>
<p class="sub">The highest-averaging model from each family above, scored on each shared benchmark (percent).</p>
<div class="legend">{legend}</div><svg class="chart" id="bars" viewBox="0 0 960 420"></svg><p class="src">{src_line}</p></section>
<section class="chart-block"><h2>The numbers behind the dots</h2><p class="sub">Every figure links to where it came from (b1, b2, … are the benchmark sources in the order above).</p>
<div class="tbl-wrap"><table><thead><tr><th>Model</th><th>Family</th><th class="num">Avg</th>{"".join(f'<th class="num">{E(bname(b))}</th>' for b in sb)}<th class="num">Input $/M</th><th class="num">Output $/M</th><th class="num">Blended $/M</th><th>Sources</th></tr></thead>
<tbody>{trs or '<tr><td colspan="9">No data yet.</td></tr>'}</tbody></table></div></section>
<section class="chart-block joke"><h2>Version number vs. release date</h2>
<p class="sub">Not a benchmark. Every GPT, Claude, Qwen, DeepSeek, Kimi and Gemini model we could date, by the version number in its name. Zoom in to read the Y axis.</p>
<div class="legend">{legend}</div><svg class="chart" id="joke" viewBox="0 0 960 460"></svg>
<p class="src">Release dates from <a href="{CFG['sources']['benchmarks_page']}">Epoch AI</a>; models Epoch doesn't list use the date they were listed on <a href="https://openrouter.ai/models">OpenRouter</a> (hollow dots). Version = the number in the model's name.</p></section>
</div>"""
    g["bench_names"] = {b: bname(b) for b in sb}
    w(OUT / "graphs" / "graphs.json", json.dumps(g))
    w(OUT / "graphs" / "index.html", page("../", "graphs/", "Graphs", body, scripts='<script src="../assets/charts.js"></script>'))


# -------------------------------------------------------------------- main
def w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(ROOT / "assets", OUT / "assets")
    shutil.copytree(ROOT / "data", OUT / "data", ignore=shutil.ignore_patterns("seen.json"))
    (OUT / ".nojekyll").write_text("")
    bench, pricing, rs = load("benchmarks.json", {}), load("pricing.json", {}), load("rsostbtest.json", {})
    arts = read_articles()
    g = compute_graphs(bench, pricing)
    build_front(arts, rs, g)
    build_blog(arts)
    build_papers()
    build_benchmarks(rs)
    build_graphs(g, bench, pricing)
    build_feed(arts)
    listing = "".join(f'<li><a href="{p.name}">{p.name}</a></li>' for p in sorted((OUT / "data").glob("*.json")))
    w(OUT / "data" / "index.html", page("../", "", "Raw data", head("Data", "Raw data", "The JSON files the site is built from, each with its source URL and fetch time.") + f'<div class="wrap prose"><ul>{listing}</ul></div>'))
    print(f"built {len(arts)} articles into {OUT}")


if __name__ == "__main__":
    main()
