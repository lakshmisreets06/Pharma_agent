# Baylor Pharmaceutical: agent-readable site prototype

Live preview (GitHub Pages): https://lakshmisreets06.github.io/Pharma_agent/

Every push to `main` rebuilds the site and redeploys it (`.github/workflows/pages.yml`), and the deploy stops if `check.py` finds an error.

Open `site/index.html` in a browser. No server is needed.

## "Ask Baylor" assistant
Every page has an *Ask Baylor* button. The assistant runs in the visitor's browser with no server and no AI service. It answers questions about brands, molecules, strengths, therapy areas, manufacturers, side-effect reporting and how to get in touch.

- It uses only fields marked `stated`. `build.py` writes them into `site/assistant.js`, so it cannot repeat an unconfirmed fact. Unconfirmed strengths are labelled as such.
- It refuses dosing, pregnancy, interaction and "should I take" questions, and refers people to a doctor or pharmacist.
- To change how it answers, edit `assistant.js` in the repo root, then rebuild.

## MCP server for AI assistants
`mcp_server/` lets Claude and other MCP clients look up Baylor's catalogue: search, product details, brands by molecule, therapy areas and company information. It returns confirmed facts only by default. Setup is in [mcp_server/README.md](mcp_server/README.md).

## Photos
`assets/photos/` holds 7 free photos from Unsplash (Unsplash License: free for commercial use, no permission needed). Each page that uses one credits the photographer, and the photos are captioned as illustrative, because they don't show Baylor's own premises, staff or products. Photographers and source pages are listed in `PHOTOS` in `build.py`. To replace a photo, save a 1200×675 JPEG (1600×900 for `hero.jpg`) under the same name and update its entry in `PHOTOS`.

Product pages use only Baylor's real pack photos. AI-generated or stock images of medicine packs would misrepresent the products.

## Change the content
1. Edit `data/products.json`. Each field has a `status`:
   - `stated`: printed on the current baylorpharma.com page
   - `to_confirm`: hinted at only, so Baylor must confirm it
   - `missing`: not published anywhere
2. When Baylor confirms a field, fill in the value and set its status to `stated`.
3. Run `python3 build.py` (Python 3, no packages needed).
4. Run `python3 check.py`. It fails on broken links, missing titles, extra H1s, bad JSON-LD, or any unconfirmed field leaking into JSON-LD.

The build overwrites files in `site/` rather than deleting the folder first. If you remove a product, delete its old page by hand.

Only fields marked `stated` go into the schema.org JSON-LD, so machines never read unconfirmed facts.

## Add pack images and prescribing information
Files are matched by the product slug, the last part of the product page's address (for example `cefbay`):
- Pack shot: `assets/products/<slug>.jpg` (or `.webp` / `.png`). Use a square or 4:3 image, about 800 px wide.
- Prescribing information / leaflet: `assets/pi/<slug>.pdf`, the approved version only.

Then run `python3 build.py`. Each product page then shows the image and a download link, and both are added to the JSON-LD, products.json, the product's own JSON file and llms.txt. Until a file is added, the page shows a labelled placeholder marked Missing, and `site/data-gaps.html` counts what's still needed.

## Put it online
Build a review copy that search engines ignore, with a working contact form on Netlify:

    python3 build.py --preview --netlify --zip

This writes `site/` and `baylor-site-preview.zip`.

**Netlify (easiest).** Sign in at app.netlify.com, open *Sites*, and drag the `site` folder onto the deploy area. You get an address like `https://<name>.netlify.app`. Enquiries appear under *Forms* in the Netlify dashboard. Turn on email notifications there.

**Cloudflare Pages.** Workers & Pages > Create > Pages > *Upload assets*, then upload the zip. Cloudflare has no built-in forms, so set `FORM_ENDPOINT` to a form service such as Formspree and build without `--netlify`.

**Going live on baylorpharma.com** (only after Baylor signs off the data on `data-gaps.html`):

    python3 build.py --netlify --zip

Deploy that, then point the baylorpharma.com DNS at the host. `_redirects` sends every old WordPress address (for example `/bayros-gold/`, `/about-us/`, `/service/cardiology/`) to its new page with a 301, so existing links and Google rankings carry over.

| Flag | Effect |
|---|---|
| `--preview` | `noindex` on every page, `robots.txt` blocks all crawlers, `X-Robots-Tag` header |
| `--netlify` | contact form posts to Netlify Forms (with a spam honeypot) |
| `--site-url URL` | canonical links, sitemap and JSON-LD use this address |
| `--zip` | also writes a deploy zip |

## Before going live
- In build.py, set `SITE_URL` to the live domain and `FORM_ENDPOINT` to a form backend.
- Work through `site/data-gaps.html`, which lists every unconfirmed field (the page is set to noindex).
- Add the plain email address, business hours, and the licence and GMP details.

## What's in the output
| File | Purpose |
|---|---|
| index.html, products/, molecules.html, quality.html, contact.html | Pages for people, each with its own title, meta description, one H1 and JSON-LD |
| areas/*.html | One page per therapy area, with its brands and confirmed molecules |
| about.html | Company facts, with missing items flagged |
| faq.html | FAQ with FAQPage JSON-LD, built only from confirmed data |
| products/<slug>.json | One machine-readable record per product |
| 404.html | Not-found page (set it as the error page on your host) |
| products.json | Full catalogue for partners, procurement systems and AI agents |
| llms.txt | Summary for LLM crawlers |
| sitemap.xml, robots.txt | Crawl hints |
