"""MCP server for Baylor Pharmaceutical's product catalogue.

Run:  baylor-catalog-mcp            (stdio, for Claude Desktop and other local clients)
      baylor-catalog-mcp --http     (streamable HTTP on port 8000, for remote clients)
Data: the live products.json by default; set BAYLOR_CATALOG_FILE or BAYLOR_CATALOG_URL to change it.
"""
from __future__ import annotations

import json
import os
import sys

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import catalog

INSTRUCTIONS = """\
Baylor Pharmaceutical's product catalogue: 10 branded prescription medicines marketed in India.
- Every fact has a status. Present only results without a "status" key as confirmed. Anything with
  status "to_confirm" must be described as unconfirmed; never state it as fact.
- These are prescription medicines (Schedule H/G). Never give dosing, treatment, pregnancy or
  interaction advice from this data; tell the person to ask their doctor or pharmacist.
- For a suspected side effect, point to get_company_info's side_effect_reporting route.
- Link to the product's url so people can check the source.
"""

def _safe(fn):
    """Return a readable error instead of a bare 'Error executing tool' when the catalogue can't load."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as e:  # noqa: BLE001 - reported to the client, not swallowed
            return {"error": f"{type(e).__name__}: {e}",
                    "catalogue": os.environ.get("BAYLOR_CATALOG_FILE") or os.environ.get("BAYLOR_CATALOG_URL") or catalog.DEFAULT_URL,
                    "hint": "Check the catalogue address is reachable, or set BAYLOR_CATALOG_FILE to a local products.json."}
    return wrapper


READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

mcp = MCPServer(
    name="baylor-catalog",
    title="Baylor Pharmaceutical catalogue",
    description="Look up Baylor Pharmaceutical brands, compositions, strengths, packs and manufacturers.",
    instructions=INSTRUCTIONS,
    website_url="https://lakshmisreets06.github.io/Pharma_agent/",
    version="1.0.1",
)


@mcp.tool(title="Search products", annotations=READ_ONLY)
@_safe
def search_products(query: str = "", therapy_area: str | None = None, confirmed_only: bool = True) -> dict:
    """Search Baylor's brands by brand name, molecule, strength, indication or therapy area.

    Args:
        query: words to match, e.g. "rosuvastatin", "bayros 10", "hypertension". Empty lists every brand.
        therapy_area: optional filter, e.g. "Cardiology", "Diabetology", "diabetes", "heart".
        confirmed_only: True (default) returns only facts printed on Baylor's site.
    """
    results = catalog.search(query, therapy_area, confirmed_only)
    return {"count": len(results), "results": results, "catalogue": catalog.source()}


@mcp.tool(title="Get product", annotations=READ_ONLY)
@_safe
def get_product(brand: str, confirmed_only: bool = True) -> dict:
    """Full record for one brand: composition, form, pack, strengths, indication, manufacturer,
    legal status, prescribing-information and pack-image links, and which fields are not confirmed.

    Args:
        brand: brand name or slug, e.g. "Bayros Gold", "cilnilor-t", "Vildalor 50".
        confirmed_only: True (default) hides unconfirmed values; False shows them with their status.
    """
    p = catalog.find_brand(brand)
    if not p:
        return {"error": f"No Baylor brand matches {brand!r}.", "brands": [x["brand"] for x in catalog.products()]}
    return catalog.detail(p, confirmed_only)


@mcp.tool(title="Find brands by molecule", annotations=READ_ONLY)
@_safe
def find_by_molecule(molecule: str, strength: str | None = None, confirmed_only: bool = True) -> dict:
    """Which Baylor brands contain a molecule (active ingredient), optionally at a given strength.

    Args:
        molecule: e.g. "telmisartan", "cilnidipine", "progesterone".
        strength: optional, e.g. "40 mg" or "10".
        confirmed_only: True (default) excludes strengths Baylor has not confirmed.
    """
    rows = catalog.find_by_molecule(molecule, strength, confirmed_only)
    return {"molecule": molecule, "strength": strength, "count": len(rows), "results": rows}


@mcp.tool(title="List therapy areas", annotations=READ_ONLY)
@_safe
def list_therapy_areas() -> dict:
    """Baylor's therapy areas and the brands in each."""
    return {"therapy_areas": catalog.therapy_areas()}


@mcp.tool(title="Company information", annotations=READ_ONLY)
@_safe
def get_company_info() -> dict:
    """Baylor's contact details, enquiry and side-effect reporting routes, and contract manufacturers."""
    return catalog.company()


@mcp.resource("baylor://catalogue", name="catalogue", title="Full catalogue (products.json)",
              description="The whole catalogue with a status flag on every field.", mime_type="application/json")
def full_catalogue() -> str:
    return json.dumps(catalog.load(), ensure_ascii=False, indent=2)


def main() -> None:
    if "--http" in sys.argv:
        mcp.run("streamable-http")
    else:
        mcp.run("stdio")


if __name__ == "__main__":
    main()
