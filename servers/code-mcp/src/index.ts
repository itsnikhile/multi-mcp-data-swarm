import { spawn } from "child_process";
import path from "path";
import { fileURLToPath } from "url";

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";

import { resolveArtifact, saveArtifact } from "./cache.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// Path to bundled analysis.py — resolved relative to compiled dist/index.js
const ANALYSIS_SCRIPT = path.join(__dirname, "../src/analysis.py");
const TIMEOUT_MS = 60_000;

// `python` doesn't exist on most macOS / Debian / Ubuntu installs; prefer python3.
const PYTHON_CANDIDATES = process.env.PYTHON
  ? [process.env.PYTHON]
  : process.platform === "win32"
    ? ["python", "py"]
    : ["python3", "python"];

function runWith(python: string, input: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const proc = spawn(python, [ANALYSIS_SCRIPT], { stdio: ["pipe", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => {
      proc.kill("SIGKILL");
      reject(new Error(`analysis.py timed out after ${TIMEOUT_MS / 1000}s`));
    }, TIMEOUT_MS);

    proc.stdout.on("data", (chunk: Buffer) => (stdout += chunk.toString()));
    proc.stderr.on("data", (chunk: Buffer) => (stderr += chunk.toString()));
    proc.on("error", (err) => {
      clearTimeout(timer);
      reject(err);
    });
    proc.on("close", (code) => {
      clearTimeout(timer);
      if (code === 0) resolve(stdout.trim());
      else reject(new Error(stderr.trim() || `analysis.py exited with code ${code}`));
    });

    proc.stdin.write(input);
    proc.stdin.end();
  });
}

async function runAnalysisPython(payload: unknown, analysisType: string): Promise<string> {
  const input = JSON.stringify({ payload, analysis_type: analysisType });
  let lastErr: unknown;
  for (const python of PYTHON_CANDIDATES) {
    try {
      return await runWith(python, input);
    } catch (err) {
      // Only fall through to the next interpreter if this one isn't installed.
      if ((err as NodeJS.ErrnoException).code !== "ENOENT") throw err;
      lastErr = err;
    }
  }
  throw new Error(
    `No Python interpreter found (tried ${PYTHON_CANDIDATES.join(", ")}; set PYTHON to override): ` +
      String(lastErr)
  );
}

const server = new Server(
  { name: "code-mcp", version: "1.1.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "run_analysis",
      description:
        "Run statistical analysis (pandas) on a dataset from fetch_indicator. Returns per-country " +
        "min/max/mean, trend, % change and peak year, plus an analysis_ref for generate_report.",
      inputSchema: {
        type: "object",
        properties: {
          data_ref: {
            type: "string",
            description: "data_ref returned by fetch_indicator (preferred)",
          },
          payload: {
            type: "object",
            description: "Inline DataPayload — only if no data_ref is available",
          },
          analysis_type: {
            type: "string",
            enum: ["compare", "trend", "summary"],
            description:
              "compare: side-by-side country stats | trend: change over time | summary: descriptive stats only",
          },
        },
        required: ["analysis_type"],
      },
    },
  ],
}));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args = {} } = request.params;

  if (name === "run_analysis") {
    try {
      const payload = resolveArtifact<unknown>(args.data_ref, args.payload, "data");
      const raw = await runAnalysisPython(payload, String(args.analysis_type ?? "summary"));
      const summary = JSON.parse(raw);
      const analysisRef = saveArtifact("analysis", summary);
      return {
        content: [{ type: "text", text: JSON.stringify({ analysis_ref: analysisRef, ...summary }) }],
      };
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      return {
        content: [{ type: "text", text: `Analysis error: ${message}` }],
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
