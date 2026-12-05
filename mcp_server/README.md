# Baylor catalogue MCP server

An MCP server that lets AI assistants (Claude Desktop, Claude Code, any MCP client) look up Baylor Pharmaceutical's products. It reads the live catalogue at https://lakshmisreets06.github.io/Pharma_agent/products.json and is read-only.

## Tools

| Tool | Use |
|---|---|
| `search_products(query, therapy_area?, confirmed_only=True)` | Search by brand, molecule, strength, indication or area ("bayros 10", "hypertension", "diabetes") |
| `get_product(brand, confirmed_only=True)` | Full record: composition, form, pack, strengths, manufacturer, legal status, links, and which fields are unconfirmed |
| `find_by_molecule(molecule, strength?, confirmed_only=True)` | Which brands contain a molecule, e.g. telmisartan 40 mg |
| `list_therapy_areas()` | Areas and their brands |
| `get_company_info()` | Contact details, enquiry and side-effect reporting routes, contract manufacturers |

It also has a resource, `baylor://catalogue`, which is the full products.json with every status flag.

**Safety built in**
- Unconfirmed facts are hidden by default. With `confirmed_only=False` they come back labelled `to_confirm`.
- The server's instructions tell the assistant never to give dosing, pregnancy or interaction advice, and to point side-effect reports to Baylor and PvPI.

## Use it in Claude Desktop

You need Python 3.10 or newer. Pick one of the two options.

**A. With uv (no install step).** Install uv from https://docs.astral.sh/uv/, then add this to Claude Desktop's config (Settings → Developer → Edit Config):

```json
{
  "mcpServers": {
    "baylor-catalog": {
      "command": "uvx",
      "args": ["--refresh-package", "baylor-catalog-mcp", "--from", "git+https://github.com/lakshmisreets06/Pharma_agent#subdirectory=mcp_server", "baylor-catalog-mcp"]
    }
  }
}
```

**B. With pip.**

```bash
pip install "git+https://github.com/lakshmisreets06/Pharma_agent#subdirectory=mcp_server"
```

```json
{ "mcpServers": { "baylor-catalog": { "command": "baylor-catalog-mcp" } } }
```

`--refresh-package` makes Claude Desktop pick up the newest version from GitHub each time it starts the server.

Restart Claude Desktop, then ask things like "Which Baylor brand has telmisartan 40 mg?" or "What's in Bayros Gold and who makes it?"

**Claude Code:**

```bash
claude mcp add baylor-catalog -- uvx --from "git+https://github.com/lakshmisreets06/Pharma_agent#subdirectory=mcp_server" baylor-catalog-mcp
```

## Options

| Setting | Effect |
|---|---|
| `BAYLOR_CATALOG_URL` | Read a different products.json, e.g. `https://baylorpharma.com/products.json` once the site moves there |
| `BAYLOR_CATALOG_FILE` | Read a local file, e.g. `../site/products.json` after `python3 build.py` |
| `baylor-catalog-mcp --http` | Serve over streamable HTTP on port 8000, for remote clients |

The catalogue is cached for 10 minutes.

## Develop

```bash
python3 build.py                                  # from the repo root: writes site/products.json
pip install -e "./mcp_server[test]"
python3 -m pytest mcp_server                      # catalogue logic + an end-to-end stdio session
```

The GitHub Pages workflow runs these tests on every push to `main`. If they fail, the site is not deployed.
