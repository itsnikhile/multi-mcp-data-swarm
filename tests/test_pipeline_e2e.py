"""
End-to-end: starts the three real MCP servers (node) and runs fetch -> analyze -> report
offline against the synthetic fixture. Requires `npm run build` in each server first.
"""
import asyncio
import json
import os
import re
import subprocess
import sys
from contextlib import AsyncExitStack
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "worldbank_synthetic.json"

pytestmark = pytest.mark.skipif(
    not all((ROOT / "servers" / f"{s}-mcp" / "dist" / "index.js").exists() for s in ("data", "code", "docs")),
    reason="MCP servers not built (run npm run build in servers/*)",
)


@pytest.fixture
def swarm_env(tmp_path, monkeypatch):
    env = {
        "WORLD_BANK_FIXTURE": str(FIXTURE),
        "SWARM_CACHE_DIR": str(tmp_path / "cache"),
        "SWARM_REPORTS_DIR": str(tmp_path / "reports"),
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return tmp_path


def test_dry_run_pipeline_writes_report(swarm_env):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "orchestrator" / "main.py"), "--dry-run",
         "--countries", "USA,CHN,IND", "--analysis", "trend"],
        capture_output=True, text=True, timeout=120, env=os.environ.copy(),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "USA is decreasing" in proc.stdout
    assert "CHN is increasing" in proc.stdout

    reports = list((swarm_env / "reports").glob("*.md"))
    assert len(reports) == 1
    md = reports[0].read_text()
    assert "| USA |" in md and "| CHN |" in md and "| IND |" in md
    # Report numbers come from the cached dataset, not from the model:
    # USA synthetic series starts at 20.0 and falls 0.3/yr -> 2022 value 13.40
    assert "| USA | 2022 | 13.40 |" in md
    # Gaps in the fixture (IND 2003, 2004) are excluded from the raw data table.
    assert "| IND | 2003 |" not in md


async def _call(server: str, tool: str, args: dict):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    params = StdioServerParameters(
        command="node",
        args=[str(ROOT / "servers" / f"{server}-mcp" / "dist" / "index.js")],
        env=os.environ.copy(),
    )
    async with AsyncExitStack() as stack:
        read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        result = await session.call_tool(tool, args)
        return "".join(c.text for c in result.content), result.isError


@pytest.mark.parametrize("bad_ref", ["../../etc/passwd", "data-../../x", "analysis-0123456789ab"])
def test_run_analysis_rejects_bad_refs(swarm_env, bad_ref):
    text, is_error = asyncio.run(_call("code", "run_analysis", {"data_ref": bad_ref, "analysis_type": "summary"}))
    assert is_error
    assert re.search(r"Invalid data reference|Unknown data reference", text)


@pytest.mark.parametrize(
    "args,expected",
    [
        ({"countries": ["USA;DROP"], "indicator": "SP.POP.TOTL", "start_year": 2000, "end_year": 2001}, "Invalid country code"),
        ({"countries": ["USA"], "indicator": "../x", "start_year": 2000, "end_year": 2001}, "Invalid indicator"),
        ({"countries": ["USA"], "indicator": "SP.POP.TOTL", "start_year": 2010, "end_year": 2000}, "start_year"),
    ],
)
def test_fetch_indicator_validates_input(swarm_env, args, expected):
    text, is_error = asyncio.run(_call("data", "fetch_indicator", args))
    assert is_error and expected in text


def test_fetch_returns_ref_not_raw_data(swarm_env):
    text, is_error = asyncio.run(
        _call("data", "fetch_indicator",
              {"countries": ["USA", "IND"], "indicator": "EN.GHG.CO2.PC.CE.AR5", "start_year": 2000, "end_year": 2022})
    )
    assert not is_error
    out = json.loads(text)
    assert re.fullmatch(r"data-[a-f0-9]{12}", out["data_ref"])
    assert "data" not in out  # the full series stays in the cache
    assert out["coverage"]["IND"]["points"] == 21  # 23 years minus 2 gaps
