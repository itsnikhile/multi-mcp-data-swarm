# Multi-MCP Data Intelligence Swarm Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python Claude agent that orchestrates 3 TypeScript MCP servers (Data, Code, Docs) to fetch World Bank data, run pandas analysis, and save a markdown report — all from a single CLI prompt.

**Architecture:** Python orchestrator connects to 3 TypeScript/Node.js MCP servers via stdio transport using AsyncExitStack. Claude decides tool call order autonomously guided by a system prompt enforcing fetch→analyze→report sequence.

**Tech Stack:** Python 3.11+, anthropic SDK, mcp Python client, TypeScript, @modelcontextprotocol/sdk, World Bank REST API, pandas, numpy

---

## File Map

```
multi-mcp-data-swarm/
├── .gitignore
├── README.md
├── orchestrator/
│   ├── main.py                     ← Claude agent + MCP client
│   └── requirements.txt
├── servers/
│   ├── data-mcp/
│   │   ├── src/index.ts            ← fetch_indicator tool
│   │   ├── package.json
│   │   └── tsconfig.json
│   ├── code-mcp/
│   │   ├── src/index.ts            ← run_analysis tool (spawns analysis.py)
│   │   ├── src/analysis.py         ← pandas analysis script
│   │   ├── package.json
│   │   └── tsconfig.json
│   └── docs-mcp/
│       ├── src/index.ts            ← generate_report tool
│       ├── package.json
│       └── tsconfig.json
└── reports/                        ← gitignored, generated at runtime
```

---

## Task 1: Project Scaffolding

**Files:**
- Create: `.gitignore`
- Create: `orchestrator/requirements.txt`
- Create: `servers/data-mcp/package.json`
- Create: `servers/data-mcp/tsconfig.json`
- Create: `servers/code-mcp/package.json`
- Create: `servers/code-mcp/tsconfig.json`
- Create: `servers/docs-mcp/package.json`
- Create: `servers/docs-mcp/tsconfig.json`

- [ ] **Step 1: Create .gitignore**

```
node_modules/
dist/
reports/
__pycache__/
*.pyc
.env
```

- [ ] **Step 2: Create orchestrator/requirements.txt**

```
anthropic>=0.40.0
mcp>=1.0.0
pandas>=2.0.0
numpy>=1.24.0
```

- [ ] **Step 3: Create servers/data-mcp/package.json**

```json
{
  "name": "data-mcp",
  "version": "1.0.0",
  "description": "MCP server for fetching World Bank data",
  "type": "module",
  "scripts": {
    "build": "tsc",
    "start": "node dist/index.js"
  },
  "dependencies": {
    "@modelcontextprotocol/sdk": "^1.0.0"
  },
  "devDependencies": {
    "typescript": "^5.0.0",
    "@types/node": "^20.0.0"
  }
}
```

- [ ] **Step 4: Create servers/data-mcp/tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "Node16",
    "moduleResolution": "Node16",
    "outDir": "./dist",
    "rootDir": "./src",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true
  },
  "include": ["src/**/*"]
}
```

- [ ] **Step 5: Create servers/code-mcp/package.json**

```json
{
  "name": "code-mcp",
  "version": "1.0.0",
  "description": "MCP server for running pandas analysis",
  "type": "module",
  "scripts": {
    "build": "tsc",
    "start": "node dist/index.js"
  },
  "dependencies": {
    "@modelcontextprotocol/sdk": "^1.0.0"
  },
  "devDependencies": {
    "typescript": "^5.0.0",
    "@types/node": "^20.0.0"
  }
}
```

- [ ] **Step 6: Create servers/code-mcp/tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "Node16",
    "moduleResolution": "Node16",
    "outDir": "./dist",
    "rootDir": "./src",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true
  },
  "include": ["src/**/*"]
}
```

- [ ] **Step 7: Create servers/docs-mcp/package.json**

```json
{
  "name": "docs-mcp",
  "version": "1.0.0",
  "description": "MCP server for generating markdown reports",
  "type": "module",
  "scripts": {
    "build": "tsc",
    "start": "node dist/index.js"
  },
  "dependencies": {
    "@modelcontextprotocol/sdk": "^1.0.0"
  },
  "devDependencies": {
    "typescript": "^5.0.0",
    "@types/node": "^20.0.0"
  }
}
```

- [ ] **Step 8: Create servers/docs-mcp/tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "Node16",
    "moduleResolution": "Node16",
    "outDir": "./dist",
    "rootDir": "./src",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true
  },
  "include": ["src/**/*"]
}
```

- [ ] **Step 9: Install npm deps and verify**

```bash
cd servers/data-mcp && npm install && cd ../..
cd servers/code-mcp && npm install && cd ../..
cd servers/docs-mcp && npm install && cd ../..
```

Expected: `node_modules/` created in each server dir, no errors.

- [ ] **Step 10: Install Python deps**

```bash
pip install -r orchestrator/requirements.txt
```

Expected: anthropic, mcp, pandas, numpy installed without errors.

- [ ] **Step 11: Commit**

```bash
git add .gitignore orchestrator/requirements.txt servers/data-mcp/package.json servers/data-mcp/package-lock.json servers/data-mcp/tsconfig.json servers/code-mcp/package.json servers/code-mcp/package-lock.json servers/code-mcp/tsconfig.json servers/docs-mcp/package.json servers/docs-mcp/package-lock.json servers/docs-mcp/tsconfig.json
git commit -m "chore: project scaffolding — 3 MCP server packages + Python deps"
```

---

## Task 2: Data MCP Server

**Files:**
- Create: `servers/data-mcp/src/index.ts`

- [ ] **Step 1: Create servers/data-mcp/src/index.ts**

```typescript
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";

// ---- Types matching spec data contracts ----
interface DataPoint {
  country: string;
  year: number;
  value: number | null;
}

interface DataPayload {
  indicator: string;
  label: string;
  data: DataPoint[];
}

// ---- World Bank API ----
async function fetchFromWorldBank(
  countries: string[],
  indicator: string,
  startYear: number,
  endYear: number
): Promise<DataPayload> {
  const countryStr = countries.join(";");
  const url = `https://api.worldbank.org/v2/country/${countryStr}/indicator/${indicator}?format=json&date=${startYear}:${endYear}&per_page=500`;

  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`World Bank API error: ${res.status} ${res.statusText}`);
  }

  const json = (await res.json()) as [unknown, WorldBankRecord[]];
  if (!Array.isArray(json) || json.length < 2 || !Array.isArray(json[1])) {
    throw new Error("Unexpected World Bank API response format");
  }

  const records: WorldBankRecord[] = json[1];
  const label =
    records[0]?.indicator?.value ?? indicator;

  const data: DataPoint[] = records.map((r) => ({
    country: r.countryiso3code ?? r.country?.id ?? "UNKNOWN",
    year: parseInt(r.date, 10),
    value: r.value,
  }));

  return { indicator, label, data };
}

interface WorldBankRecord {
  indicator: { id: string; value: string };
  country: { id: string; value: string };
  countryiso3code: string;
  date: string;
  value: number | null;
}

// ---- Hardcoded indicator list (dev utility only) ----
const INDICATORS: Record<string, string> = {
  "EN.ATM.CO2E.PC": "CO2 emissions (metric tons per capita)",
  "NY.GDP.MKTP.CD": "GDP (current US$)",
  "SP.POP.TOTL": "Population, total",
  "EG.USE.PCAP.KG.OE": "Energy use (kg of oil equivalent per capita)",
  "SH.DYN.MORT": "Mortality rate, under-5 (per 1,000 live births)",
};

// ---- MCP Server ----
const server = new Server(
  { name: "data-mcp", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "fetch_indicator",
      description:
        "Fetch time-series data from the World Bank Open Data API for one or more countries and a given indicator.",
      inputSchema: {
        type: "object",
        properties: {
          countries: {
            type: "array",
            items: { type: "string" },
            description: "ISO 3-letter country codes e.g. ['USA', 'CHN', 'IND']",
          },
          indicator: {
            type: "string",
            description:
              "World Bank indicator code e.g. 'EN.ATM.CO2E.PC' for CO2 emissions",
          },
          start_year: { type: "number", description: "Start year e.g. 2000" },
          end_year: { type: "number", description: "End year e.g. 2022" },
        },
        required: ["countries", "indicator", "start_year", "end_year"],
      },
    },
    {
      name: "list_indicators",
      description:
        "List the supported World Bank indicator codes and their human-readable labels.",
      inputSchema: { type: "object", properties: {} },
    },
  ],
}));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  if (name === "list_indicators") {
    const text = Object.entries(INDICATORS)
      .map(([code, label]) => `${code}: ${label}`)
      .join("\n");
    return { content: [{ type: "text", text }] };
  }

  if (name === "fetch_indicator") {
    const { countries, indicator, start_year, end_year } = args as {
      countries: string[];
      indicator: string;
      start_year: number;
      end_year: number;
    };

    try {
      const payload = await fetchFromWorldBank(
        countries,
        indicator,
        start_year,
        end_year
      );
      return { content: [{ type: "text", text: JSON.stringify(payload) }] };
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      return {
        content: [{ type: "text", text: `Error fetching data: ${message}` }],
        isError: true,
      };
    }
  }

  throw new Error(`Unknown tool: ${name}`);
});

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch(console.error);
```

- [ ] **Step 2: Build and verify**

```bash
cd servers/data-mcp && npm run build && cd ../..
```

Expected: `servers/data-mcp/dist/index.js` created, no TypeScript errors.

- [ ] **Step 3: Smoke test — confirm the server starts**

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | node servers/data-mcp/dist/index.js
```

Expected: JSON response listing `fetch_indicator` and `list_indicators` tools.

- [ ] **Step 4: Commit**

```bash
git add servers/data-mcp/src/index.ts
git commit -m "feat: data-mcp server — fetch_indicator from World Bank API"
```

---

## Task 3: Code MCP Server

**Files:**
- Create: `servers/code-mcp/src/analysis.py`
- Create: `servers/code-mcp/src/index.ts`

- [ ] **Step 1: Create servers/code-mcp/src/analysis.py**

```python
#!/usr/bin/env python3
"""
Analysis script for code-mcp.
Reads a JSON payload from stdin, runs pandas analysis, writes result to stdout.
Input:  { "payload": DataPayload, "analysis_type": "compare"|"trend"|"summary" }
Output: AnalysisSummary JSON
"""
import sys
import json
import pandas as pd
import numpy as np


def analyze(payload: dict, analysis_type: str) -> dict:
    records = payload["data"]
    indicator = payload["indicator"]

    df = pd.DataFrame(records)
    df = df[df["value"].notnull()].copy()
    df["year"] = df["year"].astype(int)
    df["value"] = df["value"].astype(float)

    countries = sorted(df["country"].unique().tolist())
    year_range = [int(df["year"].min()), int(df["year"].max())]

    per_country: dict = {}
    for country in countries:
        cdf = df[df["country"] == country].sort_values("year")
        values = cdf["value"].values

        if len(values) > 1:
            slope = float(np.polyfit(range(len(values)), values, 1)[0])
            if slope > 0.05:
                trend = "increasing"
            elif slope < -0.05:
                trend = "decreasing"
            else:
                trend = "stable"
        else:
            trend = "stable"

        peak_idx = int(np.argmax(values))
        peak_year = int(cdf.iloc[peak_idx]["year"])

        per_country[country] = {
            "min": round(float(values.min()), 3),
            "max": round(float(values.max()), 3),
            "mean": round(float(values.mean()), 3),
            "trend": trend,
            "peak_year": peak_year,
        }

    top_country = max(per_country.keys(), key=lambda c: per_country[c]["mean"])

    notes = []
    if analysis_type == "compare":
        sorted_by_mean = sorted(
            per_country.items(), key=lambda x: x[1]["mean"], reverse=True
        )
        notes.append(
            f"Highest average: {sorted_by_mean[0][0]} ({sorted_by_mean[0][1]['mean']})"
        )
        notes.append(
            f"Lowest average: {sorted_by_mean[-1][0]} ({sorted_by_mean[-1][1]['mean']})"
        )
    elif analysis_type == "trend":
        for country, stats in per_country.items():
            notes.append(f"{country} trend is {stats['trend']} (peak: {stats['peak_year']})")
    else:  # summary
        for country, stats in per_country.items():
            notes.append(
                f"{country}: min={stats['min']}, max={stats['max']}, mean={stats['mean']}"
            )

    return {
        "indicator": indicator,
        "countries": countries,
        "year_range": year_range,
        "per_country": per_country,
        "top_country": top_country,
        "notes": notes,
    }


if __name__ == "__main__":
    raw = sys.stdin.read()
    input_data = json.loads(raw)
    result = analyze(input_data["payload"], input_data["analysis_type"])
    print(json.dumps(result))
```

- [ ] **Step 2: Test analysis.py directly**

```bash
echo '{"payload":{"indicator":"EN.ATM.CO2E.PC","label":"CO2","data":[{"country":"USA","year":2000,"value":20.0},{"country":"USA","year":2010,"value":17.0},{"country":"CHN","year":2000,"value":2.7},{"country":"CHN","year":2010,"value":6.2}]},"analysis_type":"compare"}' | python servers/code-mcp/src/analysis.py
```

Expected: JSON with `per_country`, `top_country: "USA"`, `notes` about highest/lowest average.

- [ ] **Step 3: Create servers/code-mcp/src/index.ts**

```typescript
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { spawn } from "child_process";
import { fileURLToPath } from "url";
import path from "path";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Path to bundled analysis.py (relative to compiled dist/index.js)
const ANALYSIS_SCRIPT = path.join(__dirname, "../src/analysis.py");

function runAnalysisPython(payload: unknown, analysisType: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const input = JSON.stringify({ payload, analysis_type: analysisType });

    const proc = spawn("python", [ANALYSIS_SCRIPT], {
      stdio: ["pipe", "pipe", "pipe"],
    });

    let stdout = "";
    let stderr = "";

    proc.stdout.on("data", (chunk: Buffer) => { stdout += chunk.toString(); });
    proc.stderr.on("data", (chunk: Buffer) => { stderr += chunk.toString(); });

    proc.on("close", (code) => {
      if (code !== 0) {
        reject(new Error(`analysis.py exited with code ${code}: ${stderr}`));
      } else {
        resolve(stdout.trim());
      }
    });

    proc.on("error", (err) => {
      reject(new Error(`Failed to spawn python: ${err.message}`));
    });

    proc.stdin.write(input);
    proc.stdin.end();
  });
}

const server = new Server(
  { name: "code-mcp", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "run_analysis",
      description:
        "Run statistical analysis on a DataPayload using pandas. Returns an AnalysisSummary with per-country stats, trend direction, and key findings.",
      inputSchema: {
        type: "object",
        properties: {
          payload: {
            type: "object",
            description: "DataPayload object returned by fetch_indicator",
          },
          analysis_type: {
            type: "string",
            enum: ["compare", "trend", "summary"],
            description:
              "compare: side-by-side country stats | trend: change over time | summary: descriptive stats only",
          },
        },
        required: ["payload", "analysis_type"],
      },
    },
  ],
}));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  if (name === "run_analysis") {
    const { payload, analysis_type } = args as {
      payload: unknown;
      analysis_type: string;
    };

    try {
      const result = await runAnalysisPython(payload, analysis_type);
      return { content: [{ type: "text", text: result }] };
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      return {
        content: [{ type: "text", text: `Analysis error: ${message}` }],
        isError: true,
      };
    }
  }

  throw new Error(`Unknown tool: ${name}`);
});

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch(console.error);
```

- [ ] **Step 4: Build and verify**

```bash
cd servers/code-mcp && npm run build && cd ../..
```

Expected: `servers/code-mcp/dist/index.js` created, no errors.

- [ ] **Step 5: Smoke test**

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | node servers/code-mcp/dist/index.js
```

Expected: JSON response listing `run_analysis` tool.

- [ ] **Step 6: Commit**

```bash
git add servers/code-mcp/src/analysis.py servers/code-mcp/src/index.ts
git commit -m "feat: code-mcp server — run_analysis via pandas subprocess"
```

---

## Task 4: Docs MCP Server

**Files:**
- Create: `servers/docs-mcp/src/index.ts`

- [ ] **Step 1: Create servers/docs-mcp/src/index.ts**

```typescript
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import fs from "fs";
import path from "path";

// ---- Report Generator ----
interface DataPoint {
  country: string;
  year: number;
  value: number | null;
}

interface DataPayload {
  indicator: string;
  label: string;
  data: DataPoint[];
}

interface CountryStats {
  min: number;
  max: number;
  mean: number;
  trend: string;
  peak_year: number;
}

interface AnalysisSummary {
  indicator: string;
  countries: string[];
  year_range: [number, number];
  per_country: Record<string, CountryStats>;
  top_country: string;
  notes: string[];
}

function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, "")
    .replace(/\s+/g, "-")
    .slice(0, 50);
}

function buildMarkdown(
  title: string,
  summary: AnalysisSummary,
  rawData: DataPayload
): string {
  const date = new Date().toISOString().split("T")[0];

  let md = `# ${title}\n\n`;
  md += `**Date:** ${date}  \n`;
  md += `**Indicator:** ${rawData.label} (\`${rawData.indicator}\`)\n\n`;

  md += `## Overview\n\n`;
  md += `Analysis of **${rawData.label}** for ${summary.countries.join(", ")} `;
  md += `from ${summary.year_range[0]} to ${summary.year_range[1]}.\n\n`;

  md += `## Per-Country Statistics\n\n`;
  md += `| Country | Min | Max | Mean | Trend | Peak Year |\n`;
  md += `|---------|----:|----:|-----:|-------|----------:|\n`;
  for (const [country, stats] of Object.entries(summary.per_country)) {
    md += `| ${country} | ${stats.min.toFixed(2)} | ${stats.max.toFixed(2)} | ${stats.mean.toFixed(2)} | ${stats.trend} | ${stats.peak_year} |\n`;
  }
  md += "\n";

  md += `## Key Findings\n\n`;
  for (const note of summary.notes) {
    md += `- ${note}\n`;
  }
  md += `- Country with highest average: **${summary.top_country}**\n\n`;

  md += `## Raw Data\n\n`;
  md += `| Country | Year | Value |\n`;
  md += `|---------|-----:|------:|\n`;
  const sorted = [...rawData.data]
    .filter((d) => d.value !== null)
    .sort((a, b) => a.country.localeCompare(b.country) || a.year - b.year);
  for (const point of sorted) {
    md += `| ${point.country} | ${point.year} | ${(point.value as number).toFixed(2)} |\n`;
  }

  return md;
}

// ---- MCP Server ----
const server = new Server(
  { name: "docs-mcp", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "generate_report",
      description:
        "Generate a formatted markdown report from an AnalysisSummary and raw DataPayload. Saves the file to the reports/ directory and returns the file path and content.",
      inputSchema: {
        type: "object",
        properties: {
          title: {
            type: "string",
            description: "Report title e.g. 'CO2 Emissions: USA vs China 2000-2022'",
          },
          summary: {
            type: "object",
            description: "AnalysisSummary object returned by run_analysis",
          },
          raw_data: {
            type: "object",
            description: "DataPayload object returned by fetch_indicator",
          },
        },
        required: ["title", "summary", "raw_data"],
      },
    },
  ],
}));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  if (name === "generate_report") {
    const { title, summary, raw_data } = args as {
      title: string;
      summary: AnalysisSummary;
      raw_data: DataPayload;
    };

    try {
      const date = new Date().toISOString().split("T")[0];
      const slug = slugify(title);
      const filename = `${date}-${slug}.md`;

      // Resolve reports/ relative to project root (3 levels up from dist/)
      const reportsDir = path.resolve(
        path.dirname(new URL(import.meta.url).pathname),
        "../../../reports"
      );

      if (!fs.existsSync(reportsDir)) {
        fs.mkdirSync(reportsDir, { recursive: true });
      }

      const filepath = path.join(reportsDir, filename);
      const content = buildMarkdown(title, summary, raw_data);
      fs.writeFileSync(filepath, content, "utf-8");

      return {
        content: [
          {
            type: "text",
            text: JSON.stringify({ filepath, content }),
          },
        ],
      };
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      return {
        content: [{ type: "text", text: `Report generation error: ${message}` }],
        isError: true,
      };
    }
  }

  throw new Error(`Unknown tool: ${name}`);
});

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch(console.error);
```

- [ ] **Step 2: Build and verify**

```bash
cd servers/docs-mcp && npm run build && cd ../..
```

Expected: `servers/docs-mcp/dist/index.js` created, no errors.

- [ ] **Step 3: Smoke test**

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | node servers/docs-mcp/dist/index.js
```

Expected: JSON response listing `generate_report` tool.

- [ ] **Step 4: Commit**

```bash
git add servers/docs-mcp/src/index.ts
git commit -m "feat: docs-mcp server — generate_report to markdown file"
```

---

## Task 5: Python Orchestrator

**Files:**
- Create: `orchestrator/main.py`

- [ ] **Step 1: Create orchestrator/main.py**

```python
#!/usr/bin/env python3
"""
Multi-MCP Data Intelligence Swarm — Orchestrator
Usage: python main.py "<natural language prompt>" [--dry-run]
"""
import asyncio
import sys
import json
import os
from contextlib import AsyncExitStack
from pathlib import Path

import anthropic
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters

# Resolve project root (one level up from orchestrator/)
PROJECT_ROOT = Path(__file__).parent.parent

SYSTEM_PROMPT = """You are a data intelligence assistant. When the user asks about data:

1. FIRST call fetch_indicator to retrieve the data from the World Bank API.
   - Use ISO 3-letter country codes (USA, CHN, IND, GBR, etc.)
   - Common indicators: EN.ATM.CO2E.PC (CO2), NY.GDP.MKTP.CD (GDP), SP.POP.TOTL (population)

2. THEN call run_analysis with the data you just fetched.
   - Use analysis_type "compare" when comparing multiple countries
   - Use "trend" when the user asks about change over time
   - Use "summary" for general overviews

3. FINALLY call generate_report with the analysis results.
   - Write a descriptive title like "CO2 Emissions: USA vs China (2000-2022)"

Always complete all three steps. Never skip generating the report."""


def get_server_configs() -> dict:
    return {
        "data": StdioServerParameters(
            command="node",
            args=[str(PROJECT_ROOT / "servers" / "data-mcp" / "dist" / "index.js")],
        ),
        "code": StdioServerParameters(
            command="node",
            args=[str(PROJECT_ROOT / "servers" / "code-mcp" / "dist" / "index.js")],
        ),
        "docs": StdioServerParameters(
            command="node",
            args=[str(PROJECT_ROOT / "servers" / "docs-mcp" / "dist" / "index.js")],
        ),
    }


def mcp_tool_to_anthropic(tool) -> dict:
    return {
        "name": tool.name,
        "description": tool.description or "",
        "input_schema": tool.inputSchema,
    }


async def run(prompt: str, dry_run: bool = False) -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY environment variable not set.")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    print("\n[Swarm] Starting MCP servers...\n")

    async with AsyncExitStack() as stack:
        sessions: dict[str, ClientSession] = {}
        tool_map: dict[str, ClientSession] = {}
        all_tools: list[dict] = []

        for name, params in get_server_configs().items():
            read, write = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            sessions[name] = session

            tools_response = await session.list_tools()
            for tool in tools_response.tools:
                tool_map[tool.name] = session
                all_tools.append(mcp_tool_to_anthropic(tool))
            print(f"[Swarm] {name}-mcp ready ({len(tools_response.tools)} tools)")

        print(f"\n[Swarm] All servers ready. Running agent...\n{'─'*60}")

        messages = [{"role": "user", "content": prompt}]

        while True:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=all_tools,
            )

            # Print text output
            for block in response.content:
                if hasattr(block, "text") and block.text:
                    print(block.text)

            if response.stop_reason == "end_turn":
                break

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        print(f"\n[Tool] {block.name}({json.dumps(block.input)[:120]}...)")

                        if dry_run:
                            result_text = json.dumps({"dry_run": True, "tool": block.name})
                        else:
                            session = tool_map[block.name]
                            result = await session.call_tool(block.name, block.input)
                            result_text = "".join(
                                c.text for c in result.content if hasattr(c, "text")
                            )

                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result_text,
                        })

                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": tool_results})
            else:
                break

        print(f"\n{'─'*60}")
        if not dry_run:
            print("[Swarm] Done. Check the reports/ directory for your report.")


def main():
    if len(sys.argv) < 2:
        print("Usage: python main.py \"<prompt>\" [--dry-run]")
        print('Example: python main.py "Compare CO2 emissions for USA and China (2000-2022)"')
        sys.exit(1)

    prompt = sys.argv[1]
    dry_run = "--dry-run" in sys.argv

    if dry_run:
        print("[Swarm] Running in DRY RUN mode — no API calls will be made to MCP servers.")

    asyncio.run(run(prompt, dry_run=dry_run))


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Test with --dry-run**

```bash
cd orchestrator
python main.py "Compare CO2 emissions for USA and China (2000-2022)" --dry-run
```

Expected: Server startup messages, tool call logs printed, no real API calls made.

- [ ] **Step 3: Commit**

```bash
git add orchestrator/main.py
git commit -m "feat: Python orchestrator — Claude agent with multi-MCP stdio connections"
```

---

## Task 6: End-to-End Smoke Test

- [ ] **Step 1: Set API key**

```bash
export ANTHROPIC_API_KEY=your_key_here
```

- [ ] **Step 2: Run the smoke test query**

```bash
cd orchestrator
python main.py "Compare CO2 emissions per capita for USA and China from 2000 to 2020"
```

Expected output:
- `[Swarm] Starting MCP servers...` followed by 3 server ready messages
- `[Tool] fetch_indicator(...)` log line
- `[Tool] run_analysis(...)` log line
- `[Tool] generate_report(...)` log line
- A file saved to `reports/` directory
- `[Swarm] Done.` message

- [ ] **Step 3: Verify report file exists**

```bash
ls reports/
cat reports/*.md
```

Expected: A markdown file with title, stats table, key findings, and raw data table.

- [ ] **Step 4: Commit**

```bash
git add orchestrator/main.py
git commit -m "test: end-to-end smoke test passed — CO2 comparison report generated"
```

---

## Task 7: README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Create README.md**

```markdown
# Multi-MCP Data Intelligence Swarm

A Python Claude agent that orchestrates **3 specialized MCP servers** to fetch live World Bank data, run statistical analysis, and generate a formatted markdown report — all from a single natural language prompt.

## Architecture

```
You → [Claude Agent (Python)] → [Data MCP] → World Bank API
                              → [Code MCP] → pandas/numpy
                              → [Docs MCP] → Markdown Report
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

Output saved to `reports/YYYY-MM-DD-<slug>.md`.

## Supported Indicators

| Code | Name |
|------|------|
| `EN.ATM.CO2E.PC` | CO2 emissions (metric tons per capita) |
| `NY.GDP.MKTP.CD` | GDP (current US$) |
| `SP.POP.TOTL` | Population, total |
| `EG.USE.PCAP.KG.OE` | Energy use (kg of oil equivalent per capita) |
| `SH.DYN.MORT` | Mortality rate, under-5 (per 1,000 live births) |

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

python orchestrator/main.py "Compare GDP for USA, Germany, and Japan (2010-2022)"
```

### Dry Run (no API calls)

```bash
python orchestrator/main.py "Your query here" --dry-run
```

## How It Works

1. **Orchestrator** starts all 3 MCP servers as subprocesses and connects via stdio
2. **Claude** receives your prompt and all available tools, then autonomously decides the call sequence
3. **data-mcp** fetches the data from World Bank's free REST API
4. **code-mcp** runs a Python pandas script to compute stats and trends
5. **docs-mcp** generates a structured markdown report and saves it to `reports/`

## Example Queries

```bash
python orchestrator/main.py "Compare CO2 emissions for USA and China from 2000 to 2022"
python orchestrator/main.py "Show GDP trends for G7 countries over the last 20 years"
python orchestrator/main.py "Analyze population growth for India and Nigeria since 1990"
```
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README with setup, architecture, and example queries"
```

---

## Done ✓

Run `python orchestrator/main.py "Compare CO2 emissions for USA, China, and India (2000-2022)"` to verify everything works end-to-end.
```
