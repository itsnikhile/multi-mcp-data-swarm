# Multi-MCP Data Intelligence Swarm

[![CI](https://github.com/itsnikhile/multi-mcp-data-swarm/actions/workflows/ci.yml/badge.svg)](https://github.com/itsnikhile/multi-mcp-data-swarm/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![MCP](https://img.shields.io/badge/MCP-3%20servers-8A63D2)
![TypeScript](https://img.shields.io/badge/servers-TypeScript-3178C6?logo=typescript&logoColor=white)
![Python](https://img.shields.io/badge/orchestrator-Python-3776AB?logo=python&logoColor=white)

A Claude agent that orchestrates **three MCP servers** to fetch live World Bank data, analyze it with pandas, and write a markdown report — from one natural-language prompt.

<p align="center">
  <img src="docs/assets/how-it-works.gif" width="900"
       alt="Animated diagram: the user's prompt goes to the Claude agent, which calls fetch_indicator on data-mcp (World Bank API), run_analysis on code-mcp (pandas), then generate_report on docs-mcp (writes reports/*.md). Each server saves its output to .swarm-cache and returns only a reference, which Claude passes to the next tool.">
</p>

```bash
python orchestrator/main.py "Compare CO2 emissions per capita for USA, China and India (2000-2022)"
```

## How it works

| Server | Language | Tool | Does |
|---|---|---|---|
| `data-mcp` | TypeScript | `fetch_indicator`, `list_indicators` | Fetches World Bank time series (all result pages), validates input, caches the dataset, returns a `data_ref` + per-country coverage |
| `code-mcp` | TypeScript + Python | `run_analysis` | Runs `analysis.py` (pandas) on a `data_ref`: min / max / mean, % change, peak year, scale-aware trend; returns an `analysis_ref` |
| `docs-mcp` | TypeScript | `generate_report` | Builds a markdown report from a `data_ref` + `analysis_ref`, checks they match, saves to `reports/` |
| Orchestrator | Python | — | Starts the servers over stdio, gives Claude their tools, runs the tool-use loop (max turns, tool errors returned to Claude) |

**References instead of payloads.** Servers share artifacts through `.swarm-cache/` and hand Claude a short reference (`data-3f9a1c2b7e10`). Claude passes references between tools instead of re-typing the dataset as tool input, so the report's numbers are byte-for-byte the fetched numbers, and large datasets stay out of the context window. Refs are validated (`^(data|analysis)-[a-f0-9]{12}$`), so a tool call can't read arbitrary files.

## Setup

Requires Python 3.11+, Node.js 18+, and an [Anthropic API key](https://console.anthropic.com/) for agent mode.

```bash
git clone https://github.com/itsnikhile/multi-mcp-data-swarm.git
cd multi-mcp-data-swarm

pip install -r orchestrator/requirements.txt
for s in data-mcp code-mcp docs-mcp; do (cd servers/$s && npm ci && npm run build); done
```

## Run

**Agent mode** — Claude plans the calls:

```bash
export ANTHROPIC_API_KEY=your_key
python orchestrator/main.py "Show GDP trends for USA, Germany and Japan since 2000"
```

The model defaults to `claude-sonnet-5-5`; override with `--model` or `SWARM_MODEL`.

**Dry run** — same servers and pipeline, **no Anthropic API call** (still uses the free World Bank API):

```bash
python orchestrator/main.py --dry-run --countries USA,CHN,IND \
  --indicator EN.GHG.CO2.PC.CE.AR5 --start 2000 --end 2022 --analysis trend
```

**Fully offline** — point `data-mcp` at the bundled synthetic fixture instead of the API:

```bash
WORLD_BANK_FIXTURE=tests/fixtures/worldbank_synthetic.json python orchestrator/main.py --dry-run
```

Reports are saved as `reports/YYYY-MM-DD-<title>.md`.

## Indicators

| Code | Name |
|---|---|
| `EN.GHG.CO2.PC.CE.AR5` | CO2 emissions excluding LULUCF per capita (t CO2e/capita) |
| `NY.GDP.MKTP.CD` | GDP (current US$) |
| `NY.GDP.PCAP.CD` | GDP per capita (current US$) |
| `SP.POP.TOTL` | Population, total |
| `EG.USE.PCAP.KG.OE` | Energy use (kg of oil equivalent per capita) |
| `SH.DYN.MORT` | Mortality rate, under-5 (per 1,000 live births) |

Any World Bank indicator code works; these are the ones `list_indicators` suggests. The older CO2 code `EN.ATM.CO2E.PC` has been archived by the World Bank and now returns *"The indicator was not found"*, which `data-mcp` passes through as a clear error.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -v tests        # needs the servers built (npm run build)
```

- `tests/test_analysis.py` covers the analysis rules:
  - trends are judged relative to the data's scale;
  - real years are used, gaps included;
  - nulls are dropped;
  - all-null and invalid inputs give clear errors.
- `tests/test_pipeline_e2e.py` starts the three real Node servers and runs fetch → analyze → report against the fixture. It also checks:
  - input validation;
  - path-traversal refs are rejected;
  - `fetch_indicator` returns a ref, not the raw data.

CI runs both, plus `ruff` and an offline dry run, on every push.

## Project structure

```
multi-mcp-data-swarm/
├── orchestrator/main.py          # Claude agent + MCP client, --dry-run pipeline
├── servers/
│   ├── data-mcp/src/             # World Bank fetcher (index.ts) + cache.ts
│   ├── code-mcp/src/             # MCP wrapper (index.ts) + analysis.py
│   └── docs-mcp/src/             # Markdown report generator
├── tests/                        # pytest: unit + end-to-end, synthetic fixture
├── scripts/render_readme_gif.py  # regenerates docs/assets/how-it-works.gif
└── reports/, .swarm-cache/       # generated (gitignored)
```

## License

[MIT](LICENSE)
