"""End to end: start the server over stdio, as Claude Desktop does, and call its tools."""
import json
import os
import sys
from pathlib import Path

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT.parent / "site" / "products.json"
pytestmark = pytest.mark.skipif(not CATALOGUE.exists(), reason="run build.py first")


async def _session_calls(calls):
    params = StdioServerParameters(command=sys.executable, args=["-m", "baylor_mcp.server"], cwd=ROOT,
                                   env={**os.environ, "BAYLOR_CATALOG_FILE": str(CATALOGUE)})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = {t.name for t in (await s.list_tools()).tools}
            out = {"tools": tools}
            for name, args in calls:
                res = await s.call_tool(name, args)
                assert not res.is_error, res
                out[name] = res.structured_content or json.loads(res.content[0].text)
            return out


def test_tools_over_stdio():
    out = anyio.run(_session_calls, [
        ("find_by_molecule", {"molecule": "telmisartan"}),
        ("get_product", {"brand": "Vildalor M"}),
        ("search_products", {"therapy_area": "diabetes"}),
        ("get_company_info", {}),
    ])
    assert out["tools"] == {"search_products", "get_product", "find_by_molecule", "list_therapy_areas", "get_company_info"}
    assert out["find_by_molecule"]["count"] == 2
    vm = out["get_product"]
    assert vm["brand"] == "Vildalor-M" and "Vildagliptin 50 mg" in vm["composition"]
    assert out["search_products"]["count"] == 2
    assert out["get_company_info"]["email"] == "info@baylorpharma.com"
