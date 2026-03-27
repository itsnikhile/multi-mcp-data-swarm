import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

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
}

interface AnalysisSummary {
  indicator: string;
  countries: string[];
  year_range: [number, number];
  per_country: Record<string, CountryStats>;
  top_country: string;
  notes: string[];
}

// ---- Report Generator ----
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
            description:
              "Report title e.g. 'CO2 Emissions: USA vs China 2000-2022'",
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
      const reportsDir = path.resolve(__dirname, "../../../reports");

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
        content: [
          { type: "text", text: `Report generation error: ${message}` },
        ],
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
