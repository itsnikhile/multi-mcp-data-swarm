# Multi-MCP Data Intelligence Swarm — Design Spec

**Date:** 2026-03-27
**Status:** Draft

---

## Overview

A GitHub portfolio project demonstrating a multi-server MCP architecture where a single Claude agent orchestrates three specialized MCP servers to fetch live data, run analysis, and generate a formatted report — all from a single natural language prompt.

**Demo query example:**
> "Compare CO2 emissions for USA, China, and India over the last 20 years and generate a report"

---

## Goals

- Showcase MCP protocol usage with multiple cooperating servers
- Appeal to both recruiters (practical utility, clean README) and developers (clean architecture, readable code)
- Zero-auth public data source — anyone can clone and run it
- Produces a visible artifact (markdown report) as proof of work

---

## Architecture

```
User (CLI prompt)
        │
        ▼
┌─────────────────────┐
│  Python Orchestrator │  ← Claude agent via Anthropic SDK
│     main.py          │
└──────┬──────┬───────┘
       │      │      │
       ▼      ▼      ▼
  [Data MCP] [Code MCP] [Docs MCP]
  (fetch)    (analyze)  (report)
       │      │      │
       └──────┴──────┘
                │
                ▼
        reports/YYYY-MM-DD-<topic>.md
```

Each MCP server runs as a separate TypeScript/Node.js process. The orchestrator connects to all three via stdio transport.

**Claude's sequencing role:** Claude decides the call order autonomously via tool-use reasoning. The orchestrator system prompt instructs Claude to always: (1) fetch data first, (2) analyze it, (3) generate a report. This is enforced via the system prompt, not hardcoded chaining logic.

---

## Data Contracts

All tool inputs/outputs use JSON. Shared types:

```typescript
// A single data point returned by Data MCP
type DataPoint = {
  country: string;   // ISO 3-letter code e.g. "USA"
  year: number;
  value: number | null;
}

// Output of fetch_indicator / input to run_analysis
type DataPayload = {
  indicator: string;   // e.g. "EN.ATM.CO2E.PC"
  label: string;       // human-readable e.g. "CO2 emissions (metric tons per capita)"
  data: DataPoint[];
}

// Output of run_analysis / input to generate_report
type AnalysisSummary = {
  indicator: string;
  countries: string[];
  year_range: [number, number];
  per_country: {
    [country: string]: {
      min: number;
      max: number;
      mean: number;
      trend: "increasing" | "decreasing" | "stable";
      peak_year: number;
    }
  };
  top_country: string;
  notes: string[];   // notable findings as plain strings
}
```

---

## Components

### Orchestrator (`orchestrator/main.py`)
- Entry point: `python main.py "<natural language prompt>"`
- Uses `anthropic` Python SDK + `mcp` Python client
- Connects to all 3 MCP servers at startup via stdio
- System prompt instructs Claude: fetch → analyze → report sequence
- Streams Claude's reasoning to CLI, confirms saved report path at end

### Data MCP (`servers/data-mcp/`)
**Language:** TypeScript, compiled to `dist/index.js`, run with `node`
**Data source:** World Bank Open Data API (free, no API key)

**Tools:**
- `list_indicators()` — **dev utility only**, not called at runtime. Returns hardcoded list of supported indicator codes + labels (e.g. CO2, GDP, population). Listed in README for users to know what queries work.
- `fetch_indicator(countries: string[], indicator: string, start_year: number, end_year: number): DataPayload` — fetches time-series data from World Bank REST API, normalizes to `DataPayload`

**Stable smoke-test indicator:** `EN.ATM.CO2E.PC` (CO2 emissions per capita) — well-populated, reliable across all major countries.

### Code MCP (`servers/code-mcp/`)
**Language:** TypeScript, compiled to `dist/index.js`

**Python subprocess design:**
- A fixed Python script `src/analysis.py` is bundled with the server
- TypeScript spawns it via `child_process.spawn('python', [path.join(__dirname, '../src/analysis.py')])` — path resolved relative to `__dirname` to avoid CWD issues when invoked from project root
- Data is passed to the subprocess via **stdin as JSON**, result read from **stdout as JSON**
- `analysis.py` uses `pandas` + `numpy`, expected to be installed in the same Python environment used to run the orchestrator (`requirements.txt` includes `pandas numpy`)
- Subprocess errors (non-zero exit, stderr output) are caught by TypeScript and returned as MCP tool errors

**Tools:**
- `run_analysis(payload: DataPayload, analysis_type: "compare" | "trend" | "summary"): AnalysisSummary`
  - `"compare"` — side-by-side stats per country
  - `"trend"` — direction and rate of change over time
  - `"summary"` — descriptive stats only (min, max, mean)

### Docs MCP (`servers/docs-mcp/`)
**Language:** TypeScript, compiled to `dist/index.js`

**Tools:**
- `generate_report(title: string, summary: AnalysisSummary, raw_data: DataPayload): { filepath: string, content: string }` — writes a markdown report to `reports/YYYY-MM-DD-<slug>.md` and returns the path + full content
  - Report sections: Title, Date, Overview, Per-Country Stats table, Key Findings (bullet list), Raw Data table
- ~~`generate_insights`~~ — removed from v1 scope (duplicate of notes field in AnalysisSummary)

---

## Project Structure

```
multi-mcp-data-swarm/
├── README.md
├── orchestrator/
│   ├── main.py
│   └── requirements.txt      ← anthropic, mcp, pandas, numpy
├── servers/
│   ├── data-mcp/
│   │   ├── src/index.ts
│   │   ├── package.json
│   │   └── tsconfig.json
│   ├── code-mcp/
│   │   ├── src/
│   │   │   ├── index.ts
│   │   │   └── analysis.py   ← pandas analysis script
│   │   ├── package.json
│   │   └── tsconfig.json
│   └── docs-mcp/
│       ├── src/index.ts
│       ├── package.json
│       └── tsconfig.json
├── reports/                   ← gitignored, generated at runtime
└── .gitignore
```

---

## Setup

```bash
git clone https://github.com/<user>/multi-mcp-data-swarm
cd multi-mcp-data-swarm

# Install Python deps (includes pandas for code-mcp subprocess)
pip install -r orchestrator/requirements.txt

# Build all MCP servers
cd servers/data-mcp  && npm install && npm run build && cd ../..
cd servers/code-mcp  && npm install && npm run build && cd ../..
cd servers/docs-mcp  && npm install && npm run build && cd ../..

# Set API key
export ANTHROPIC_API_KEY=your_key_here

# Run
python orchestrator/main.py "Compare CO2 emissions for USA, China, and India (2000-2022)"
```

Each MCP server is invoked by the orchestrator as: `node servers/<name>/dist/index.js`

---

## Error Handling

- World Bank API failure: Data MCP returns MCP tool error with message; orchestrator surfaces it to CLI
- Python subprocess failure: stderr captured by Code MCP, returned as tool error with full message
- MCP server crash: orchestrator catches stdio disconnect, reports which server failed by name
- No retry logic in v1 (portfolio project scope)

---

## Testing

- Each server has a standalone `test.ts` that can be run with `npx ts-node src/test.ts`
- Orchestrator supports `--dry-run` flag: prints tool calls Claude would make, without hitting APIs
- One end-to-end smoke test using indicator `EN.ATM.CO2E.PC` for `["USA", "CHN"]` from 2000–2020

---

## Out of Scope (v1)

- Web UI or dashboard
- Multiple simultaneous queries
- Caching API responses
- Authentication / multi-user support
- Deployment (runs locally only)
- `list_indicators` as a runtime Claude tool
