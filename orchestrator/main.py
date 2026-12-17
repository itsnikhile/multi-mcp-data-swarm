#!/usr/bin/env python3
"""
Multi-MCP Data Intelligence Swarm — Orchestrator

  python orchestrator/main.py "<natural language prompt>"
      Claude plans and runs the tool calls across the three MCP servers.

  python orchestrator/main.py --dry-run [--countries USA,CHN] [--indicator CODE] ...
      No Anthropic API call: runs fetch -> analyze -> report directly against the
      real MCP servers. Useful to check your setup, and (with WORLD_BANK_FIXTURE)
      fully offline in CI.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

# Project root is one level up from orchestrator/
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_MODEL = os.environ.get("SWARM_MODEL", "claude-sonnet-5-5")
MAX_TURNS = int(os.environ.get("SWARM_MAX_TURNS", "12"))

SYSTEM_PROMPT = """You are a data intelligence assistant with three MCP servers.

1. FIRST call fetch_indicator to retrieve the data from the World Bank API.
   - Use ISO 3-letter country codes (USA, CHN, IND, GBR, DEU, JPN, ...)
   - Common indicators: EN.GHG.CO2.PC.CE.AR5 (CO2 per capita), NY.GDP.MKTP.CD (GDP),
     SP.POP.TOTL (population). Call list_indicators if unsure.
   - It returns a data_ref. Never copy the data itself between tools — pass the ref.

2. THEN call run_analysis with that data_ref.
   - analysis_type "compare" when comparing countries, "trend" for change over time,
     "summary" for general overviews. It returns an analysis_ref.

3. FINALLY call generate_report with the data_ref, the analysis_ref and a descriptive title
   like "CO2 Emissions per Capita: USA vs China (2000-2022)".

If a tool returns an error, read it and correct the call (e.g. a different indicator
code or year range) rather than giving up. Finish with a 2-3 sentence summary of the
findings and the report path."""


def get_server_configs() -> dict[str, StdioServerParameters]:
    env = {**os.environ}  # pass through PYTHON, WORLD_BANK_FIXTURE, SWARM_* settings
    return {
        name: StdioServerParameters(
            command="node",
            args=[str(PROJECT_ROOT / "servers" / f"{name}-mcp" / "dist" / "index.js")],
            env=env,
        )
        for name in ("data", "code", "docs")
    }


def mcp_tool_to_anthropic(tool) -> dict:
    return {
        "name": tool.name,
        "description": tool.description or "",
        "input_schema": tool.inputSchema,
    }


def result_text(result) -> str:
    return "".join(c.text for c in result.content if hasattr(c, "text"))


async def start_servers(stack: AsyncExitStack):
    tool_map: dict[str, ClientSession] = {}
    all_tools: list[dict] = []
    for name, params in get_server_configs().items():
        script = Path(params.args[0])
        if not script.exists():
            raise SystemExit(
                f"[Swarm] {script} not found — build the servers first (see README: npm run build)."
            )
        read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        tools = (await session.list_tools()).tools
        for tool in tools:
            tool_map[tool.name] = session
            all_tools.append(mcp_tool_to_anthropic(tool))
        print(f"[Swarm] {name}-mcp ready ({len(tools)} tools)")
    return tool_map, all_tools


async def call(tool_map: dict, name: str, args: dict) -> tuple[str, bool]:
    """Call an MCP tool; never raises — errors go back to the model as tool errors."""
    session = tool_map.get(name)
    if session is None:
        return f"Unknown tool: {name}", True
    try:
        result = await session.call_tool(name, args)
    except Exception as e:  # transport / protocol failure
        return f"Tool call failed: {type(e).__name__}: {e}", True
    return result_text(result), bool(getattr(result, "isError", False))


async def run_agent(prompt: str, model: str) -> int:
    import anthropic  # only needed for the agent path

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set (or use --dry-run).")
        return 1
    client = anthropic.AsyncAnthropic()

    print("\n[Swarm] Starting MCP servers...\n")
    async with AsyncExitStack() as stack:
        tool_map, all_tools = await start_servers(stack)
        print(f"\n[Swarm] Running agent ({model})...\n{'─' * 60}")

        messages: list[dict] = [{"role": "user", "content": prompt}]
        for _turn in range(MAX_TURNS):
            response = await client.messages.create(
                model=model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=all_tools,
            )
            for block in response.content:
                if block.type == "text" and block.text:
                    print(block.text)

            if response.stop_reason != "tool_use":
                if response.stop_reason == "max_tokens":
                    print("\n[Swarm] Stopped: response hit max_tokens.")
                break

            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                print(f"\n[Tool] {block.name}({json.dumps(block.input)[:120]})")
                text, is_error = await call(tool_map, block.name, block.input)
                if is_error:
                    print(f"[Tool] error: {text[:200]}")
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": text,
                        "is_error": is_error,
                    }
                )
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})
        else:
            print(f"\n[Swarm] Stopped after {MAX_TURNS} turns (SWARM_MAX_TURNS).")
            return 1

    print(f"\n{'─' * 60}\n[Swarm] Done. Reports are saved in reports/.")
    return 0


async def run_pipeline(args: argparse.Namespace) -> int:
    """Deterministic fetch -> analyze -> report with no LLM in the loop."""
    countries = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
    async with AsyncExitStack() as stack:
        tool_map, _ = await start_servers(stack)
        print(f"\n[DryRun] {args.indicator} for {', '.join(countries)} ({args.start}-{args.end})")

        text, err = await call(
            tool_map,
            "fetch_indicator",
            {
                "countries": countries,
                "indicator": args.indicator,
                "start_year": args.start,
                "end_year": args.end,
            },
        )
        if err:
            print(f"[DryRun] fetch_indicator failed: {text}")
            return 1
        data_ref = json.loads(text)["data_ref"]
        print(f"[DryRun] fetch_indicator -> {data_ref}")

        text, err = await call(
            tool_map, "run_analysis", {"data_ref": data_ref, "analysis_type": args.analysis}
        )
        if err:
            print(f"[DryRun] run_analysis failed: {text}")
            return 1
        analysis = json.loads(text)
        print(f"[DryRun] run_analysis -> {analysis['analysis_ref']}")
        for note in analysis["notes"]:
            print(f"           {note}")

        title = args.title or f"{analysis['label']}: {' vs '.join(countries)} ({args.start}-{args.end})"
        text, err = await call(
            tool_map,
            "generate_report",
            {"title": title, "data_ref": data_ref, "analysis_ref": analysis["analysis_ref"]},
        )
        if err:
            print(f"[DryRun] generate_report failed: {text}")
            return 1
        print(f"[DryRun] generate_report -> {json.loads(text)['filepath']}")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prompt", nargs="?", help="natural language request (agent mode)")
    p.add_argument("--model", default=DEFAULT_MODEL, help="Claude model (env SWARM_MODEL)")
    p.add_argument("--dry-run", action="store_true", help="run the pipeline without calling Claude")
    g = p.add_argument_group("dry-run options")
    g.add_argument("--countries", default="USA,CHN,IND")
    g.add_argument("--indicator", default="EN.GHG.CO2.PC.CE.AR5")
    g.add_argument("--start", type=int, default=2000)
    g.add_argument("--end", type=int, default=2022)
    g.add_argument("--analysis", choices=["compare", "trend", "summary"], default="compare")
    g.add_argument("--title")
    args = p.parse_args(argv)
    if not args.dry_run and not args.prompt:
        p.error('a prompt is required, e.g. "Compare CO2 emissions for USA and China (2000-2022)"')
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.dry_run:
        return asyncio.run(run_pipeline(args))
    return asyncio.run(run_agent(args.prompt, args.model))


if __name__ == "__main__":
    sys.exit(main())
