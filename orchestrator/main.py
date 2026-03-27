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

# Project root is one level up from orchestrator/
PROJECT_ROOT = Path(__file__).parent.parent

SYSTEM_PROMPT = """You are a data intelligence assistant. When the user asks about data:

1. FIRST call fetch_indicator to retrieve the data from the World Bank API.
   - Use ISO 3-letter country codes (USA, CHN, IND, GBR, DEU, JPN, etc.)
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

        print(f"\n[Swarm] All servers ready. Running agent...\n{'─' * 60}")

        messages = [{"role": "user", "content": prompt}]

        while True:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=all_tools,
            )

            # Print any text output from Claude
            for block in response.content:
                if hasattr(block, "text") and block.text:
                    print(block.text)

            if response.stop_reason == "end_turn":
                break

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        preview = json.dumps(block.input)[:120]
                        print(f"\n[Tool] {block.name}({preview}...)")

                        if dry_run:
                            result_text = json.dumps(
                                {"dry_run": True, "tool": block.name}
                            )
                        else:
                            session = tool_map[block.name]
                            result = await session.call_tool(block.name, block.input)
                            result_text = "".join(
                                c.text
                                for c in result.content
                                if hasattr(c, "text")
                            )

                        tool_results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": result_text,
                            }
                        )

                messages.append({"role": "assistant", "content": response.content})
                messages.append({"role": "user", "content": tool_results})
            else:
                break

        print(f"\n{'─' * 60}")
        if not dry_run:
            print("[Swarm] Done. Check the reports/ directory for your report.")


def main():
    if len(sys.argv) < 2:
        print("Usage: python main.py \"<prompt>\" [--dry-run]")
        print(
            'Example: python main.py "Compare CO2 emissions for USA and China (2000-2022)"'
        )
        sys.exit(1)

    prompt = sys.argv[1]
    dry_run = "--dry-run" in sys.argv

    if dry_run:
        print(
            "[Swarm] Running in DRY RUN mode — MCP tool calls will not be executed."
        )

    asyncio.run(run(prompt, dry_run=dry_run))


if __name__ == "__main__":
    main()
