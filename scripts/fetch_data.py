#!/usr/bin/env python3
"""Fetch benchmark, pricing and RSOSTBTEST-pro data into data/*.json.

Every record keeps the URL it came from and the time it was fetched, so the
site can show a source link and date next to every figure. Nothing here is
typed in by hand: if a source can't be reached, the previous file is kept and
the failure is printed, so the site never shows made-up numbers.

Sources
  pricing     OpenRouter public models API (list price per token, USD)
  benchmarks  Epoch AI benchmarking hub, benchmark_data.zip (CC BY 4.0)
  rsostbtest  RSOSTBTEST-pro leaderboard.json on Hugging Face
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config" / "site.json").read_text())
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
UA = {"User-Agent": "blaze-ai-desk/1.0 (static site data fetch)"}


def get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def write(name: str, obj) -> None:
    (DATA / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote data/{name}")


def family_of(text: str, key: str = "match") -> str | None:
    t = text.lower()
    for fam, spec in CFG["families"].items():
        if re.search(spec[key], t):
            return fam
    return None


def norm(name: str) -> str:
    """Normalise a model name so Epoch and OpenRouter names can be matched."""
    n = name.lower().strip()
    n = n.split("/")[-1]
    n = re.sub(r"\(.*?\)", "", n)
    n = re.sub(r"_.*$", "", n)                      # epoch effort suffixes, e.g. _high
    n = re.sub(r"[-_ ]?(20\d{2})[-_]?\d{2}[-_]?\d{2}", "", n)  # date stamps
    n = re.sub(r"-(preview|latest|exp|experimental)(-\d+)?$", "", n)
    n = re.sub(r":.*$", "", n)                      # openrouter :free / :thinking
    n = re.sub(r"-(instruct|chat|it)$", "", n)
    n = n.replace(".", "-").replace(" ", "-")
    n = re.sub(r"[^a-z0-9-]", "", n)
    n = re.sub(r"-+", "-", n).strip("-")
    return n


# ---------------------------------------------------------------- pricing
def fetch_pricing() -> None:
    url = CFG["sources"]["pricing"]
    raw = json.loads(get(url))
    out = []
    for m in raw.get("data", []):
        mid = m.get("id", "")
        fam = family_of(mid, "openrouter")
        if not fam or ":" in mid:  # skip :free, :batch, :thinking and other variant listings
            continue
        p = m.get("pricing") or {}
        try:
            pin = float(p.get("prompt", "nan")) * 1e6
            pout = float(p.get("completion", "nan")) * 1e6
        except ValueError:
            continue
        if not (pin > 0 and pout > 0):
            continue
        created = m.get("created")
        out.append({
            "id": mid,
            "name": m.get("name", mid),
            "family": fam,
            "key": norm(mid),
            "input_per_mtok": round(pin, 4),
            "output_per_mtok": round(pout, 4),
            "blended_per_mtok": round((3 * pin + pout) / 4, 4),
            "listed": datetime.fromtimestamp(created, timezone.utc).strftime("%Y-%m-%d") if created else None,
            "source": f"https://openrouter.ai/{mid}",
        })
    write("pricing.json", {"fetched_at": NOW, "source": url,
                           "note": "USD per 1M tokens. Blended = (3 x input + 1 x output) / 4.",
                           "models": sorted(out, key=lambda x: x["id"])})


# ------------------------------------------------------------- benchmarks
def pick(row: dict, *cands: str) -> str | None:
    low = {k.lower().strip(): k for k in row}
    for c in cands:
        if c in low and str(row[low[c]]).strip():
            return str(row[low[c]]).strip()
    for c in cands:  # substring fallback
        for lk, k in low.items():
            if c in lk and str(row[k]).strip():
                return str(row[k]).strip()
    return None


def to_score(v: str | None) -> float | None:
    if v is None:
        return None
    v = v.replace("%", "").strip()
    try:
        x = float(v)
    except ValueError:
        return None
    return x * 100 if 0 <= x <= 1.0 else x


def fetch_benchmarks() -> None:
    url = CFG["sources"]["benchmarks"]
    zf = zipfile.ZipFile(io.BytesIO(get(url, 180)))
    names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
    print("epoch zip csv files:", names)
    rows_out: dict[tuple, dict] = {}
    for n in names:
        bench = Path(n).stem
        if bench.lower() in {"benchmarks_runs", "models", "organizations"}:
            continue
        text = zf.read(n).decode("utf-8", "replace")
        rdr = csv.DictReader(io.StringIO(text))
        if n == names[0] or "gpqa" in n.lower():
            print(f"columns in {n}:", rdr.fieldnames)
        for r in rdr:
            model = pick(r, "model version", "model", "model name", "name")
            if not model:
                continue
            fam = family_of(model)
            if not fam:
                continue
            score = to_score(pick(r, "best score (across scorers)", "mean_score", "score", "accuracy", "eci"))
            if score is None:
                continue
            date = pick(r, "release date", "publication date", "date")
            src = pick(r, "source link", "source", "link", "url") or CFG["sources"]["benchmarks_page"]
            if not src.startswith("http"):
                src = CFG["sources"]["benchmarks_page"]
            k = (norm(model), bench)
            prev = rows_out.get(k)
            if prev is None or score > prev["score"]:
                rows_out[k] = {"model": model, "key": k[0], "family": fam, "benchmark": bench,
                               "score": round(score, 2), "release_date": (date or "")[:10] or None,
                               "source": src}
    rows = sorted(rows_out.values(), key=lambda x: (x["benchmark"], x["key"]))
    print(f"benchmark rows kept: {len(rows)}")
    write("benchmarks.json", {"fetched_at": NOW, "source": url,
                              "credit": "Epoch AI, 'Capabilities & benchmarking', epoch.ai, CC BY 4.0",
                              "rows": rows})


# ------------------------------------------------------------- rsostbtest
def fetch_rsostbtest() -> None:
    url = CFG["sources"]["rsostbtest"]
    lb = json.loads(get(url))
    ents = []
    for e in lb.get("entries", []):
        m = e.get("model") or {}
        s = e.get("scores") or {}
        met = s.get("metrics") or {}
        ents.append({
            "model": m.get("name"), "provider": m.get("provider"), "kind": m.get("kind"),
            "benchmark_version": e.get("benchmark_version"), "dataset_version": e.get("dataset_version"),
            "full_run": e.get("full_run"), "coverage": e.get("coverage"), "n_tasks": e.get("n_tasks"),
            "rsostb_score": s.get("rsostb_score"), "normalized": s.get("normalized"),
            "metrics": {k: v for k, v in met.items() if k != "rsostb_score"},
            "categories": s.get("categories") or {},
        })
    ents.sort(key=lambda x: (x["rsostb_score"] or -1e9), reverse=True)
    write("rsostbtest.json", {"fetched_at": NOW, "source": url, "page": CFG["sources"]["rsostbtest_page"],
                              "benchmark": lb.get("benchmark"), "versions": lb.get("benchmark_versions"),
                              "categories": lb.get("categories", {}), "entries": ents})


def main() -> int:
    which = sys.argv[1:] or ["pricing", "benchmarks", "rsostbtest"]
    failed = []
    for w in which:
        try:
            {"pricing": fetch_pricing, "benchmarks": fetch_benchmarks, "rsostbtest": fetch_rsostbtest}[w]()
        except Exception as exc:  # keep the previous file; never invent data
            print(f"::warning::{w} fetch failed, keeping previous data: {exc!r}")
            failed.append(w)
    return 0 if len(failed) < len(which) else 1


if __name__ == "__main__":
    sys.exit(main())
