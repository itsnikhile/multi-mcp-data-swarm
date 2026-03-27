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

// Path to bundled analysis.py — resolved relative to compiled dist/index.js
const ANALYSIS_SCRIPT = path.join(__dirname, "../src/analysis.py");

function runAnalysisPython(
  payload: unknown,
  analysisType: string
): Promise<string> {
  return new Promise((resolve, reject) => {
    const input = JSON.stringify({ payload, analysis_type: analysisType });

    const proc = spawn("python", [ANALYSIS_SCRIPT], {
      stdio: ["pipe", "pipe", "pipe"],
    });

    let stdout = "";
    let stderr = "";

    proc.stdout.on("data", (chunk: Buffer) => {
      stdout += chunk.toString();
    });
    proc.stderr.on("data", (chunk: Buffer) => {
      stderr += chunk.toString();
    });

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
