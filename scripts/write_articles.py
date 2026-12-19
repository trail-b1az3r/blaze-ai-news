#!/usr/bin/env python3
"""Write new articles into content/articles/.

    python scripts/write_articles.py            # one article, next category in rotation
    python scripts/write_articles.py -n 2       # two articles
    python scripts/write_articles.py -c models  # force a category: ai-news | models | hypernix

Each article is built from one real source item (a feed post, a trending
Hugging Face model, or a HyperNix model update) and always ends with a
Sources list that the script writes itself, never the language model.

Writing modes
  * With LLM_BASE_URL and LLM_MODEL set, an OpenAI-compatible chat endpoint
    writes the body from the source text only. That can be LM Studio
    (http://localhost:1234/v1), OpenRouter, OpenAI or any compatible server.
    LLM_API_KEY is sent as a bearer token when set.
  * Without them, the script writes a short sourced brief: the facts the
    source gives, a short attributed quote, and the link.
Links in a model-written body that don't point at the article's own sources
are removed, so a model can't add citations that weren't checked.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config" / "site.json").read_text())
ART = ROOT / "content" / "articles"
SEEN = ROOT / "data" / "seen.json"
UA = {"User-Agent": "blaze-ai-desk/1.0 (article builder)"}
NOW = datetime.now(timezone.utc)


def get(url: str, timeout: int = 30) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def clean(text: str, limit: int | None = None) -> str:
    t = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    t = re.sub(r"\s+", " ", t).strip()
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    return t


def nice_date(s: str) -> str:
    from email.utils import parsedate_to_datetime
    for parse in (parsedate_to_datetime, lambda x: datetime.fromisoformat(x.replace("Z", "+00:00"))):
        try:
            return parse(s).strftime("%B %-d, %Y")
        except Exception:
            pass
    return ""


def slugify(s: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s.lower())).strip("-")[:70]


def load_seen() -> set[str]:
    return set(json.loads(SEEN.read_text())) if SEEN.exists() else set()


# ------------------------------------------------------------- candidates
def feed_items() -> list[dict]:
    items = []
    for url in CFG["feeds"]["ai-news"]:
        try:
            root = ET.fromstring(get(url))
        except Exception as exc:
            print(f"::warning::feed failed {url}: {exc!r}")
            continue
        ch_title = root.findtext("channel/title") or root.findtext("{http://www.w3.org/2005/Atom}title") or url
        for it in root.iter():
            tag = it.tag.split("}")[-1]
            if tag not in ("item", "entry"):
                continue
            f = {c.tag.split("}")[-1]: c for c in it}
            link = (f["link"].text or f["link"].get("href", "")) if "link" in f else ""
            title = clean(f["title"].text if "title" in f else "")
            summ = ""
            for k in ("description", "summary", "content", "encoded"):
                if k in f and (f[k].text or "").strip():
                    summ = f[k].text
                    break
            date = ""
            for k in ("pubDate", "published", "updated", "date"):
                if k in f and f[k].text:
                    date = f[k].text.strip()
                    break
            if title and link.startswith("http"):
                items.append({"category": "ai-news", "title": title, "url": link.strip(),
                              "summary": clean(summ, 600), "publisher": clean(ch_title),
                              "published": date})
    return items


def hf_models(url: str, category: str) -> list[dict]:
    try:
        data = json.loads(get(url))
    except Exception as exc:
        print(f"::warning::HF API failed {url}: {exc!r}")
        return []
    out = []
    for m in data:
        mid = m.get("id") or m.get("modelId")
        if not mid:
            continue
        stamp = (m.get("lastModified") or m.get("createdAt") or "")[:10]
        out.append({"category": category, "title": mid, "url": f"https://huggingface.co/{mid}",
                    "seen_key": f"https://huggingface.co/{mid}@{stamp}" if category == "hypernix" else None,
                    "publisher": "Hugging Face", "published": stamp,
                    "facts": {k: m.get(k) for k in ("pipeline_tag", "library_name", "likes", "downloads",
                                                   "createdAt", "lastModified") if m.get(k) is not None},
                    "tags": [t for t in (m.get("tags") or []) if ":" not in t][:8]})
    return out


def readme(mid: str) -> str:
    try:
        t = get(f"https://huggingface.co/{mid}/raw/main/README.md").decode("utf-8", "replace")
    except Exception:
        return ""
    t = re.sub(r"^---.*?---", "", t, flags=re.S)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return t[:4000]


def card_excerpt(card: str) -> str:
    """First real paragraph of a model card: no headings, tables, badges or code."""
    for para in re.split(r"\n\s*\n", card):
        p = para.strip()
        if not p or p[0] in "#|`>-*_" or p.startswith("```"):
            continue
        p = clean(p)
        if len(p) >= 80:
            return clean(p, 400)
    return ""


def candidates(cat: str) -> list[dict]:
    if cat == "ai-news":
        return feed_items()
    if cat == "models":
        return hf_models(CFG["hf_trending"], "models")
    if cat == "hypernix":
        out = []
        for a in CFG["hypernix_authors"]:
            out += hf_models(f"https://huggingface.co/api/models?author={a}&sort=lastModified&direction=-1&limit=20", "hypernix")
        return out
    raise SystemExit(f"unknown category {cat}")


# ---------------------------------------------------------------- writing
SYSTEM = (
    "You are a careful technology reporter. Write a news article in Markdown using ONLY the facts in the "
    "SOURCE block. Do not add numbers, names, dates, quotes or claims that are not in the source. If the "
    "source is thin, write a shorter article; never fill gaps. Attribute claims to the source ('according "
    "to ...'). No headline (it is added separately), no sources list (it is added separately), no links. "
    "Use 3 to 6 short paragraphs, optionally one '## ' subheading. Plain, neutral tone."
)


def llm_body(item: dict, source_text: str) -> str | None:
    base, model = os.environ.get("LLM_BASE_URL"), os.environ.get("LLM_MODEL")
    if not (base and model):
        return None
    body = json.dumps({"model": model, "temperature": 0.3, "messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"SOURCE ({item['publisher']}, {item['url']}):\n{source_text}"}]}).encode()
    hdr = {"Content-Type": "application/json", **UA}
    if os.environ.get("LLM_API_KEY"):
        hdr["Authorization"] = f"Bearer {os.environ['LLM_API_KEY']}"
    try:
        req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body, headers=hdr)
        with urllib.request.urlopen(req, timeout=180) as r:
            text = json.loads(r.read())["choices"][0]["message"]["content"]
    except Exception as exc:
        print(f"::warning::LLM call failed, using brief: {exc!r}")
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    allowed = {item["url"]}
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)",
                  lambda m: m.group(0) if m.group(2) in allowed else m.group(1), text)
    return text if len(text) > 200 else None


def brief(item: dict, card: str) -> str:
    cat = item["category"]
    if cat == "ai-news":
        when = nice_date(item["published"])
        parts = [f"{item['publisher']} published **{item['title']}**" + (f" on {when}." if when else ".")]
        if item.get("summary"):
            parts.append(f"From the post:\n\n> {item['summary']}")
        parts.append(f"The full post is on [{item['publisher']}]({item['url']}).")
        return "\n\n".join(parts)
    f = item.get("facts", {})
    lines = [f"**{item['title']}** is " + ("trending on Hugging Face." if cat == "models"
                                           else "a HyperNix model on Hugging Face that was updated recently.")]
    facts = []
    for k, label in (("pipeline_tag", "Task"), ("library_name", "Library"), ("likes", "Likes"),
                     ("downloads", "Downloads (last 30 days)"), ("createdAt", "Created"),
                     ("lastModified", "Last updated")):
        if k in f:
            v = f[k][:10] if k in ("createdAt", "lastModified") else f[k]
            facts.append(f"- **{label}:** {v}")
    if item.get("tags"):
        facts.append("- **Tags:** " + ", ".join(item["tags"]))
    if facts:
        lines.append(f"From the Hugging Face API on {NOW:%B %-d, %Y}:\n\n" + "\n".join(facts))
    if card:
        first = card_excerpt(card)
        if first:
            lines.append(f"From the model card:\n\n> {first}")
    lines.append(f"The model page is [{item['title']}]({item['url']}).")
    return "\n\n".join(lines)


def write_one(cat: str, seen: set[str]) -> str | None:
    pool = [c for c in candidates(cat) if (c.get("seen_key") or c["url"]) not in seen]
    if not pool:
        print(f"no new items for {cat}")
        return None
    item = pool[0]
    card = readme(item["title"]) if cat in ("models", "hypernix") else ""
    source_text = item.get("summary", "") if cat == "ai-news" else (
        json.dumps(item.get("facts", {})) + "\nTags: " + ", ".join(item.get("tags", [])) + "\n\nMODEL CARD:\n" + card)
    body = llm_body(item, f"Title: {item['title']}\nPublished: {item['published']}\n{source_text}")
    mode = os.environ.get("LLM_MODEL") if body else "template"
    body = body or brief(item, card)
    title = item["title"] if cat == "ai-news" else (
        f"Trending on Hugging Face: {item['title']}" if cat == "models" else f"HyperNix update: {item['title']}")
    if cat == "ai-news":
        summary = clean(item.get("summary"), 220) or f"{item['publisher']} published {item['title']}."
    else:
        f = item.get("facts", {})
        bits = ", ".join(str(f[k]) for k in ("pipeline_tag", "library_name") if k in f)
        summary = (f"{item['title']} is trending on Hugging Face" if cat == "models"
                   else f"{item['title']} was updated on Hugging Face") + (f" ({bits})." if bits else ".")
    meta = {"title": title, "date": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "category": cat,
            "summary": summary, "generated_by": mode,
            "sources": [{"title": f"{item['publisher']}: {item['title']}", "url": item["url"],
                         "accessed": NOW.strftime("%Y-%m-%d")}]}
    sources_md = "\n".join(f"- [{s['title']}]({s['url']}) (accessed {s['accessed']})" for s in meta["sources"])
    text = f"---json\n{json.dumps(meta, indent=1, ensure_ascii=False)}\n---\n{body}\n\n## Sources\n\n{sources_md}\n"
    path = ART / f"{NOW:%Y-%m-%d}-{slugify(title)}.md"
    path.write_text(text)
    seen.add(item.get("seen_key") or item["url"])
    print(f"wrote {path.relative_to(ROOT)} ({mode})")
    return str(path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=1)
    ap.add_argument("-c", "--category")
    a = ap.parse_args()
    ART.mkdir(parents=True, exist_ok=True)
    seen = load_seen()
    order = CFG["category_order"]
    made = 0
    for i in range(a.n):
        cat = a.category or order[len(list(ART.glob("*.md"))) % len(order)]
        if write_one(cat, seen) or (cat != "ai-news" and write_one("ai-news", seen)):
            made += 1
    SEEN.write_text(json.dumps(sorted(seen), indent=0) + "\n")
    print(f"articles written: {made}")
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
