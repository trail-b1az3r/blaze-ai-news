# Blaze AI Desk

A static site for GitHub Pages with:

- **News** front page and **Blog**: AI news, trending models and HyperNix updates, two new articles a day.
- **Papers**: HyperNix papers (written only after each topic is approved).
- **Benchmarks**: the RSOSTBTEST-pro leaderboard, read from its Hugging Face Space.
- **Graphs**: price vs. shared-benchmark average, best model per family per benchmark, and the
  version-number-vs-release-date chart, for GPT, Claude, Qwen, DeepSeek, Kimi and Gemini.

Nothing on the site is typed in by hand. Every number comes from a source that is fetched,
stored in `data/` with its URL and fetch time, and linked next to the figure.

| Data | Source |
|---|---|
| Benchmark scores, release dates | [Epoch AI benchmarking hub](https://epoch.ai/benchmarks) `benchmark_data.zip` (CC BY 4.0) |
| API prices | [OpenRouter models API](https://openrouter.ai/api/v1/models) |
| RSOSTBTEST-pro | [`leaderboard.json`](https://huggingface.co/spaces/ray0rf1re/RSOSTBTEST-pro) |

## Layout

```
config/site.json          families, colors, feeds, benchmark names, aliases
scripts/fetch_data.py     refresh data/*.json from the sources
scripts/write_articles.py write new articles into content/articles/
scripts/build_site.py     build _site/ from content/ and data/
assets/                   style.css, charts.js (plain SVG, no libraries)
content/articles/         one Markdown file per article (JSON front matter)
content/papers/           one Markdown file per paper
.github/workflows/        site.yml (build + deploy, daily data refresh),
                          articles.yml (two articles a day), preview.yml (screenshots)
```

## Run it locally

```sh
pip install -r requirements.txt
python scripts/fetch_data.py
python scripts/write_articles.py -n 2       # or -c models / -c hypernix / -c ai-news
python scripts/build_site.py
python -m http.server -d _site 8000
```

## Articles

`write_articles.py` takes one real item per article (a post from the feeds in
`config/site.json`, a trending Hugging Face model, or a recently updated model from
`ray0rf1re` / `hyperNix-ai`) and always ends the article with a Sources list it writes itself.

- **Default:** a short sourced brief, built only from what the source says.
- **With a model:** set `LLM_BASE_URL` and `LLM_MODEL` (and `LLM_API_KEY` if the server needs one)
  and an OpenAI-compatible endpoint writes the body from the source text only. Examples:
  LM Studio `http://localhost:1234/v1`, OpenRouter `https://openrouter.ai/api/v1`.
  Links that don't point at the article's own source are stripped.

In GitHub Actions, set them as repository **variables** `LLM_BASE_URL`, `LLM_MODEL` and the
**secret** `LLM_API_KEY`. The `articles.yml` schedule runs at 6:05 AM and 6:05 PM Pacific and
writes one article each time.

## Going live

Pages deploys only when the repository variable `DEPLOY_PAGES` is `true`
(Settings → Pages → Source: GitHub Actions). A private repository needs a paid GitHub
plan for Pages; on a free plan, make the repository public first.

## Graph notes

- Price is blended as (3 × input + 1 × output) / 4 USD per million tokens.
- The shared-benchmark set is chosen automatically: the benchmarks that cover the most
  families and models among the priced models. The page names the set it used.
- Model names are matched between Epoch AI and OpenRouter after normalising them. The build
  log prints priced models that didn't match; add `"openrouter-key": "epoch-key"` pairs to
  `aliases` in `config/site.json` to join them.
