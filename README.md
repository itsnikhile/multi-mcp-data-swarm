# Multi-MCP Data Intelligence Swarm

A Python Claude agent that orchestrates **3 specialized MCP servers** to fetch live World Bank data, run statistical analysis, and generate a formatted markdown report — all from a single natural language prompt.

## Architecture

```
You → [Claude Agent (Python)] → [data-mcp]  →  World Bank API
                              → [code-mcp]  →  pandas / numpy
                              → [docs-mcp]  →  Markdown Report
```

| Server | Language | Role |
|--------|----------|------|
| `data-mcp` | TypeScript | Fetches time-series data from World Bank Open Data API |
| `code-mcp` | TypeScript + Python | Runs statistical analysis with pandas |
| `docs-mcp` | TypeScript | Generates formatted markdown reports |
| Orchestrator | Python | Claude agent that coordinates all three servers |

## Demo

```bash
python orchestrator/main.py "Compare CO2 emissions for USA, China, and India (2000-2022)"
```

Claude autonomously calls the three servers in sequence and saves a report to `reports/`.

## Supported Indicators

| Code | Name |
|------|------|
| `EN.ATM.CO2E.PC` | CO2 emissions (metric tons per capita) |
| `NY.GDP.MKTP.CD` | GDP (current US$) |
| `SP.POP.TOTL` | Population, total |
| `EG.USE.PCAP.KG.OE` | Energy use (kg of oil equivalent per capita) |
| `SH.DYN.MORT` | Mortality rate, under-5 (per 1,000 live births) |

Data sourced from the [World Bank Open Data API](https://data.worldbank.org/) — free, no API key required.

## Setup

### Prerequisites

- Python 3.11+
- Node.js 18+
- An [Anthropic API key](https://console.anthropic.com/)

### Install

```bash
git clone https://github.com/<your-username>/multi-mcp-data-swarm
cd multi-mcp-data-swarm

# Python dependencies
pip install -r orchestrator/requirements.txt

# Build all MCP servers
cd servers/data-mcp  && npm install && npm run build && cd ../..
cd servers/code-mcp  && npm install && npm run build && cd ../..
cd servers/docs-mcp  && npm install && npm run build && cd ../..
```

### Run

```bash
export ANTHROPIC_API_KEY=your_key_here

python orchestrator/main.py "Compare CO2 emissions for USA, China, and India (2000-2022)"
```

The report will be saved to `reports/YYYY-MM-DD-<slug>.md`.

### Dry Run (no external API calls)

```bash
python orchestrator/main.py "Your query here" --dry-run
```

## Example Queries

```bash
python orchestrator/main.py "Compare CO2 emissions for USA and China from 2000 to 2022"
python orchestrator/main.py "Show GDP trends for USA, Germany, and Japan over the last 20 years"
python orchestrator/main.py "Analyze population growth for India and Nigeria since 1990"
python orchestrator/main.py "Compare energy use per capita for USA, CHN, and DEU"
```

## How It Works

1. **Orchestrator** (`orchestrator/main.py`) starts all 3 MCP servers as subprocesses and connects to them simultaneously via stdio using Python's `AsyncExitStack`
2. **Claude** receives your prompt and all available tools, then decides the call sequence autonomously guided by a system prompt
3. **data-mcp** fetches time-series data from the World Bank REST API and returns it as structured JSON
4. **code-mcp** receives the data, passes it to a bundled `analysis.py` script via stdin, and returns statistical findings
5. **docs-mcp** takes the analysis output and generates a structured markdown report saved to `reports/`

## Project Structure

```
multi-mcp-data-swarm/
├── orchestrator/
│   ├── main.py              # Claude agent + multi-server MCP client
│   └── requirements.txt
├── servers/
│   ├── data-mcp/src/        # World Bank API fetcher
│   ├── code-mcp/src/        # pandas analysis (TypeScript + Python)
│   └── docs-mcp/src/        # Markdown report generator
└── reports/                 # Generated reports (gitignored)
```
