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

interface WorldBankRecord {
  indicator: { id: string; value: string };
  country: { id: string; value: string };
  countryiso3code: string;
  date: string;
  value: number | null;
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
  const label = records[0]?.indicator?.value ?? indicator;

  const data: DataPoint[] = records.map((r) => ({
    country: r.countryiso3code ?? r.country?.id ?? "UNKNOWN",
    year: parseInt(r.date, 10),
    value: r.value,
  }));

  return { indicator, label, data };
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
            description:
              "ISO 3-letter country codes e.g. ['USA', 'CHN', 'IND']",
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
