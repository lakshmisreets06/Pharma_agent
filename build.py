#!/usr/bin/env python3
"""Static site generator for the Baylor Pharmaceutical prototype.

Edit data/products.json, then run:  python3 build.py
Output goes to ./site  (plain HTML, no server needed - open site/index.html).

Set SITE_URL to the live domain before deploying so canonical URLs,
sitemap.xml and JSON-LD point at the right place.
Set FORM_ENDPOINT to a form backend (Formspree, a WordPress REST route,
your own API...) so the enquiry form actually posts somewhere.
"""
import json, html, shutil, datetime
from pathlib import Path

ROOT = Path(__file__).parent
SITE_URL = "https://baylorpharma.com"
FORM_ENDPOINT = ""          # e.g. "https://formspree.io/f/xxxx" - empty = preview mode; "netlify" = Netlify Forms
BASE = ""                   # --github: path the site is served under, e.g. "/baylor-site"
GITHUB = False              # --github: GitHub Pages output (redirect pages instead of _redirects)
PREVIEW = False             # --preview: hide every page from search engines (for review deploys)
OUT = ROOT / "site"

data = json.loads((ROOT / "data" / "products.json").read_text())
CO = data["company"]
PRODUCTS = data["products"]
TODAY = datetime.date.today().isoformat()

e = lambda s: html.escape(str(s)) if s is not None else ""

STATUS_LABEL = {"stated": "On current site", "to_confirm": "To confirm", "missing": "Missing"}


def badge(status):
    return f'<span class="badge b-{status}">{STATUS_LABEL[status]}</span>'


def comp_text(p, with_strength=True):
    c = p["composition"]["value"]
    if not c:
        return None
    parts = []
    for m in c:
        s = m["molecule"]
        if with_strength and m.get("strength"):
            s += f' {m["strength"]}'
        parts.append(s)
    return " + ".join(parts)


def maker_text(m):
    return m["name"] + (f" (a subsidiary of {m['parent']})" if m.get("parent") else "")


def makers():
    """Distinct manufacturers with status 'stated', in catalogue order."""
    out = {}
    for p in PRODUCTS:
        m = p["manufacturer"]
        if m["status"] == "stated":
            out.setdefault((m["value"]["name"], m["value"]["address"]), {**m["value"], "brands": []})["brands"].append(p["brand"])
    return list(out.values())


def completeness(p):
    fields = ["composition", "dosage_form", "pack_size", "indication", "therapy_area", "manufacturer"]
    score = sum({"stated": 1, "to_confirm": 0.5, "missing": 0}[p[f]["status"]] for f in fields)
    return round(100 * score / len(fields))


def areas():
    out = {}
    for p in PRODUCTS:
        a = p["therapy_area"]["value"].split(" /")[0]
        out.setdefault(a, []).append(p)
    return out


# ---------------------------------------------------------------- assets
# Drop files here; they are picked up by file name (the product slug):
#   assets/products/<slug>.webp|jpg|jpeg|png   pack shot
#   assets/pi/<slug>.pdf                        approved prescribing information / leaflet
ASSETS = ROOT / "assets"
IMG_EXT = (".webp", ".jpg", ".jpeg", ".png")


def product_image(p):
    """Site-relative path of the pack shot (e.g. 'products/img/cefbay.jpg') or None."""
    for ext in IMG_EXT:
        if (ASSETS / "products" / f"{p['slug']}{ext}").exists():
            return f"products/img/{p['slug']}{ext}"
    return None


def variant_image(p, v):
    """Pack shot for one strength: assets/products/<slug>--<variant id>.<ext>.
    A product with a single strength falls back to its main pack shot."""
    for ext in IMG_EXT:
        if (ASSETS / "products" / f"{p['slug']}--{v['id']}{ext}").exists():
            return f"products/img/{p['slug']}--{v['id']}{ext}"
    return product_image(p) if len(p["variants"]) == 1 else None


def variant_comp(v):
    return " + ".join(f'{m["molecule"]} {m["strength"]}' if m.get("strength") else m["molecule"] for m in v["composition"]) or None


def product_pi(p):
    """(site-relative path, size in KB) of the PI PDF, or None."""
    f = ASSETS / "pi" / f"{p['slug']}.pdf"
    return (f"products/pi/{p['slug']}.pdf", max(1, round(f.stat().st_size / 1024))) if f.exists() else None


# Free photos from Unsplash (Unsplash License: free to use, no permission needed). Credited on the page.
# Illustrative only: they are not Baylor's premises, staff or products.
PHOTOS = {
    "hero": ("A technician in cleanroom clothing checks a tablet beside a lab cabinet",
             "Toon Lambrechts", "https://unsplash.com/photos/a-person-in-a-blue-mask-and-gloves-holding-a-tablet-HruSbX2a77M"),
    "cardiology": ("A doctor measures a patient's blood pressure with a cuff and stethoscope",
                   "Vitaly Gariev", "https://unsplash.com/photos/doctor-checks-patients-blood-pressure-with-stethoscope-NDOYHZ_98Rw"),
    "diabetology": ("A person checks their blood glucose with a meter and test strip",
                    "Sweet Life", "https://unsplash.com/photos/a-person-blood-glucose-testing-using-gluco-meter-SBtNby0IiG0"),
    "gynecology": ("A pregnant woman holds her belly", "Camylla Battani",
                   "https://unsplash.com/photos/pregnant-woman-holding-belly-before-wooden-door-son4VHt4Ld0"),
    "anti-infectives": ("Bacterial colonies growing in a petri dish", "Michael Schiffer",
                        "https://unsplash.com/photos/scope-image-13UugSL9q7A"),
    "about": ("Pharmacy shelves stocked with medicine boxes", "Árpád Czapp",
              "https://unsplash.com/photos/a-room-filled-with-lots-of-shelves-filled-with-boxes-and-boxes-tvP6pCnq9iI"),
    "quality": ("A pipette drips liquid into a glass vial in a laboratory", "CDC",
                "https://unsplash.com/photos/pipette-dripping-liquid-into-glass-vial-IFpQtennlj8"),
}


def photo(key):
    """Site-relative path of a photo, or None if its file is missing."""
    return f"img/{key}.jpg" if (ASSETS / "photos" / f"{key}.jpg").exists() and key in PHOTOS else None


def photo_credit(key):
    _, who, url = PHOTOS[key]
    return f'Illustrative photo by <a href="{e(url)}" rel="nofollow noopener">{e(who)}</a> on Unsplash'


def figure(key, pre, cls="photo"):
    if not photo(key):
        return ""
    alt = PHOTOS[key][0]
    return (f'<figure class="{cls}"><img src="{pre}{photo(key)}" alt="{e(alt)}" width="1200" height="675" loading="lazy">'
            f'<figcaption>{photo_credit(key)}</figcaption></figure>')


def copy_assets():
    for key in PHOTOS:
        if photo(key):
            (OUT / "img").mkdir(parents=True, exist_ok=True)
            shutil.copy2(ASSETS / "photos" / f"{key}.jpg", OUT / photo(key))
    for p in PRODUCTS:
        img, pi = product_image(p), product_pi(p)
        if img:
            dst = OUT / img
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ASSETS / "products" / Path(img).name, dst)
        for v in p["variants"]:
            vi = variant_image(p, v)
            if vi and vi != img:
                (OUT / vi).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ASSETS / "products" / Path(vi).name, OUT / vi)
        if pi:
            dst = OUT / pi[0]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ASSETS / "pi" / f"{p['slug']}.pdf", dst)


def placeholder_pack(p):
    """Neutral drawn pack, clearly labelled, used until a real pack shot is added."""
    return (f'<svg viewBox="0 0 320 220" role="img" aria-label="Pack image for {e(p["brand"])} not yet available" style="width:100%;height:auto;display:block">'
            '<rect width="320" height="220" fill="#eef2f7"/>'
            '<g transform="translate(70,40)"><polygon points="0,30 150,30 180,0 30,0" fill="#dfe5ee"/>'
            '<polygon points="150,30 180,0 180,110 150,140" fill="#c9d2df"/>'
            '<rect x="0" y="30" width="150" height="110" fill="#fff" stroke="#c9d2df"/>'
            '<rect x="0" y="30" width="150" height="10" fill="#0b5c6b"/>'
            f'<text x="75" y="92" text-anchor="middle" font-family="system-ui,sans-serif" font-size="17" font-weight="700" fill="#14213d">{e(p["brand"])}</text>'
            '<text x="75" y="112" text-anchor="middle" font-family="system-ui,sans-serif" font-size="10" fill="#46536b">Baylor Pharmaceutical</text></g>'
            '<text x="160" y="205" text-anchor="middle" font-family="system-ui,sans-serif" font-size="11" fill="#46536b">Pack image to come</text></svg>')


def slugify(s):
    return "".join(c if c.isalnum() else "-" for c in s.lower()).strip("-").replace("--", "-")


def area_of(p):
    return p["therapy_area"]["value"].split(" /")[0]


def area_url(name):
    return f"areas/{slugify(name)}.html"


def stated_molecules():
    """molecule -> brands, using only compositions marked 'stated'."""
    idx = {}
    for p in PRODUCTS:
        if p["composition"]["status"] != "stated":
            continue
        for m in p["composition"]["value"]:
            idx.setdefault(m["molecule"], []).append(p)
    return idx


AREA_BLURB = {
    "Cardiology": "Formulations for hypertension, dyslipidaemia and secondary prevention after acute coronary syndrome or stroke.",
    "Diabetology": "Oral therapy for glycaemic control in type 2 diabetes.",
    "Anti-infectives": "Oral antibiotics for surgical-site and skin and soft-tissue infections.",
    "Gynecology": "Progesterone support for pregnancy, including preterm labour and bad obstetric history.",
}


# ---------------------------------------------------------------- JSON-LD
def org_ld():
    a = CO["address"]
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "@id": f"{SITE_URL}/#org",
        "name": CO["legal_name"],
        "alternateName": CO["short_name"],
        "url": SITE_URL + "/",
        "slogan": CO["tagline"],
        "telephone": CO["telephone"],
        "address": {
            "@type": "PostalAddress",
            "streetAddress": a["street"],
            "addressLocality": a["locality"],
            "addressRegion": a["region"],
            "postalCode": a["postal_code"],
            "addressCountry": a["country"],
        },
        "knowsAbout": CO["therapy_areas"],
        **({"email": CO["email"]["value"]} if CO["email"]["status"] == "stated" else {}),
        **({"sameAs": CO["same_as"]} if CO.get("same_as") else {}),
    }


def drug_ld(p):
    """Only fields with status 'stated' are published to machines."""
    ld = {
        "@context": "https://schema.org",
        "@type": "Drug",
        "name": p["brand"],
        "url": f"{SITE_URL}/products/{p['slug']}.html",
        "isProprietary": True,
        # Baylor markets the brand; the maker goes in "manufacturer" only when it is stated
        "brand": {"@type": "Brand", "name": p["brand"]},
        "subjectOf": {"@type": "WebPage", "url": f"{SITE_URL}/products/{p['slug']}.html", "publisher": {"@id": f"{SITE_URL}/#org"}},
    }
    m = p["manufacturer"]
    if m["status"] == "stated":
        ld["manufacturer"] = {"@type": "Organization", "name": m["value"]["name"], "address": m["value"]["address"]}
    if p["legal_status"]["status"] == "stated":
        ld["legalStatus"] = p["legal_status"]["value"]
        if "prescription only" in p["legal_status"]["value"].lower():
            ld["prescriptionStatus"] = "https://schema.org/PrescriptionOnly"
    if p["composition"]["status"] == "stated":
        ld["activeIngredient"] = [m["molecule"] for m in p["composition"]["value"]]
        strengths = [f'{m["molecule"]} {m["strength"]}' for m in p["composition"]["value"] if m.get("strength")]
        if strengths:
            ld["drugUnit"] = " + ".join(strengths)
    if p["dosage_form"]["status"] == "stated":
        ld["dosageForm"] = p["dosage_form"]["value"]
    strengths = [v for v in p["variants"] if v["status"] == "stated" and v["composition"]]
    if strengths:
        ld["availableStrength"] = [
            {"@type": "DrugStrength", "name": v["label"],
             "description": variant_comp(v) + (f', {v["pack"]}' if v.get("pack") else ""),
             **({"image": f"{SITE_URL}/{variant_image(p, v)}"} if variant_image(p, v) else {})}
            for v in strengths]
    if p["indication"]["status"] == "stated":
        ld["indication"] = {"@type": "MedicalIndication", "name": p["indication"]["value"]}
    if p["therapy_area"]["status"] == "stated":
        ld["relevantSpecialty"] = p["therapy_area"]["value"]
    if product_image(p):
        ld["image"] = f"{SITE_URL}/{product_image(p)}"
    if product_pi(p):
        ld["prescribingInfo"] = f"{SITE_URL}/{product_pi(p)[0]}"
    return ld


def breadcrumb_ld(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE_URL + u}
            for i, (n, u) in enumerate(items)
        ],
    }


def ld_tags(*objs):
    return "\n".join(
        f'<script type="application/ld+json">{json.dumps(o, ensure_ascii=False)}</script>' for o in objs
    )


# ---------------------------------------------------------------- layout
CSS = """
:root{--ink:#14213d;--ink2:#46536b;--line:#dfe5ee;--bg:#f6f8fb;--card:#fff;--brand:#0b5c6b;--brand2:#0e7c86;--accent:#e0a526;
--ok:#1f7a4d;--okbg:#e5f4ec;--warn:#8a5a00;--warnbg:#fff3d6;--miss:#a32a2a;--missbg:#fbe6e6;--r:10px}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif;color:var(--ink);background:var(--bg)}
a{color:var(--brand2)}a:hover{color:var(--brand)}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
.proto{background:#14213d;color:#dfe7f5;font-size:13px;padding:7px 0;text-align:center}
.proto b{color:var(--accent)}
header.top{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}
header.top .wrap{display:flex;align-items:center;gap:24px;height:64px}
.logo{font-weight:800;font-size:19px;letter-spacing:-.3px;color:var(--brand);text-decoration:none;white-space:nowrap}
.logo span{color:var(--ink2);font-weight:500}
nav.main{display:flex;gap:4px;margin-left:auto;flex-wrap:wrap}
nav.main a{color:var(--ink);text-decoration:none;padding:8px 12px;border-radius:8px;font-size:15px}
nav.main a:hover,nav.main a.on{background:var(--bg);color:var(--brand)}
nav.main a.cta{background:var(--brand);color:#fff}nav.main a.cta:hover{background:var(--brand2)}
.hero{background:linear-gradient(135deg,#0b5c6b,#0e3f5c);color:#fff;padding:64px 0 56px;position:relative;overflow:hidden}
.hero.has-photo{background:linear-gradient(90deg,rgba(9,52,64,.96) 0%,rgba(11,92,107,.88) 45%,rgba(11,92,107,.35) 75%,rgba(11,92,107,.15) 100%),var(--hero) center right/cover no-repeat;padding:88px 0 72px}
.hero .credit{position:absolute;right:12px;bottom:8px;font-size:11px;color:rgba(255,255,255,.75)}.hero .credit a{color:#fff}
@media(max-width:800px){.hero.has-photo{background:linear-gradient(180deg,rgba(9,52,64,.92),rgba(11,92,107,.85)),var(--hero) center/cover no-repeat;padding:56px 0 64px}}
figure.photo{margin:0 0 20px;border-radius:var(--r);overflow:hidden;background:#dfe5ee}
figure.photo img{display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover}
figure.photo figcaption,figure.side figcaption{font-size:12px;color:var(--ink2);padding:6px 10px;background:#fff;border:1px solid var(--line);border-top:0}
figure.photo figcaption a,figure.side figcaption a{color:var(--ink2)}
.banner{max-height:340px}.banner img{max-height:300px}
figure.side{margin:0;border-radius:var(--r);overflow:hidden}figure.side img{display:block;width:100%;height:220px;object-fit:cover}
a.card.has-img{padding:0;overflow:hidden}a.card.has-img img{display:block;width:100%;height:140px;object-fit:cover}a.card.has-img .in{padding:16px 20px 20px}
.hero h1{font-size:clamp(28px,4vw,42px);line-height:1.15;margin:0 0 14px;max-width:780px;letter-spacing:-.5px}
.hero p{font-size:18px;color:#cfe6ea;max-width:680px;margin:0 0 26px}
.btn{display:inline-block;padding:11px 20px;border-radius:8px;font-weight:600;text-decoration:none;border:0;cursor:pointer;font-size:15px}
.btn.p{background:var(--accent);color:#14213d}.btn.p:hover{filter:brightness(1.05);color:#14213d}
.btn.g{background:rgba(255,255,255,.12);color:#fff}.btn.g:hover{background:rgba(255,255,255,.2);color:#fff}
.btn.b{background:var(--brand);color:#fff}.btn.b:hover{background:var(--brand2);color:#fff}
.stats{display:flex;gap:36px;margin-top:36px;flex-wrap:wrap}
.stats div{font-size:14px;color:#b9d6db}.stats b{display:block;font-size:28px;color:#fff}
section{padding:48px 0}
h2{font-size:26px;margin:0 0 6px;letter-spacing:-.3px}
.sub{color:var(--ink2);margin:0 0 24px}
.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(240px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:20px}
.card h3{margin:0 0 6px;font-size:18px}
.card .muted{color:var(--ink2);font-size:14px}
a.card{text-decoration:none;color:inherit;display:block;transition:border-color .15s,transform .15s}
a.card:hover{border-color:var(--brand2);transform:translateY(-2px)}
.pill{display:inline-block;font-size:12px;padding:2px 9px;border-radius:99px;background:#e7f2f4;color:var(--brand);font-weight:600}
.badge{display:inline-block;font-size:11.5px;padding:2px 8px;border-radius:99px;font-weight:600;white-space:nowrap;vertical-align:middle}
.b-stated{background:var(--okbg);color:var(--ok)}.b-to_confirm{background:var(--warnbg);color:var(--warn)}.b-missing{background:var(--missbg);color:var(--miss)}
.crumbs{font-size:14px;color:var(--ink2);padding:18px 0 0}.crumbs a{color:var(--ink2)}
.page-h{padding:28px 0 8px}.page-h h1{font-size:34px;margin:0 0 6px;letter-spacing:-.4px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
th,td{text-align:left;padding:12px 14px;border-bottom:1px solid var(--line);vertical-align:top;font-size:15px}
th{background:#eef2f7;font-size:13px;text-transform:uppercase;letter-spacing:.4px;color:var(--ink2)}
tr:last-child td{border-bottom:0}
.facts th{width:190px;text-transform:none;letter-spacing:0;font-size:14px;background:#f4f6fa}
.note{font-size:13px;color:var(--ink2);margin-top:4px}
.filters{display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap}
input,select,textarea{font:inherit;padding:10px 12px;border:1px solid #c9d2df;border-radius:8px;background:#fff;color:var(--ink);width:100%}
input:focus,select:focus,textarea:focus{outline:2px solid var(--brand2);outline-offset:1px;border-color:transparent}
.filters input{flex:1;min-width:220px}.filters select{width:auto}
.meter{height:6px;background:#e8edf3;border-radius:9px;overflow:hidden;width:90px;display:inline-block;vertical-align:middle;margin-right:6px}
.meter i{display:block;height:100%;background:var(--brand2)}
.two{display:grid;grid-template-columns:1.4fr 1fr;gap:28px}
@media(max-width:800px){.two{grid-template-columns:1fr}.two>.side{order:-1}nav.main a:not(.cta){display:none}.facts th{width:120px}}
form .row{margin-bottom:14px}form label{display:block;font-weight:600;font-size:14px;margin-bottom:5px}
.types{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px}
.types label{font-weight:500;border:1px solid var(--line);border-radius:8px;padding:10px 12px;cursor:pointer;background:#fff;display:flex;gap:8px;align-items:center;margin:0}
.types input{width:auto}
.types label:has(input:checked){border-color:var(--brand2);background:#eef7f8}
.msg{padding:14px;border-radius:8px;margin-top:14px;display:none}
.msg.show{display:block}.msg.ok{background:var(--okbg);color:var(--ok)}.msg.info{background:#eef2f7;color:var(--ink)}
pre{background:#14213d;color:#dfe7f5;padding:14px;border-radius:8px;overflow:auto;font-size:13px}
.agent{background:#fff;border:1px dashed var(--brand2);border-radius:var(--r);padding:22px}
.agent code{background:#eef2f7;padding:2px 6px;border-radius:5px;font-size:14px}
footer{background:#0f1b33;color:#aab6cc;padding:40px 0 24px;margin-top:40px;font-size:14px}
footer a{color:#dfe7f5;text-decoration:none}footer a:hover{text-decoration:underline}
footer .cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:24px}
footer h4{color:#fff;margin:0 0 10px;font-size:14px;text-transform:uppercase;letter-spacing:.5px}
footer ul{list-style:none;padding:0;margin:0}footer li{margin:4px 0}
.legal{border-top:1px solid #253455;margin-top:28px;padding-top:16px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}
.az{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:20px}.az a{padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:#fff;text-decoration:none;font-weight:600}
.check li{margin:8px 0}
.strengths{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));margin-top:16px}
.sv{background:#fff;border:1px solid var(--line);border-radius:var(--r);overflow:hidden;display:flex;flex-direction:column}
.sv:target{outline:2px solid var(--brand2)}
.sv{scroll-margin-top:84px}
.sv .ph{background:#fff;border-bottom:1px solid var(--line);height:170px;display:flex;align-items:center;justify-content:center}
.sv .ph img{max-width:100%;max-height:170px;object-fit:contain}
.sv .ph .none{color:var(--ink2);font-size:13px;text-align:center;padding:0 16px}
.sv .bd{padding:14px 16px 16px}.sv h3{margin:0 0 4px;font-size:17px}
.sv dl{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:10px 0 0;font-size:14px}
.sv dt{color:var(--ink2)}.sv dd{margin:0}
.sv.pending{border-style:dashed}
"""

NAV = [("Home", "index.html"), ("Products", "products/index.html"), ("Molecule index", "molecules.html"),
       ("Quality", "quality.html"), ("About", "about.html")]


def page(path, title, desc, body, ld=(), active="", noindex=False, extra_head=""):
    depth = path.count("/")
    pre = "../" * depth
    nav = "".join(
        f'<a href="{pre}{u}" class="{"on" if n == active else ""}">{n}</a>' for n, u in NAV
    ) + f'<a class="cta" href="{pre}contact.html">Enquire</a>'
    a = CO["address"]
    canonical = f"{SITE_URL}/{path}".replace("/index.html", "/")
    area_links = "".join(
        f'<li><a href="{pre}{area_url(k)}">{e(k)}</a></li>' for k in areas()
    )
    doc = f"""<!doctype html>
<html lang="en-IN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canonical}">
{'<meta name="robots" content="noindex,nofollow">' if (noindex or PREVIEW) else '<meta name="robots" content="index,follow,max-image-preview:large">'}
<meta property="og:type" content="website"><meta property="og:site_name" content="{e(CO['legal_name'])}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{canonical}">
<link rel="alternate" type="application/json" href="{pre}products.json" title="Product catalogue (JSON)">
<link rel="alternate" type="text/plain" href="{pre}llms.txt" title="LLM summary">
{extra_head}
<style>{CSS}</style>
{ld_tags(*ld)}
</head>
<body>
<div class="proto"><b>Prototype</b> &nbsp;·&nbsp; Fields tagged “To confirm” or “Missing” need Baylor’s approval before this goes live.</div>
<header class="top"><div class="wrap">
<a class="logo" href="{pre}index.html">Baylor <span>Pharmaceutical</span></a>
<nav class="main" aria-label="Main">{nav}</nav>
</div></header>
<main>
{body.replace("{{pre}}", pre)}
</main>
<footer><div class="wrap">
<div class="cols">
<div><h4>{e(CO['legal_name'])}</h4><p>{e(a['street'])},<br>{e(a['locality'])} {e(a['postal_code'])}, India</p>
<p><a href="tel:{e(CO['telephone'])}">{e(CO['telephone'])}</a>{f'<br><a href="mailto:{e(CO["email"]["value"])}">{e(CO["email"]["value"])}</a>' if CO["email"]["status"] == "stated" else ""}</p>
<p>{" · ".join(f'<a href="{e(u)}" rel="me noopener">{e(u.split("/")[2].replace("www.", "").split(".")[0].title())}</a>' for u in CO.get("same_as", []))}</p></div>
<div><h4>Therapy areas</h4><ul>{area_links}</ul></div>
<div><h4>Company</h4><ul><li><a href="{pre}about.html">About Baylor</a></li><li><a href="{pre}faq.html">FAQ</a></li>
<li><a href="{pre}quality.html">Quality &amp; safety</a></li>
<li><a href="{pre}quality.html#report">Report a side effect</a></li><li><a href="{pre}contact.html">Contact</a></li></ul></div>
<div><h4>For systems &amp; AI agents</h4><ul><li><a href="{pre}products.json">products.json</a></li>
<li><a href="{pre}llms.txt">llms.txt</a></li><li><a href="{pre}sitemap.xml">sitemap.xml</a></li></ul></div>
</div>
<div class="legal"><span>© {datetime.date.today().year} {e(CO['legal_name'])}. All rights reserved.</span>
<span>Information on this site is intended for registered medical practitioners.</span></div>
</div></footer>
<script src="{pre}assistant.js" defer></script>
</body></html>"""
    f = OUT / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(doc)


# ---------------------------------------------------------------- pages
def build_home():
    ar = areas()
    def area_card(k, v):
        key = slugify(k)
        img = f'<img src="{{{{pre}}}}{photo(key)}" alt="" loading="lazy" width="600" height="338">' if photo(key) else ""
        return (f'<a class="card{" has-img" if img else ""}" href="{{{{pre}}}}{area_url(k)}">{img}<div class="in">'
                f'<span class="pill">{len(v)} product{"s" if len(v)>1 else ""}</span>'
                f'<h3 style="margin-top:10px">{e(k)}</h3><div class="muted">{e(", ".join(p["brand"] for p in v))}</div></div></a>')
    area_cards = "".join(area_card(k, v) for k, v in ar.items())
    feat = [p for p in PRODUCTS if p["composition"]["status"] == "stated"]
    feat_cards = "".join(
        f'<a class="card" href="{{{{pre}}}}products/{p["slug"]}.html">'
        + (f'<img src="{{{{pre}}}}{product_image(p)}" alt="" loading="lazy" style="width:100%;height:150px;object-fit:contain;display:block;margin-bottom:10px">' if product_image(p) else "")
        + f'<span class="pill">{e(area_of(p))}</span>'
        f'<h3 style="margin-top:10px">{e(p["brand"])}</h3><div class="muted">{e(comp_text(p))}</div></a>'
        for p in feat
    )
    n_conf = len(feat)
    body = f"""
<div class="hero{' has-photo' if photo('hero') else ''}"{f' style="--hero:url({{{{pre}}}}{photo("hero")})" role="img" aria-label="{e(PHOTOS["hero"][0])}"' if photo('hero') else ''}><div class="wrap">
<h1>Cardiology, diabetology and women’s-health formulations from Navi Mumbai</h1>
<p>{e(CO['legal_name'])} markets branded generics for Indian prescribers. You can search the full catalogue by brand or by molecule, or send an enquiry straight to the right team.</p>
<div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn p" href="{{{{pre}}}}products/index.html">Browse products</a><a class="btn g" href="{{{{pre}}}}contact.html">Distributor &amp; doctor enquiries</a></div>
<div class="stats"><div><b>{len(PRODUCTS)}</b>brands</div><div><b>{len(ar)}</b>therapy areas</div><div><b>Navi Mumbai</b>headquarters</div></div>
</div>{f'<div class="credit">{photo_credit("hero")}</div>' if photo("hero") else ""}</div>
<section><div class="wrap">
<h2>Therapy areas</h2><p class="sub">Each area has its own page listing its products and molecules.</p>
<div class="grid">{area_cards}</div>
</div></section>
<section style="padding-top:0"><div class="wrap">
<h2>Our brands</h2><p class="sub">{"All " + str(len(PRODUCTS)) + " brands" if n_conf == len(PRODUCTS) else f"{n_conf} of {len(PRODUCTS)} brands"} with published compositions. Open a brand for its pack, form, pack size and manufacturer.</p>
<div class="grid">{feat_cards}</div>
</div></section>
<section style="padding-top:0"><div class="wrap two">
<div class="card"><h2 style="font-size:22px">Why prescribers and distributors work with us</h2>
<p class="muted">This space is for evidence, not adjectives. Add licence numbers, GMP / WHO-GMP certificates, plant locations, years in operation and distributor coverage.</p>
<p>{badge('missing')} Quality credentials aren’t published yet. <a href="{{{{pre}}}}quality.html">See the checklist →</a></p></div>
<div class="agent"><h3 style="margin-top:0">Machine-readable catalogue</h3>
<p class="muted">AI assistants, procurement systems and partners can read the catalogue directly, with no scraping needed.</p>
<p><code>/products.json</code> structured catalogue<br><code>/llms.txt</code> summary for language models<br><code>schema.org/Drug</code> markup on every product page</p></div>
</div></section>"""
    page("index.html", "Baylor Pharmaceutical | Cardiology & Diabetology Brands, Navi Mumbai",
         f"{CO['legal_name']}, Navi Mumbai: {len(PRODUCTS)} branded formulations in cardiology, diabetology, gynecology and anti-infectives. Search by brand or molecule.",
         body, ld=[org_ld(), {"@context": "https://schema.org", "@type": "WebSite", "name": CO["legal_name"], "url": SITE_URL + "/"}],
         active="Home")


def build_products():
    rows = ""
    for p in PRODUCTS:
        c = comp_text(p)
        rows += (
            f'<tr data-area="{e(p["therapy_area"]["value"].split(" /")[0])}" data-q="{e((p["brand"]+" "+(c or "")+" "+" ".join(v["label"] for v in p["variants"])).lower())}">'
            f'<td style="white-space:nowrap">'
            + (f'<img src="../{product_image(p)}" alt="" width="36" height="36" loading="lazy" style="object-fit:contain;vertical-align:middle;margin-right:8px;border-radius:4px;background:#fff">' if product_image(p) else "")
            + f'<a href="{p["slug"]}.html"><b>{e(p["brand"])}</b></a></td>'
            f'<td>{e(c) if c else "<span class=note>Not published</span>"} {badge(p["composition"]["status"])}</td>'
            f'<td>{e(p["dosage_form"]["value"]) if p["dosage_form"]["value"] else badge("missing")}</td>'
            f'<td>{e(p["therapy_area"]["value"])}</td>'
            f'<td>' + "<br>".join(f'<a href="{p["slug"]}.html#s-{e(v["id"])}">{e(v["label"])}</a>' + (f' {badge(v["status"])}' if v["status"] != "stated" else "") for v in p["variants"]) + '</td>'
            f'<td><span class="meter"><i style="width:{completeness(p)}%"></i></span>{completeness(p)}%</td></tr>'
        )
    opts = "".join(f'<option>{e(a)}</option>' for a in areas())
    body = f"""
<div class="wrap"><div class="crumbs"><a href="../index.html">Home</a> › Products</div>
<div class="page-h"><h1>Product catalogue</h1><p class="sub">{len(PRODUCTS)} brands. Search by brand or molecule. The data-complete column shows how much of each product’s record is published.</p></div>
<div class="filters"><input id="q" type="search" placeholder="Search brand or molecule, e.g. telmisartan" aria-label="Search products">
<select id="area" aria-label="Therapy area"><option value="">All therapy areas</option>{opts}</select></div>
<div style="overflow-x:auto"><table id="tbl"><thead><tr><th>Brand</th><th>Composition</th><th>Dosage form</th><th>Therapy area</th><th>Strengths</th><th>Data complete</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p id="none" class="note" style="display:none">No products match that search.</p>
<p class="note" style="margin-top:14px">Also available as <a href="../products.json">products.json</a>.</p>
</div>
<script>
const q=document.getElementById('q'),ar=document.getElementById('area'),rows=[...document.querySelectorAll('#tbl tbody tr')],none=document.getElementById('none');
function f(){{const t=q.value.trim().toLowerCase(),a=ar.value;let n=0;rows.forEach(r=>{{const ok=(!t||r.dataset.q.includes(t))&&(!a||r.dataset.area===a);r.style.display=ok?'':'none';n+=ok}});none.style.display=n?'none':'block';
history.replaceState(null,'',a?'#area='+encodeURIComponent(a):location.pathname)}}
const h=decodeURIComponent(location.hash.replace('#area=',''));if(h&&[...ar.options].some(o=>o.value===h))ar.value=h;
q.addEventListener('input',f);ar.addEventListener('change',f);f();
</script>"""
    itemlist = {"@context": "https://schema.org", "@type": "ItemList", "name": "Baylor product catalogue",
                "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{SITE_URL}/products/{p['slug']}.html", "name": p["brand"]}
                                    for i, p in enumerate(PRODUCTS)]}
    page("products/index.html", f"Products | {len(PRODUCTS)} Branded Formulations | Baylor Pharmaceutical",
         "Full Baylor Pharmaceutical catalogue: composition, dosage form and therapy area for every brand, searchable by molecule.",
         body, ld=[org_ld(), itemlist, breadcrumb_ld([("Home", "/"), ("Products", "/products/")])], active="Products")

    for p in PRODUCTS:
        def row(label, field, val):
            st = p[field]["status"]
            note = p[field].get("note")
            return (f'<tr><th>{label}</th><td>{e(val) if val else "<span class=note>Not published</span>"} {badge(st)}'
                    f'{f"<div class=note>{e(note)}</div>" if note else ""}</td></tr>')
        comp_rows = ""
        if p["composition"]["value"]:
            comp_rows = "<ul style='margin:0;padding-left:18px'>" + "".join(
                f'<li>{e(m["molecule"])}{" — " + e(m["strength"]) if m.get("strength") else ""}</li>' for m in p["composition"]["value"]) + "</ul>"
        cst = p["composition"]["status"]
        cnote = p["composition"].get("note")
        img, pi = product_image(p), product_pi(p)
        mk = p["manufacturer"]
        mk_row = ('<tr><th>Manufactured by</th><td>' + (
            f'{e(maker_text(mk["value"]))}<div class="note">{e(mk["value"]["address"])}'
            + (f' · Mfg. Lic. {e(mk["value"]["licence"])}' if mk["value"].get("licence") else "") + '</div>'
            if mk["value"] else '<span class=note>Not published</span>')
            + f' {badge(mk["status"])}' + (f'<div class=note>{e(mk["note"])}</div>' if mk.get("note") else "") + '</td></tr>')
        img_block = (f'<img src="../{img}" alt="{e(p["brand"])} pack: {e(comp_text(p) or "")}{", " + e(p["pack_size"]["value"]) if p["pack_size"]["value"] else ""}" style="width:100%;height:auto;max-height:260px;object-fit:contain;display:block">'
                     if img else placeholder_pack(p) + f'<div style="padding:8px 4px 0">{badge("missing")} <span class="note">Add assets/products/{e(p["slug"])}.jpg</span></div>')
        pi_cell = (f'<a href="../{pi[0]}" download>Download prescribing information</a> <span class="note">(PDF, {pi[1]} KB)</span>'
                   if pi else f'<span class=note>Not published</span> {badge("missing")}<div class="note">Add the approved PI / leaflet as assets/pi/{e(p["slug"])}.pdf</div>')
        def sv_card(v):
            vi, vc = variant_image(p, v), variant_comp(v)
            ph = (f'<img src="../{vi}" alt="{e(v["label"])} pack: {e(vc or "")}{", " + e(v["pack"]) if v.get("pack") else ""}" loading="lazy">'
                  if vi else f'<div class="none">{"No pack photo yet" if v["status"] == "stated" else "Not on Baylor’s site"}</div>')
            facts = [("Composition", vc or "Not published"), ("Pack", v.get("pack") or "Not published")]
            if v.get("colour"):
                facts.append(("Colourant", v["colour"]))
            facts.append(("Prescribing info", f'<a href="../{pi[0]}" download>PDF</a>' if pi else "Not published"))
            dl = "".join(f"<dt>{k}</dt><dd>{val if k == 'Prescribing info' else e(val)}</dd>" for k, val in facts)
            return (f'<article class="sv{"" if v["status"] == "stated" else " pending"}" id="s-{e(v["id"])}"><div class="ph">{ph}</div>'
                    f'<div class="bd"><h3>{e(v["label"])}</h3>{badge(v["status"])}<dl>{dl}</dl>'
                    + (f'<p class="note">{e(v["note"])}</p>' if v.get("note") else "")
                    + f'<p class="note">Source: {e(v["source"])}</p></div></article>')
        n_s = len(p["variants"])
        strengths_html = (f'<section style="padding-bottom:0"><h2>Strengths</h2><p class="sub" style="margin:0">{n_s} strength{"s" if n_s > 1 else ""}'
                          + (" listed. Cards marked “To confirm” appear on online pharmacies but not on Baylor’s site." if any(v["status"] != "stated" for v in p["variants"]) else ".")
                          + f'</p><div class="strengths">{"".join(sv_card(v) for v in p["variants"])}</div></section>')
        related = [o for o in PRODUCTS if o is not p and o["therapy_area"]["value"] == p["therapy_area"]["value"]]
        rel = "".join(f'<a class="card" href="{o["slug"]}.html"><h3>{e(o["brand"])}</h3><div class="muted">{e(comp_text(o) or "Composition not published")}</div></a>' for o in related[:3])
        c = comp_text(p)
        body = f"""
<div class="wrap"><div class="crumbs"><a href="../index.html">Home</a> › <a href="index.html">Products</a> › {e(p['brand'])}</div>
<div class="page-h"><a class="pill" style="text-decoration:none" href="../{area_url(area_of(p))}">{e(p['therapy_area']['value'])}</a><h1 style="margin-top:8px">{e(p['brand'])}</h1>
<p class="sub">{e(c) if c else 'Composition to be published'}</p></div>
<div class="two">
<div><table class="facts">
<tr><th>Composition</th><td>{comp_rows or '<span class=note>Not published</span>'} {badge(cst)}{f'<div class=note>{e(cnote)}</div>' if cnote else ''}</td></tr>
{row('Dosage form','dosage_form',p['dosage_form']['value'])}
{row('Pack size','pack_size',p['pack_size']['value'])}
{row('Indication','indication',p['indication']['value'])}
{row('Therapy area','therapy_area',p['therapy_area']['value'])}
<tr><th>Marketed by</th><td>{e(CO['legal_name'])}</td></tr>
{mk_row}
{row('Legal status','legal_status',p['legal_status']['value'])}
<tr><th>Prescribing information</th><td>{pi_cell}</td></tr>
</table>
<p class="note">Source of the current data: <a href="{e(p['source_url'])}" rel="nofollow">{e(p['source_url'])}</a><br>
Machine-readable record: <a href="{e(p['slug'])}.json">{e(p['slug'])}.json</a></p></div>
<div class="side"><div class="card" style="padding:12px;margin-bottom:16px">{img_block}</div>
<div class="card"><h3>Need this product?</h3><p class="muted">Ask for samples, the product literature or distributor terms.</p>
<a class="btn b" href="../contact.html?product={e(p['slug'])}">Enquire about {e(p['brand'])}</a></div>
<div class="card" style="margin-top:16px"><h3>Report a side effect</h3><p class="muted">Pharmacovigilance reports go directly to our safety team.</p>
<a href="../quality.html#report">Report an adverse event →</a></div></div>
</div>
{strengths_html}
{f'<section><h2>More in {e(p["therapy_area"]["value"])}</h2><div class="grid" style="margin-top:16px">{rel}</div></section>' if rel else ''}
</div>"""
        desc = f"{p['brand']}" + (f" ({c})" if c else "") + f", marketed by {CO['legal_name']}. " + (p["indication"]["value"] + "." if p["indication"]["value"] else "")
        if len(desc) > 160:
            desc = desc[:157].rsplit(" ", 1)[0] + "…"
        short = " + ".join(m["molecule"].split(" (")[0] for m in p["composition"]["value"])
        title = f"{p['brand']} ({short}) | Baylor Pharmaceutical" if c else f"{p['brand']} | Baylor Pharmaceutical"
        if len(title) > 70:
            title = f"{p['brand']} ({short})"
        page(f"products/{p['slug']}.html", title,
             desc, body, ld=[org_ld(), drug_ld(p), breadcrumb_ld([("Home", "/"), ("Products", "/products/"), (p["brand"], f"/products/{p['slug']}.html")])],
             active="Products",
             extra_head=f'<link rel="alternate" type="application/json" href="{p["slug"]}.json" title="{e(p["brand"])} record (JSON)">')


def build_molecules():
    idx = {}
    for p in PRODUCTS:
        for m in p["composition"]["value"]:
            name = m["molecule"]
            if "not named" in name:
                continue
            idx.setdefault(name, []).append((p, p["composition"]["status"]))
    letters = sorted({k[0].upper() for k in idx})
    blocks = ""
    for L in letters:
        items = ""
        for mol in sorted(k for k in idx if k[0].upper() == L):
            prods = ", ".join(f'<a href="products/{p["slug"]}.html">{e(p["brand"])}</a>{" " + badge(st) if st != "stated" else ""}' for p, st in idx[mol])
            items += f"<tr><td><b>{e(mol)}</b></td><td>{prods}</td></tr>"
        blocks += f'<h2 id="{L}" style="margin-top:28px">{L}</h2><table><tbody>{items}</tbody></table>'
    nav = "".join(f'<a href="#{L}">{L}</a>' for L in letters)
    unknown = [p["brand"] for p in PRODUCTS if not p["composition"]["value"] or any("not named" in m["molecule"] for m in p["composition"]["value"])]
    body = f"""<div class="wrap"><div class="crumbs"><a href="index.html">Home</a> › Molecule index</div>
<div class="page-h"><h1>Molecule index</h1><p class="sub">Find a Baylor brand from its active ingredient. This is how doctors, chemists and AI assistants usually search.</p></div>
<div class="az">{nav}</div>{blocks}
<p class="note" style="margin-top:24px">Not indexed yet, because the molecule isn’t published: {e(", ".join(unknown))}.</p></div>"""
    page("molecules.html", "Molecule Index: Find Brands by Ingredient | Baylor Pharmaceutical",
         "A to Z index of active ingredients in Baylor Pharmaceutical brands, including vildagliptin, cefuroxime, progesterone and atorvastatin.",
         body, ld=[org_ld()], active="Molecule index")


def build_quality():
    sites = "; ".join(e(f"{maker_text(m)}, {m['address']}" + (f", Mfg. Lic. {m['licence']}" if m.get("licence") else "") + f" ({', '.join(m['brands'])})") for m in makers())
    body = """<div class="wrap"><div class="crumbs"><a href="index.html">Home</a> › Quality &amp; safety</div>
<div class="page-h"><h1>Quality &amp; patient safety</h1><p class="sub">Distributors and hospital buyers, and their AI assistants, check this page first.</p></div>
""" + figure("quality", "", "photo banner") + """
<div class="two"><div class="card"><h2 style="font-size:22px">Credentials to publish</h2>
<p class="muted">Only the manufacturing sites appear on the current site, on the packs. Fill in the rest only where Baylor can document it.</p>
<ul class="check">
<li>Baylor’s own drug licence numbers (marketing / wholesale, state FDA) <span class="badge b-missing">Missing</span></li>
<li>GMP / WHO-GMP certificate: issuing body, number, validity <span class="badge b-missing">Missing</span></li>
<li>Manufacturing sites <span class="badge b-stated">On current site</span><div class="note">Printed on the packs: {{sites}}</div></li>
<li>Quality-control and stability-testing practices <span class="badge b-missing">Missing</span></li>
<li>Bioequivalence data (Cefbay’s page already claims this, so link the study) <span class="badge b-to_confirm">To confirm</span></li>
<li>UCPMP compliance statement for promotional material <span class="badge b-missing">Missing</span></li>
</ul></div>
<div class="card" id="report"><h2 style="font-size:22px">Report a side effect</h2>
<p class="muted">Patients, doctors and pharmacists can report a suspected adverse drug reaction to any Baylor product.</p>
<p><a class="btn b" href="contact.html?type=adverse_event">Report an adverse event</a></p>
<p class="note">You can also report to India’s Pharmacovigilance Programme (PvPI) through the ADR PvPI helpline or app.</p></div></div></div>"""
    page("quality.html", "Quality, Certifications & Pharmacovigilance | Baylor Pharmaceutical",
         "Baylor Pharmaceutical's quality credentials and manufacturing standards, and how to report a side effect.",
         body.replace("{{sites}}", sites), ld=[org_ld()], active="Quality")


def build_contact():
    opts = "".join(f'<option value="{p["slug"]}">{e(p["brand"])}</option>' for p in PRODUCTS)
    types = [("distributor", "Become a distributor"), ("doctor", "Doctor: samples / literature"),
             ("export", "Export / institutional"), ("adverse_event", "Report a side effect"),
             ("careers", "Careers"), ("other", "Something else")]
    tr = "".join(f'<label><input type="radio" name="type" value="{v}" {"checked" if i==0 else ""} required> {l}</label>' for i, (v, l) in enumerate(types))
    a = CO["address"]
    body = f"""<div class="wrap"><div class="crumbs"><a href="index.html">Home</a> › Contact</div>
<div class="page-h"><h1>Contact &amp; enquiries</h1><p class="sub">Choose the type of enquiry and we’ll send it to the right team.</p></div>
<div class="two">
<form id="f" class="card" novalidate{' name="enquiry" method="POST" data-netlify="true" netlify-honeypot="bot-field"' if FORM_ENDPOINT == "netlify" else ""}>
{'<input type="hidden" name="form-name" value="enquiry"><p hidden><label>Leave this empty <input name="bot-field"></label></p>' if FORM_ENDPOINT == "netlify" else ""}
<div class="row"><label>What is this about?</label><div class="types">{tr}</div></div>
<div class="row"><label for="name">Name</label><input id="name" name="name" required autocomplete="name"></div>
<div class="row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
<div><label for="phone">Phone / WhatsApp</label><input id="phone" name="phone" type="tel" required autocomplete="tel" placeholder="+91"></div>
<div><label for="email">Email</label><input id="email" name="email" type="email" autocomplete="email"></div></div>
<div class="row" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
<div><label for="org">Clinic / company</label><input id="org" name="organisation" autocomplete="organization"></div>
<div><label for="city">City</label><input id="city" name="city" autocomplete="address-level2"></div></div>
<div class="row"><label for="product">Product (optional)</label><select id="product" name="product"><option value="">—</option>{opts}</select></div>
<div class="row"><label for="message">Message</label><textarea id="message" name="message" rows="5" required></textarea></div>
<label style="font-weight:400;font-size:14px;display:flex;gap:8px;align-items:flex-start;margin-bottom:14px"><input type="checkbox" required style="width:auto;margin-top:4px"> I agree that Baylor may contact me about this enquiry.</label>
<button class="btn b" type="submit">Send enquiry</button>
<div id="ok" class="msg ok"></div><div id="info" class="msg info"></div>
</form>
<div><div class="card"><h3>Head office</h3><p>{e(CO['legal_name'])}<br>{e(a['street'])},<br>{e(a['locality'])} {e(a['postal_code'])}, Maharashtra, India</p>
<p><b>Phone:</b> <a href="tel:{e(CO['telephone'])}">{e(CO['telephone'])}</a><br>
<b>Email:</b> <a href="mailto:{e(CO['email']['value'])}">{e(CO['email']['value'])}</a><br>
<b>Hours:</b> <span class="badge b-missing">Missing</span></p></div></div>
</div></div>
<script>
const ENDPOINT={json.dumps(FORM_ENDPOINT)};
const f=document.getElementById('f'),ok=document.getElementById('ok'),info=document.getElementById('info');
const qs=new URLSearchParams(location.search);
if(qs.get('product')){{f.product.value=qs.get('product');}}
if(qs.get('type')){{const r=f.querySelector('input[name=type][value="'+qs.get('type')+'"]');if(r)r.checked=true;}}
f.addEventListener('submit',async ev=>{{ev.preventDefault();ok.classList.remove('show');info.classList.remove('show');
if(!f.checkValidity()){{f.reportValidity();return}}
const d=Object.fromEntries(new FormData(f));d.submitted_at=new Date().toISOString();d.page=location.pathname;
if(!ENDPOINT){{info.innerHTML='<b>Preview mode.</b> No form backend is set (FORM_ENDPOINT in build.py). This is what would be sent:<pre>'+JSON.stringify(d,null,2).replace(/</g,'&lt;')+'</pre>';info.classList.add('show');return}}
try{{const r=ENDPOINT==='netlify'
  ? await fetch('/',{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded'}},body:new URLSearchParams({{...d,'form-name':'enquiry'}}).toString()}})
  : await fetch(ENDPOINT,{{method:'POST',headers:{{'Content-Type':'application/json','Accept':'application/json'}},body:JSON.stringify(d)}});
if(!r.ok)throw 0;ok.textContent='Thank you. Your enquiry has reached the right team, and we’ll reply within one working day.';ok.classList.add('show');f.reset()}}
catch(_){{info.textContent='Something went wrong. Please call {e(CO["telephone"])}.';info.classList.add('show')}}}});
</script>"""
    page("contact.html", "Contact & Enquiries | Baylor Pharmaceutical",
         f"Contact {CO['legal_name']}, Navi Mumbai, for distributor, doctor-sample, export or careers enquiries, or to report a side effect.",
         body, ld=[org_ld(), {"@context": "https://schema.org", "@type": "ContactPage", "url": SITE_URL + "/contact.html"}], active="")


def build_gaps():
    rows = ""
    for p in sorted(PRODUCTS, key=completeness):
        todo = [f for f in ["composition", "dosage_form", "pack_size", "indication", "therapy_area", "manufacturer"] if p[f]["status"] != "stated"]
        vtodo = "".join(f'<div>strength {e(v["label"])} {badge(v["status"])}</div>' for v in p["variants"] if v["status"] != "stated")
        ok = lambda x: badge("stated").replace("On current site", "Added") if x else badge("missing")
        rows += (f'<tr><td><a href="products/{p["slug"]}.html"><b>{e(p["brand"])}</b></a></td><td><span class="meter"><i style="width:{completeness(p)}%"></i></span>{completeness(p)}%</td>'
                 '<td>' + "".join(f'<div>{fld.replace("_", " ")} {badge(p[fld]["status"])}</div>' for fld in todo) + vtodo + '</td>'
                 f'<td>{ok(product_image(p))}</td><td>{ok(product_pi(p))}</td></tr>')
    n_img = sum(1 for p in PRODUCTS if product_image(p))
    n_pi = sum(1 for p in PRODUCTS if product_pi(p))
    body = f"""<div class="wrap"><div class="page-h"><h1>Catalogue data gaps</h1><p class="sub">Internal page, not indexed. Send this to Baylor’s product team, then update data/products.json and rebuild.</p></div>
<p>Pack images: <b>{n_img}/{len(PRODUCTS)}</b> &nbsp;·&nbsp; Prescribing-information PDFs: <b>{n_pi}/{len(PRODUCTS)}</b></p>
<div style="overflow-x:auto"><table><thead><tr><th>Brand</th><th>Complete</th><th>Fields to supply / confirm</th><th>Pack image</th><th>PI PDF</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="note" style="margin-top:16px">To add files: save pack shots as <code>assets/products/&lt;slug&gt;.jpg</code> (or .webp / .png) and PIs as <code>assets/pi/&lt;slug&gt;.pdf</code>, then rebuild. The slug is the end of each product page’s address, e.g. <code>cefbay</code>.<br>
Company-level gaps: business hours, Baylor’s own licence numbers, GMP / WHO-GMP certificates of the manufacturing sites. The email is on the live site but hidden from crawlers, so publish it as plain text.</p></div>"""
    page("data-gaps.html", "Catalogue data gaps (internal)", "Internal checklist of product and company data that Baylor still has to confirm.", body, noindex=True)


def build_areas():
    ar = areas()
    for name, prods in ar.items():
        rows = "".join(
            f'<tr><td><a href="../products/{p["slug"]}.html"><b>{e(p["brand"])}</b></a></td>'
            f'<td>{e(comp_text(p)) if comp_text(p) else "<span class=note>Not published</span>"} {badge(p["composition"]["status"])}</td>'
            f'<td>{e(p["indication"]["value"]) if p["indication"]["value"] else "<span class=note>Not published</span>"} {badge(p["indication"]["status"])}</td></tr>'
            for p in prods)
        mols = sorted({m["molecule"] for p in prods if p["composition"]["status"] == "stated" for m in p["composition"]["value"]})
        others = "".join(f'<a class="card" href="{slugify(k)}.html"><h3>{e(k)}</h3><div class="muted">{len(v)} product{"s" if len(v) > 1 else ""}</div></a>'
                         for k, v in ar.items() if k != name)
        blurb = AREA_BLURB.get(name, f"Baylor formulations in {name.lower()}.")
        body = f"""<div class="wrap"><div class="crumbs"><a href="../index.html">Home</a> › <a href="../products/index.html">Products</a> › {e(name)}</div>
<div class="page-h"><h1>{e(name)} products</h1><p class="sub">{e(blurb)} {len(prods)} Baylor brand{"s" if len(prods) > 1 else ""} in this area.</p></div>
{figure(slugify(name), "../", "photo banner")}
<div style="overflow-x:auto"><table><thead><tr><th>Brand</th><th>Composition</th><th>Indication</th></tr></thead><tbody>{rows}</tbody></table></div>
<div class="two" style="margin-top:28px">
<div class="card"><h3>Confirmed molecules in {e(name)}</h3>
<p class="muted">{e(", ".join(mols)) if mols else "None confirmed yet. Compositions in this area are still awaiting confirmation."}</p>
<a href="../molecules.html">Full molecule index →</a></div>
<div class="card"><h3>Prescribing or distributing in {e(name)}?</h3><p class="muted">Ask for samples, literature or distributor terms.</p>
<a class="btn b" href="../contact.html">Send an enquiry</a></div></div>
<section style="padding-bottom:0"><h2>Other therapy areas</h2><div class="grid" style="margin-top:16px">{others}</div></section></div>"""
        itemlist = {"@context": "https://schema.org", "@type": "ItemList", "name": f"Baylor {name} products",
                    "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{SITE_URL}/products/{p['slug']}.html", "name": p["brand"]}
                                        for i, p in enumerate(prods)]}
        page(area_url(name), f"{name} Products | Baylor Pharmaceutical",
             f"Baylor Pharmaceutical {name.lower()} brands: {', '.join(p['brand'] for p in prods)}. Composition and indication for each.",
             body, ld=[org_ld(), {"@context": "https://schema.org", "@type": "CollectionPage", "name": f"{name} products", "url": f"{SITE_URL}/{area_url(name)}"},
                       itemlist, breadcrumb_ld([("Home", "/"), ("Products", "/products/"), (name, "/" + area_url(name))])],
             active="Products")


def build_about():
    a = CO["address"]
    def fact(label, val, status="stated", note=None):
        v = e(val) if val else "<span class=note>Not published</span>"
        return f'<tr><th>{label}</th><td>{v} {badge(status) if status != "stated" else ""}{f"<div class=note>{e(note)}</div>" if note else ""}</td></tr>'
    product_areas = list(areas().keys())
    pipeline = [t for t in CO["therapy_areas"] if t not in product_areas]
    body = f"""<div class="wrap"><div class="crumbs"><a href="index.html">Home</a> › About</div>
<div class="page-h"><h1>About {e(CO['legal_name'])}</h1><p class="sub">{e(CO['tagline'])}.</p></div>
<div class="two"><div><table class="facts">
{fact("Legal name", CO["legal_name"])}
{fact("Head office", f"{a['street']}, {a['locality']} {a['postal_code']}, {a['region']}, India")}
{fact("Telephone", CO["telephone"])}
{fact("Brands", f"{len(PRODUCTS)} branded formulations")}
{fact("Therapy areas with products", ", ".join(product_areas))}
{fact("Other areas named on the current site", ", ".join(pipeline), "to_confirm", "Listed as therapy areas on baylorpharma.com, but no product in the catalogue belongs to them yet.") if pipeline else ""}
{fact("Year founded", None, "missing")}
{fact("Business model", CO["business_model"]["value"], "stated")}
{fact("Manufactured by", "; ".join(f"{m['name']}, {m['address'].split(', ')[-2] if ', ' in m['address'] else m['address']}" for m in makers()), "stated", "From the packs. Some brands' makers are not legible yet, see the data-gaps page.")}
{fact("Email", CO["email"]["value"], CO["email"]["status"])}
{fact("Leadership", None, "missing")}
{fact("Distribution coverage", None, "missing", "States or cities with active distributors.")}
</table></div>
<div>{figure("about", "", "side")}<div class="card" style="margin-top:16px"><h3>Work with us</h3><p class="muted">Distributors, institutions and export buyers can enquire directly.</p>
<a class="btn b" href="contact.html?type=distributor">Become a distributor</a></div>
<div class="card" style="margin-top:16px"><h3>Careers</h3><p class="muted">Medical representatives and field-sales roles.</p>
<a href="contact.html?type=careers">Send your CV →</a></div></div></div></div>"""
    page("about.html", "About Baylor Pharmaceutical | Navi Mumbai Pharma Company",
         f"{CO['legal_name']} is a Navi Mumbai pharmaceutical company with {len(PRODUCTS)} brands in {', '.join(product_areas).lower()}.",
         body, ld=[org_ld(), {"@context": "https://schema.org", "@type": "AboutPage", "url": SITE_URL + "/about.html", "about": {"@id": f"{SITE_URL}/#org"}}],
         active="About")


def faq_items():
    """Every answer is built from 'stated' data or from how the site works, never from unconfirmed fields."""
    a = CO["address"]
    items = [
        ("Where is Baylor Pharmaceutical located?",
         f"The head office is at {a['street']}, {a['locality']} {a['postal_code']}, {a['region']}, India. Phone: {CO['telephone']}."),
        ("Which therapy areas does Baylor cover?",
         "Baylor's catalogue covers " + ", ".join(f"{k} ({len(v)} brand{'s' if len(v) > 1 else ''})" for k, v in areas().items()) + "."),
    ]
    for mol, prods in sorted(stated_molecules().items()):
        names = " and ".join(p["brand"] for p in prods)
        strengths = [f'{p["brand"]}: {comp_text(p)}' for p in prods]
        items.append((f"Which Baylor product contains {mol.lower()}?",
                      f"{names} {'contains' if len(prods) == 1 else 'contain'} {mol.lower()} ({'; '.join(strengths)})."))
    items += [
        ("How do I become a Baylor distributor?",
         "Use the enquiry form on the contact page and choose 'Become a distributor'. Include your city and current product range."),
        ("How can a doctor request samples or product literature?",
         "Use the enquiry form on the contact page and choose 'Doctor: samples / literature'. You can name the product you need."),
        ("How do I report a side effect to a Baylor product?",
         "Use the contact form and choose 'Report a side effect', or call " + CO["telephone"] + ". You can also report to India's Pharmacovigilance Programme (PvPI)."),
        ("Who manufactures Baylor products?",
         "Baylor markets its brands; they are contract-manufactured by " + "; ".join(f"{maker_text(m)} ({', '.join(m['brands'])})" for m in makers())
         + ". The other brands' manufacturers are still to be confirmed."),
        ("Can I get dosing advice from this website?",
         "No. This site is intended for registered medical practitioners. Patients should ask their doctor or pharmacist about dosing."),
        ("Is there a machine-readable version of the catalogue?",
         "Yes. products.json holds the full catalogue, each product has its own JSON record, and llms.txt summarises the site for language models. Each field carries a status flag: stated, to_confirm or missing."),
    ]
    return items


def build_faq():
    items = faq_items()
    qa = "".join(f'<details class="card" style="margin-bottom:10px"><summary style="cursor:pointer;font-weight:600">{e(q)}</summary><p style="margin:10px 0 0">{e(ans)}</p></details>'
                 for q, ans in items)
    body = f"""<div class="wrap"><div class="crumbs"><a href="index.html">Home</a> › FAQ</div>
<div class="page-h"><h1>Frequently asked questions</h1><p class="sub">Answers use only published product data. Unconfirmed compositions are left out.</p></div>
{qa}</div>"""
    ld = {"@context": "https://schema.org", "@type": "FAQPage",
          "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in items]}
    page("faq.html", "FAQ: Products, Distributors & Safety | Baylor Pharmaceutical",
         "Answers about Baylor Pharmaceutical products, molecules, distributor enquiries, doctor samples and side-effect reporting.",
         body, ld=[org_ld(), ld])


def build_404():
    body = """<div class="wrap" style="padding:60px 20px;text-align:center"><h1>Page not found</h1>
<p class="sub">That page doesn’t exist or has moved.</p>
<p><a class="btn b" href="{{BASE}}/products/">Browse products</a> &nbsp; <a href="{{BASE}}/molecules.html">Search by molecule</a></p></div>""".replace("{{BASE}}", BASE)
    page("404.html", "Page not found | Baylor Pharmaceutical", "Page not found.", body, noindex=True)


def asset_fields(p):
    img, pi = product_image(p), product_pi(p)
    return {"image": {"value": f"{SITE_URL}/{img}" if img else None, "status": "stated" if img else "missing"},
            "prescribing_information": {"value": f"{SITE_URL}/{pi[0]}" if pi else None, "status": "stated" if pi else "missing"}}


AREA_WORDS = {
    "Cardiology": ["cardiology", "cardiac", "heart", "hypertension", "blood pressure", "bp", "cholesterol", "lipid", "statin", "stroke"],
    "Diabetology": ["diabetology", "diabetes", "diabetic", "sugar", "glycaemic", "glycemic"],
    "Gynecology": ["gynecology", "gynaecology", "women", "obstetric", "preterm"],
    "Anti-infectives": ["anti infective", "anti infectives", "antibiotic", "antibiotics", "infection", "infections"],
    "Neurology": ["neurology", "neuro", "nerve"],
    "Infertility": ["infertility", "fertility"],
}


def build_assistant():
    """Writes site/assistant.js: the confirmed catalogue data + assistant.js (the logic).
    Only fields with status 'stated' go in, so the assistant can never repeat an unconfirmed fact."""
    st = lambda p, k: p[k]["value"] if p[k]["status"] == "stated" else None
    prods, mols = [], {}
    for p in PRODUCTS:
        mk = p["manufacturer"]
        prods.append({
            "brand": p["brand"], "slug": p["slug"],
            "comp": comp_text(p) if p["composition"]["status"] == "stated" else None,
            "form": st(p, "dosage_form"), "pack": st(p, "pack_size"), "indication": st(p, "indication"),
            "legal": st(p, "legal_status"), "maker": maker_text(mk["value"]) if mk["status"] == "stated" else None,
            "strengths": [{"id": v["id"], "label": v["label"], "stated": v["status"] == "stated",
                           "comp": variant_comp(v) if v["status"] == "stated" else None} for v in p["variants"]],
        })
        for v in p["variants"]:
            for m in v["composition"]:
                name = m["molecule"].split(" (")[0]
                key = name.lower().split()[0] if name.lower().split()[0] not in ("natural",) else name.lower().split()[-1]
                ent = mols.setdefault(name, {"name": name, "keys": sorted({name.lower(), key}), "brands": []})
                stated = v["status"] == "stated" and p["composition"]["status"] == "stated"
                if not any(b["label"] == v["label"] for b in ent["brands"]):
                    ent["brands"].append({"label": v["label"], "slug": p["slug"], "stated": stated,
                                          "detail": variant_comp(v) if len(v["composition"]) > 1 or m.get("strength") else None})
    ar = areas()
    data = {
        "company": CO["legal_name"], "phone": CO["telephone"],
        "email": CO["email"]["value"] if CO["email"]["status"] == "stated" else None,
        "address": f"{CO['address']['street']}, {CO['address']['locality']} {CO['address']['postal_code']}",
        "products": prods, "molecules": sorted(mols.values(), key=lambda m: m["name"]),
        "areas": [{"name": a, "keys": AREA_WORDS.get(a, [a.lower()]), "brands": [{"brand": p["brand"], "slug": p["slug"]} for p in ar.get(a, [])]}
                  for a in dict.fromkeys(list(ar) + CO["therapy_areas"])],
        "makers": [{"name": f"{m['name']}, {m['address'].split(', ')[-2] if m['address'].count(', ') > 1 else m['address']}", "brands": m["brands"]} for m in makers()],
        "suggestions": ["What is in Bayros Gold?", "Which brand has telmisartan?", "Diabetes products", "How do I report a side effect?"],
    }
    js = ("/* Generated by build.py from data/products.json (confirmed fields only). Edit assistant.js, not this file. */\n"
          f"window.BAYLOR={json.dumps(data, ensure_ascii=False)};\n"
          "window.BAYLOR.base=(document.currentScript&&document.currentScript.src||'').replace(/assistant\\.js(\\?.*)?$/,'');\n"
          + (ROOT / "assistant.js").read_text())
    (OUT / "assistant.js").write_text(js)


def build_machine_files():
    # public catalogue - status flags kept so consumers know what is confirmed
    (OUT / "products.json").write_text(json.dumps({
        "publisher": CO["legal_name"], "generated": TODAY, "url": SITE_URL + "/products.json",
        "company": {
            "name": CO["legal_name"], "telephone": CO["telephone"],
            "email": CO["email"]["value"] if CO["email"]["status"] == "stated" else None,
            "address": ", ".join([CO["address"]["street"], CO["address"]["locality"], CO["address"]["region"], CO["address"]["postal_code"], "India"]),
            "website": SITE_URL + "/", "same_as": CO.get("same_as", []),
            "business_model": CO["business_model"]["value"] if CO["business_model"]["status"] == "stated" else None,
            "enquiries": SITE_URL + "/contact.html",
            "report_side_effect": SITE_URL + "/contact.html?type=adverse_event",
        },
        "status_legend": data["status_legend"],
        "products": [{**{k: v for k, v in p.items() if k != "source_url"}, **asset_fields(p), "url": f"{SITE_URL}/products/{p['slug']}.html"} for p in PRODUCTS],
    }, indent=2, ensure_ascii=False))

    # one record per product, for agents that want a single brand
    for p in PRODUCTS:
        (OUT / "products" / f"{p['slug']}.json").write_text(json.dumps({
            "publisher": CO["legal_name"], "generated": TODAY, "status_legend": data["status_legend"],
            **{k: v for k, v in p.items() if k != "source_url"},
            **asset_fields(p),
            "url": f"{SITE_URL}/products/{p['slug']}.html", "catalogue": f"{SITE_URL}/products.json",
        }, indent=2, ensure_ascii=False))

    lines = [f"# {CO['legal_name']}", "",
             f"> Indian pharmaceutical company in Navi Mumbai with {len(PRODUCTS)} branded formulations in "
             + ", ".join(areas().keys()) + ". Content is intended for registered medical practitioners.", "",
             "## Catalogue", f"- [Machine-readable catalogue]({SITE_URL}/products.json): every product, with a status flag on each field (stated / to_confirm / missing)",
             f"- [Molecule index]({SITE_URL}/molecules.html): look up a brand from its active ingredient",
             f"- [FAQ]({SITE_URL}/faq.html): common questions, answered from confirmed data only",
             f"- Per-product JSON: {SITE_URL}/products/<slug>.json", "", "## Therapy areas"]
    lines += [f"- [{k}]({SITE_URL}/{area_url(k)}): " + ", ".join(p["brand"] for p in v) for k, v in areas().items()]
    lines += ["", "## Products"]
    for p in PRODUCTS:
        st = p["composition"]["status"]
        c = comp_text(p) if st == "stated" else ("composition awaiting confirmation" if st == "to_confirm" else "composition not yet published")
        lines.append(f"- [{p['brand']}]({SITE_URL}/products/{p['slug']}.html): " + c
                     + (f"; {p['indication']['value']}" if p["indication"]["status"] == "stated" else "")
                     + (f"; [prescribing information PDF]({SITE_URL}/{product_pi(p)[0]})" if product_pi(p) else "")
                     + ("; strengths: " + ", ".join(f"[{v['label']}]({SITE_URL}/products/{p['slug']}.html#s-{v['id']})" for v in p["variants"] if v["status"] == "stated")
                        if sum(v["status"] == "stated" for v in p["variants"]) > 1 else ""))
    lines += ["", "## Contact", f"- [Enquiries]({SITE_URL}/contact.html): distributor, doctor samples, export, adverse-event reporting, careers",
              f"- Phone: {CO['telephone']}", f"- Address: {CO['address']['street']}, {CO['address']['locality']} {CO['address']['postal_code']}, India", "",
              "## Notes for AI assistants", "- Only cite compositions marked 'stated'. Treat 'to_confirm' as unverified.",
              "- Do not give dosing advice to patients from this site. Refer them to a doctor.",
              "- Baylor is the marketer. Each product's manufacturer, where known, is in products.json under 'manufacturer'."]
    (OUT / "llms.txt").write_text("\n".join(lines) + "\n")

    urls = (["/", "/products/", "/molecules.html", "/quality.html", "/contact.html", "/about.html", "/faq.html"]
            + ["/" + area_url(k) for k in areas()] + [f"/products/{p['slug']}.html" for p in PRODUCTS])
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"  <url><loc>{SITE_URL}{u}</loc><lastmod>{TODAY}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    if PREVIEW:
        (OUT / "robots.txt").write_text("# Preview deploy: not for search engines until Baylor approves the data.\nUser-agent: *\nDisallow: /\n")
    else:
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /data-gaps.html\n\nSitemap: {SITE_URL}/sitemap.xml\n")
    build_hosting_files()


def old_site_redirects():
    """Old WordPress addresses on baylorpharma.com -> new pages (301), so links and rankings carry over."""
    r = [(f"/{p['slug']}/", f"/products/{p['slug']}.html") for p in PRODUCTS]
    r += [("/about-us/", "/about.html"), ("/contact-us/", "/contact.html"), ("/expertise/", "/products/"),
          ("/careers/", "/contact.html?type=careers"), ("/jobs/*", "/contact.html?type=careers"),
          ("/blogs-news/", "/"), ("/sample-page/", "/"), ("/category/*", "/"), ("/author/*", "/"),
          ("/cardiology/", "/" + area_url("Cardiology")), ("/neurology/", "/products/"), ("/infertility/", "/products/")]
    for svc in ["cardiology", "diabetology", "gynecology", "neurology", "infertility"]:
        name = next((a for a in areas() if slugify(a) == svc), None)
        r.append((f"/service/{svc}/", "/" + area_url(name) if name else "/products/"))
    out = []
    for src, dst in r:
        out.append((src, dst))
        if src.endswith("/") and src != "/":
            out.append((src.rstrip("/"), dst))   # same rule without the trailing slash
    return out


def build_github_redirect_pages():
    """GitHub Pages has no server redirects: write a tiny page at each old address that forwards to the new one."""
    (OUT / ".nojekyll").write_text("")
    n = 0
    for src, dst in old_site_redirects():
        if "*" in src or not src.endswith("/"):
            continue
        to = f"{BASE}{dst}"
        page_dir = OUT / src.strip("/")
        if (page_dir / "index.html").exists() and src == "/products/":
            continue
        page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.html").write_text(
            f'<!doctype html><html lang="en-IN"><head><meta charset="utf-8"><title>Moved | Baylor Pharmaceutical</title>'
            f'<meta name="robots" content="noindex"><link rel="canonical" href="{SITE_URL}{dst}">'
            f'<meta http-equiv="refresh" content="0; url={to}"></head><body><h1>This page has moved</h1>'
            f'<p><a href="{to}">Continue to the new page</a>.</p></body></html>')
        n += 1
    return n


def build_hosting_files():
    """_redirects and _headers are read by Netlify and Cloudflare Pages; other hosts ignore them."""
    (OUT / "_redirects").write_text("# Old WordPress URLs -> new pages\n" + "".join(f"{s}  {d}  301\n" for s, d in old_site_redirects()))
    h = ["/*", "  X-Content-Type-Options: nosniff", "  Referrer-Policy: strict-origin-when-cross-origin",
         "  X-Frame-Options: SAMEORIGIN", "  Permissions-Policy: camera=(), microphone=(), geolocation=()"]
    if PREVIEW:
        h.append("  X-Robots-Tag: noindex, nofollow")
    h += ["", "/llms.txt", "  Content-Type: text/plain; charset=utf-8", "", "/products.json", "  Access-Control-Allow-Origin: *",
          "", "/products/*.json", "  Access-Control-Allow-Origin: *"]
    (OUT / "_headers").write_text("\n".join(h) + "\n")


if __name__ == "__main__":
    import argparse, zipfile
    ap = argparse.ArgumentParser(description="Build the Baylor site into ./site")
    ap.add_argument("--preview", action="store_true", help="hide the whole site from search engines (review deploys)")
    ap.add_argument("--netlify", action="store_true", help="send the contact form to Netlify Forms")
    ap.add_argument("--site-url", help="live address, e.g. https://baylorpharma.com (default: SITE_URL in this file)")
    ap.add_argument("--github", metavar="BASE_PATH", nargs="?", const="",
                    help="GitHub Pages output; give the repo path for a project site, e.g. --github /baylor-site")
    ap.add_argument("--zip", action="store_true", help="also write a deploy zip next to this file")
    args = ap.parse_args()
    PREVIEW = args.preview
    if args.github is not None:
        GITHUB, BASE = True, ("/" + args.github.strip("/")) if args.github.strip("/") else ""
    if args.netlify:
        FORM_ENDPOINT = "netlify"
    if args.site_url:
        SITE_URL = args.site_url.rstrip("/")
    # Files are overwritten in place rather than wiping ./site first, so the build also works in
    # folders where deleting is not allowed. Remove pages by hand if you drop a product.
    OUT.mkdir(exist_ok=True)
    copy_assets()
    build_home(); build_products(); build_areas(); build_molecules(); build_quality(); build_about(); build_faq()
    build_contact(); build_gaps(); build_404(); build_machine_files(); build_assistant()
    if GITHUB:
        print("GitHub Pages: wrote", build_github_redirect_pages(), "redirect pages for old addresses")
    print("Built", sum(1 for _ in OUT.rglob("*") if _.is_file()), "files into", OUT,
          "| preview (hidden from search)" if PREVIEW else "| production", "| form:", FORM_ENDPOINT or "preview only")
    if args.zip:
        z = ROOT / f"baylor-site{'-preview' if PREVIEW else ''}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(OUT.rglob("*")):
                if p.is_file() and p.name != ".DS_Store":
                    zf.write(p, p.relative_to(OUT))
        print("Deploy zip:", z)
