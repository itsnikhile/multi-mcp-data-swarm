import fs from "fs";
import path from "path";

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";

import { PROJECT_ROOT, resolveArtifact } from "./cache.js";

// ---- Types ----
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
  first_year?: number;
  last_year?: number;
  pct_change?: number | null;
}

interface AnalysisSummary {
  indicator: string;
  countries: string[];
  year_range: [number, number];
  per_country: Record<string, CountryStats>;
  top_country: string;
  notes: string[];
}

// ---- Formatting helpers ----
export function slugify(text: string): string {
  const slug = text
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .slice(0, 50)
    .replace(/-$/, "");
  return slug || "report";
}

/** Readable numbers across scales: 0.0123, 13.62, 2.54e13 -> "25.4T". */
export function fmt(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "n/a";
  const abs = Math.abs(n);
  if (abs >= 1e6) {
    return new Intl.NumberFormat("en-US", {
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(n);
  }
  if (abs >= 1000) return n.toLocaleString("en-US", { maximumFractionDigits: 0 });
  if (abs >= 1) return n.toFixed(2);
  return n.toPrecision(3);
}

/** Keep model-supplied text from breaking markdown tables. */
const cell = (s: unknown) => String(s).replace(/\|/g, "\\|").replace(/\n/g, " ");

export function buildMarkdown(
  title: string,
  summary: AnalysisSummary,
  rawData: DataPayload
): string {
  const date = new Date().toISOString().split("T")[0];

  let md = `# ${cell(title)}\n\n`;
  md += `**Date:** ${date}  \n`;
  md += `**Indicator:** ${rawData.label} (\`${rawData.indicator}\`)  \n`;
  md += `**Source:** World Bank Open Data\n\n`;

  md += `## Overview\n\n`;
  md += `Analysis of **${rawData.label}** for ${summary.countries.join(", ")} `;
  md += `from ${summary.year_range[0]} to ${summary.year_range[1]}.\n\n`;

  md += `## Per-Country Statistics\n\n`;
  md += `| Country | Min | Max | Mean | Change | Trend | Peak Year |\n`;
  md += `|---------|----:|----:|-----:|-------:|-------|----------:|\n`;
  for (const [country, s] of Object.entries(summary.per_country)) {
    const change =
      s.pct_change === null || s.pct_change === undefined
        ? "n/a"
        : `${s.pct_change >= 0 ? "+" : ""}${s.pct_change.toFixed(1)}%`;
    md += `| ${cell(country)} | ${fmt(s.min)} | ${fmt(s.max)} | ${fmt(s.mean)} | ${change} | ${cell(s.trend)} | ${s.peak_year} |\n`;
  }
  md += "\n";

  md += `## Key Findings\n\n`;
  for (const note of summary.notes) md += `- ${cell(note)}\n`;
  md += `- Country with highest average: **${cell(summary.top_country)}**\n\n`;

  md += `## Raw Data\n\n`;
  md += `| Country | Year | Value |\n`;
  md += `|---------|-----:|------:|\n`;
  const sorted = [...rawData.data]
    .filter((d) => d.value !== null)
    .sort((a, b) => a.country.localeCompare(b.country) || a.year - b.year);
  for (const point of sorted) {
    md += `| ${cell(point.country)} | ${point.year} | ${fmt(point.value)} |\n`;
  }

  return md;
}

function uniquePath(dir: string, base: string): string {
  let candidate = path.join(dir, `${base}.md`);
  for (let i = 2; fs.existsSync(candidate); i++) {
    candidate = path.join(dir, `${base}-${i}.md`);
  }
  return candidate;
}

// ---- MCP Server ----
const server = new Server(
  { name: "docs-mcp", version: "1.1.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "generate_report",
      description:
        "Generate a markdown report from a dataset (data_ref from fetch_indicator) and its analysis " +
        "(analysis_ref from run_analysis). Saves it to reports/ and returns the file path.",
      inputSchema: {
        type: "object",
        properties: {
          title: {
            type: "string",
            description: "Report title e.g. 'CO2 Emissions per Capita: USA vs China (2000-2022)'",
          },
          data_ref: { type: "string", description: "data_ref from fetch_indicator (preferred)" },
          analysis_ref: {
            type: "string",
            description: "analysis_ref from run_analysis (preferred)",
          },
          summary: {
            type: "object",
            description: "Inline AnalysisSummary — only if no analysis_ref is available",
          },
          raw_data: {
            type: "object",
            description: "Inline DataPayload — only if no data_ref is available",
          },
        },
        required: ["title"],
      },
    },
  ],
}));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args = {} } = request.params;

  if (name === "generate_report") {
    try {
      const title = String(args.title ?? "Data Report");
      const rawData = resolveArtifact<DataPayload>(args.data_ref, args.raw_data, "data");
      const summary = resolveArtifact<AnalysisSummary>(
        args.analysis_ref,
        args.summary,
        "analysis"
      );
      if (summary.indicator !== rawData.indicator) {
        throw new Error(
          `analysis is for ${summary.indicator} but data is for ${rawData.indicator}`
        );
      }

      const reportsDir = process.env.SWARM_REPORTS_DIR ?? path.join(PROJECT_ROOT, "reports");
      fs.mkdirSync(reportsDir, { recursive: true });

      const date = new Date().toISOString().split("T")[0];
      const filepath = uniquePath(reportsDir, `${date}-${slugify(title)}`);
      const content = buildMarkdown(title, summary, rawData);
      fs.writeFileSync(filepath, content, "utf-8");

      const preview = content.split("\n").slice(0, 20).join("\n");
      return {
        content: [{ type: "text", text: JSON.stringify({ filepath, bytes: content.length, preview }) }],
      };
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      return {
        content: [{ type: "text", text: `Report generation error: ${message}` }],
        isError: true,
      };
    }
  }

  return { content: [{ type: "text", text: `Unknown tool: ${name}` }], isError: true };
});

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
