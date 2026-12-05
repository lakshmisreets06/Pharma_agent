#!/usr/bin/env python3
"""Checks the built site before it goes live.  Run after build.py:  python3 check.py

Errors (exit code 1):
  - an internal link points at a file that does not exist
  - a page has no <title>, or not exactly one <h1>
  - a JSON-LD block does not parse
  - a Drug JSON-LD block publishes a field that is not marked 'stated' in data/products.json
Warnings: titles over 70 characters, descriptions outside 50-160 characters.
"""
import json, re, sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).parent
SITE = ROOT / "site"
DATA = json.loads((ROOT / "data" / "products.json").read_text())
BY_NAME = {p["brand"]: p for p in DATA["products"]}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.h1, self.title, self.desc, self.ld = [], 0, "", None, []
        self._in_title = self._in_ld = False
        self._buf = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag == "link" and a.get("href") and a.get("rel") != "canonical":
            self.links.append(a["href"])
        if tag == "img" and a.get("src"):
            self.links.append(a["src"])
        if tag == "h1":
            self.h1 += 1
        if tag == "title":
            self._in_title = True
        if tag == "meta" and a.get("name") == "description":
            self.desc = a.get("content", "")
        if tag == "script" and a.get("type") == "application/ld+json":
            self._in_ld, self._buf = True, ""

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script" and self._in_ld:
            self.ld.append(self._buf)
            self._in_ld = False

    def handle_data(self, d):
        if self._in_title:
            self.title += d
        if self._in_ld:
            self._buf += d


errors, warnings = [], []
pages = sorted(SITE.rglob("*.html"))
for f in pages:
    rel = f.relative_to(SITE)
    p = Page()
    p.feed(f.read_text())

    if not p.title.strip():
        errors.append(f"{rel}: no <title>")
    elif len(p.title) > 70:
        warnings.append(f"{rel}: title is {len(p.title)} characters")
    if p.h1 != 1:
        errors.append(f"{rel}: {p.h1} <h1> tags (expected 1)")
    if p.desc is not None and not 50 <= len(p.desc) <= 160 and rel.name != "404.html":
        warnings.append(f"{rel}: description is {len(p.desc)} characters")

    for href in p.links:
        if re.match(r"^(https?:|mailto:|tel:|#|/)", href):
            continue  # external, anchors and root-absolute links (404 page) are skipped
        target = (f.parent / href.split("#")[0].split("?")[0]).resolve()
        if target.is_dir():
            target = target / "index.html"
        if not target.exists():
            errors.append(f"{rel}: broken link -> {href}")

    for raw in p.ld:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as ex:
            errors.append(f"{rel}: JSON-LD does not parse ({ex})")
            continue
        if obj.get("@type") == "Drug":
            prod = BY_NAME.get(obj.get("name"))
            if not prod:
                errors.append(f"{rel}: Drug JSON-LD for unknown brand {obj.get('name')!r}")
                continue
            for key, field in [("activeIngredient", "composition"), ("drugUnit", "composition"), ("dosageForm", "dosage_form"),
                               ("indication", "indication"), ("relevantSpecialty", "therapy_area"),
                               ("manufacturer", "manufacturer"), ("legalStatus", "legal_status")]:
                if key in obj and prod[field]["status"] != "stated":
                    errors.append(f"{rel}: JSON-LD publishes {key} but {field} is '{prod[field]['status']}'")
            ok_strengths = {v["label"] for v in prod.get("variants", []) if v["status"] == "stated"}
            for st in obj.get("availableStrength", []) if isinstance(obj.get("availableStrength"), list) else []:
                if st.get("name") not in ok_strengths:
                    errors.append(f"{rel}: JSON-LD publishes strength {st.get('name')!r}, which is not confirmed")

red = SITE / "_redirects"
if red.exists():
    for line in red.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        src, dst, *_ = line.split()
        target = SITE / dst.split("?")[0].lstrip("/")
        if target.is_dir():
            target = target / "index.html"
        if not target.exists():
            errors.append(f"_redirects: {src} -> {dst} points at a missing page")

for name in ["products.json", "llms.txt", "sitemap.xml", "robots.txt"]:
    if not (SITE / name).exists():
        errors.append(f"missing {name}")

print(f"Checked {len(pages)} pages.")
for w in warnings:
    print("  warn ", w)
for x in errors:
    print("  ERROR", x)
print("OK, no errors." if not errors else f"{len(errors)} error(s).")
sys.exit(1 if errors else 0)
