import fs from "fs";

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";

import { saveArtifact } from "./cache.js";

// ---- Types matching spec data contracts ----
export interface DataPoint {
  country: string;
  year: number;
  value: number | null;
}

export interface DataPayload {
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

interface WorldBankMeta {
  page: number;
  pages: number;
  total: number;
}

// Current World Development Indicators codes. EN.ATM.CO2E.PC (Climate Watch,
// 1990-2020) was archived; the API now answers it with "indicator not found".
export const INDICATORS: Record<string, string> = {
  "EN.GHG.CO2.PC.CE.AR5": "CO2 emissions excluding LULUCF per capita (t CO2e/capita)",
  "NY.GDP.MKTP.CD": "GDP (current US$)",
  "NY.GDP.PCAP.CD": "GDP per capita (current US$)",
  "SP.POP.TOTL": "Population, total",
  "EG.USE.PCAP.KG.OE": "Energy use (kg of oil equivalent per capita)",
  "SH.DYN.MORT": "Mortality rate, under-5 (per 1,000 live births)",
};

const COUNTRY_RE = /^[A-Za-z0-9]{2,3}$/; // ISO2/ISO3 and WB aggregates (WLD, EUU…)
const INDICATOR_RE = /^[A-Za-z0-9_.]+$/;
const PER_PAGE = 1000;
const MAX_PAGES = 20;

export function validateArgs(args: Record<string, unknown>) {
  const countries = args.countries;
  if (!Array.isArray(countries) || countries.length === 0) {
    throw new Error("countries must be a non-empty array of ISO country codes");
  }
  for (const c of countries) {
    if (typeof c !== "string" || !COUNTRY_RE.test(c)) {
      throw new Error(`Invalid country code: ${JSON.stringify(c)}`);
    }
  }
  const indicator = args.indicator;
  if (typeof indicator !== "string" || !INDICATOR_RE.test(indicator)) {
    throw new Error(`Invalid indicator code: ${JSON.stringify(indicator)}`);
  }
  const start = Number(args.start_year);
  const end = Number(args.end_year);
  if (!Number.isInteger(start) || !Number.isInteger(end) || start > end) {
    throw new Error("start_year and end_year must be integers with start_year <= end_year");
  }
  return {
    countries: countries.map((c: string) => c.toUpperCase()),
    indicator,
    start,
    end,
  };
}

function toPayload(indicator: string, records: WorldBankRecord[]): DataPayload {
  const label = records[0]?.indicator?.value ?? INDICATORS[indicator] ?? indicator;
  const data: DataPoint[] = records.map((r) => ({
    // countryiso3code is "" for some aggregates, so fall back on empty string too
    country: r.countryiso3code || r.country?.id || "UNKNOWN",
    year: parseInt(r.date, 10),
    value: r.value,
  }));
  return { indicator, label, data };
}

function worldBankError(body: unknown): string | null {
  // Errors come back as [{ message: [{ id, key, value }] }]
  if (Array.isArray(body) && body.length === 1) {
    const msg = (body[0] as { message?: { value?: string }[] })?.message?.[0]?.value;
    return msg ?? "World Bank API returned no data";
  }
  return null;
}

async function fetchFromWorldBank(
  countries: string[],
  indicator: string,
  startYear: number,
  endYear: number
): Promise<DataPayload> {
  const fixture = process.env.WORLD_BANK_FIXTURE;
  if (fixture) {
    // Offline mode for tests / CI: same record shape as the live API.
    const all = JSON.parse(fs.readFileSync(fixture, "utf-8")) as WorldBankRecord[];
    const want = new Set(countries);
    const records = all.filter((r) => {
      const y = parseInt(r.date, 10);
      return (
        r.indicator.id === indicator &&
        want.has(r.countryiso3code) &&
        y >= startYear &&
        y <= endYear
      );
    });
    if (records.length === 0) throw new Error(`No fixture data for ${indicator}`);
    return toPayload(indicator, records);
  }

  const base =
    `https://api.worldbank.org/v2/country/${countries.map(encodeURIComponent).join(";")}` +
    `/indicator/${encodeURIComponent(indicator)}` +
    `?format=json&date=${startYear}:${endYear}&per_page=${PER_PAGE}`;

  const records: WorldBankRecord[] = [];
  for (let page = 1; page <= MAX_PAGES; page++) {
    const res = await fetch(`${base}&page=${page}`, { signal: AbortSignal.timeout(30_000) });
    if (!res.ok) {
      throw new Error(`World Bank API error: ${res.status} ${res.statusText}`);
    }
    const body = (await res.json()) as unknown;
    const apiError = worldBankError(body);
    if (apiError) throw new Error(`World Bank API: ${apiError} (indicator ${indicator})`);

    const [meta, rows] = body as [WorldBankMeta, WorldBankRecord[] | null];
    records.push(...(rows ?? []));
    if (!meta || page >= meta.pages) break;
  }

  if (records.length === 0) {
    throw new Error(`No data returned for ${indicator} (${countries.join(", ")})`);
  }
  return toPayload(indicator, records);
}

/** Compact description of the payload for the model; the full data stays in the cache. */
export function describe(payload: DataPayload, dataRef: string) {
  const coverage: Record<string, { points: number; years: string; latest: string }> = {};
  for (const country of [...new Set(payload.data.map((d) => d.country))].sort()) {
    const pts = payload.data
      .filter((d) => d.country === country && d.value !== null)
      .sort((a, b) => a.year - b.year);
    const last = pts[pts.length - 1];
    coverage[country] = {
      points: pts.length,
      years: pts.length ? `${pts[0].year}-${last.year}` : "none",
      latest: last ? `${last.year}: ${last.value}` : "n/a",
    };
  }
  return {
    data_ref: dataRef,
    indicator: payload.indicator,
    label: payload.label,
    rows: payload.data.length,
    coverage,
    next_step: `Call run_analysis with data_ref="${dataRef}"`,
  };
}

// ---- MCP Server ----
const server = new Server(
  { name: "data-mcp", version: "1.1.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "fetch_indicator",
      description:
        "Fetch time-series data from the World Bank Open Data API for one or more countries and an " +
        "indicator. The dataset is cached; returns a data_ref plus per-country coverage. Pass the " +
        "data_ref to run_analysis and generate_report instead of copying data.",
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
              "World Bank indicator code e.g. 'EN.GHG.CO2.PC.CE.AR5' for CO2 per capita. " +
              "Call list_indicators for common codes.",
          },
          start_year: { type: "integer", description: "Start year e.g. 2000" },
          end_year: { type: "integer", description: "End year e.g. 2022" },
        },
        required: ["countries", "indicator", "start_year", "end_year"],
      },
    },
    {
      name: "list_indicators",
      description: "List common World Bank indicator codes and their human-readable labels.",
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
    try {
      const { countries, indicator, start, end } = validateArgs(args ?? {});
      const payload = await fetchFromWorldBank(countries, indicator, start, end);
      const dataRef = saveArtifact("data", payload);
      return {
        content: [{ type: "text", text: JSON.stringify(describe(payload, dataRef)) }],
      };
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      return {
        content: [{ type: "text", text: `Error fetching data: ${message}` }],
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
