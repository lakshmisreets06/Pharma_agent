"""Read-only access to Baylor's product catalogue (products.json).

Every field in the catalogue carries a status:
  stated      printed on Baylor's current site: confirmed
  to_confirm  hinted at, Baylor has not confirmed it
  missing     not published anywhere
By default the lookups return confirmed facts only; pass confirmed_only=False to see the rest,
always with its status, so an assistant can never present an unconfirmed fact as fact.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_URL = "https://lakshmisreets06.github.io/Pharma_agent/products.json"
CACHE_SECONDS = 600

FIELDS = ["therapy_area", "composition", "dosage_form", "pack_size", "indication", "manufacturer", "legal_status"]

AREA_WORDS = {
    "cardiology": ["cardiology", "cardiac", "heart", "hypertension", "blood pressure", "cholesterol", "lipid", "statin", "stroke"],
    "diabetology": ["diabetology", "diabetes", "diabetic", "sugar", "glycaemic", "glycemic"],
    "gynecology": ["gynecology", "gynaecology", "women", "obstetric", "preterm"],
    "anti-infectives": ["anti-infective", "anti-infectives", "antibiotic", "antibiotics", "infection"],
}

_cache: dict[str, Any] = {"at": 0.0, "data": None, "source": None}


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.+ ]+", " ", (s or "").lower())).strip()


def _ssl_context():
    """Trust the operating system's certificates where possible (truststore), else certifi's bundle.
    Python builds installed by uv on macOS do not see the system keychain, so a plain urlopen fails."""
    import ssl
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        pass
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def load(force: bool = False) -> dict:
    """Load the catalogue from BAYLOR_CATALOG_FILE, else BAYLOR_CATALOG_URL (default: the live site)."""
    if not force and _cache["data"] and time.time() - _cache["at"] < CACHE_SECONDS:
        return _cache["data"]
    path = os.environ.get("BAYLOR_CATALOG_FILE")
    if path:
        data, source = json.loads(Path(path).read_text(encoding="utf-8")), path
    else:
        url = os.environ.get("BAYLOR_CATALOG_URL", DEFAULT_URL)
        req = urllib.request.Request(url, headers={"User-Agent": "baylor-catalog-mcp"})
        with urllib.request.urlopen(req, timeout=15, context=_ssl_context()) as r:
            data, source = json.loads(r.read().decode("utf-8")), url
    _cache.update(at=time.time(), data=data, source=source)
    return data


def source() -> str | None:
    return _cache["source"]


# ---------------------------------------------------------------- formatting
def _comp(items: list[dict]) -> str | None:
    parts = [f'{m["molecule"]} {m["strength"]}' if m.get("strength") else m["molecule"] for m in items or []]
    return " + ".join(parts) or None


def _field(p: dict, key: str, confirmed_only: bool) -> Any:
    f = p.get(key) or {}
    st = f.get("status")
    if st == "stated":
        v = f.get("value")
        if key == "composition":
            return _comp(v)
        if key == "manufacturer" and isinstance(v, dict):
            return {k: v.get(k) for k in ("name", "parent", "address", "licence") if v.get(k)}
        return v
    if confirmed_only or st == "missing":
        return None
    v = f.get("value")
    if key == "composition":
        v = _comp(v)
    return {"value": v, "status": st, "note": f.get("note")} if v else None


def _strengths(p: dict, confirmed_only: bool) -> list[dict]:
    out = []
    for v in p.get("variants", []):
        ok = v.get("status") == "stated"
        if confirmed_only and not ok:
            continue
        item = {"label": v["label"], "composition": _comp(v.get("composition")), "pack": v.get("pack"),
                "url": f'{p.get("url", "")}#s-{v["id"]}'}
        if v.get("colour"):
            item["colourant"] = v["colour"]
        if not ok:
            item["status"] = v.get("status")
            item["source"] = v.get("source")
        out.append(item)
    return out


def summary(p: dict, confirmed_only: bool = True) -> dict:
    return {
        "brand": p["brand"],
        "therapy_area": _field(p, "therapy_area", False),   # Baylor's own grouping, shown with its status
        "composition": _field(p, "composition", confirmed_only),
        "dosage_form": _field(p, "dosage_form", confirmed_only),
        "strengths": [s["label"] for s in _strengths(p, confirmed_only)],
        "url": p.get("url"),
    }


def detail(p: dict, confirmed_only: bool = True) -> dict:
    d = {"brand": p["brand"], "slug": p["slug"], "url": p.get("url")}
    for k in FIELDS:
        d[k] = _field(p, k, False if k == "therapy_area" else confirmed_only)   # area: shown with its status
    d["marketed_by"] = "Baylor Pharmaceutical Pvt Ltd"
    d["strengths"] = _strengths(p, confirmed_only)
    pi = p.get("prescribing_information") or {}
    d["prescribing_information"] = pi.get("value") if pi.get("status") == "stated" else None
    img = p.get("image") or {}
    d["pack_image"] = img.get("value") if img.get("status") == "stated" else None
    unconfirmed = [k for k in FIELDS if (p.get(k) or {}).get("status") != "stated"]
    unconfirmed += [f'strength {v["label"]}' for v in p.get("variants", []) if v.get("status") != "stated"]
    d["not_confirmed"] = unconfirmed
    return d


# ---------------------------------------------------------------- lookups
def products() -> list[dict]:
    return load()["products"]


def find_brand(name: str) -> dict | None:
    q = _norm(name).replace("-", " ")
    best = None
    for p in products():
        b = _norm(p["brand"]).replace("-", " ")
        if q in (b, _norm(p["slug"]).replace("-", " "), b.replace(" ", "")):
            return p
        if b in q and (best is None or len(b) > len(_norm(best["brand"]))):
            best = p   # "bayros gold 10" -> Bayros Gold, not Bayros
    return best


def _molecules(p: dict, include_unconfirmed: bool) -> list[tuple[str, dict, bool]]:
    rows = []
    for v in p.get("variants", []):
        ok = v.get("status") == "stated" and (p.get("composition") or {}).get("status") == "stated"
        if not ok and not include_unconfirmed:
            continue
        for m in v.get("composition", []):
            rows.append((m["molecule"], v, ok))
    return rows


def find_by_molecule(molecule: str, strength: str | None = None, confirmed_only: bool = True) -> list[dict]:
    q = _norm(molecule)
    st = _norm(strength) if strength else None
    out = []
    for p in products():
        for mol, v, ok in _molecules(p, not confirmed_only):
            if q not in _norm(mol):
                continue
            mstr = next((m.get("strength") for m in v["composition"] if m["molecule"] == mol), None)
            if st and (not mstr or st.replace(" ", "") not in _norm(mstr).replace(" ", "")):
                continue
            row = {"brand": p["brand"], "strength": v["label"], "molecule": mol, "molecule_strength": mstr,
                   "full_composition": _comp(v["composition"]), "pack": v.get("pack"),
                   "url": f'{p.get("url", "")}#s-{v["id"]}'}
            if not ok:
                row["status"] = v.get("status")
            if row not in out:
                out.append(row)
    return out


def therapy_areas() -> list[dict]:
    areas: dict[str, list[str]] = {}
    for p in products():
        a = (p.get("therapy_area") or {}).get("value") or "Unassigned"
        areas.setdefault(a.split(" /")[0], []).append(p["brand"])
    return [{"therapy_area": a, "brands": b,
             "status": "Baylor's own grouping; not stated per product on its current site"} for a, b in areas.items()]


def search(query: str = "", therapy_area: str | None = None, confirmed_only: bool = True) -> list[dict]:
    q = _norm(query)
    area = _norm(therapy_area) if therapy_area else None
    if area:   # accept "diabetes", "heart" etc.
        for name, words in AREA_WORDS.items():
            if area in words:
                area = name
    out = []
    for p in products():
        pa = _norm((p.get("therapy_area") or {}).get("value"))
        if area and area not in pa:
            continue
        hay = " ".join([_norm(p["brand"]), _norm(p["slug"]), pa,
                        *(_norm(m) for m, _, _ in _molecules(p, not confirmed_only)),
                        *(_norm(v["label"]) for v in p.get("variants", [])),
                        _norm((p.get("indication") or {}).get("value")) if (p.get("indication") or {}).get("status") == "stated" else ""])
        for name, words in AREA_WORDS.items():
            if name in pa:
                hay += " " + " ".join(words)
        if not q or all(t in hay for t in q.split()):
            out.append(summary(p, confirmed_only))
    return out


def company() -> dict:
    data = load()
    makers: dict[str, dict] = {}
    for p in products():
        m = p.get("manufacturer") or {}
        if m.get("status") == "stated" and m.get("value"):
            v = m["value"]
            key = f'{v["name"]}|{v["address"]}'
            makers.setdefault(key, {"name": v["name"], "address": v["address"], "licence": v.get("licence"), "brands": []})["brands"].append(p["brand"])
    c = dict(data.get("company") or {"name": data.get("publisher")})
    c["manufacturers"] = list(makers.values())
    c["catalogue_generated"] = data.get("generated")
    c["side_effect_reporting"] = ("Report suspected side effects to Baylor via " + (c.get("report_side_effect") or "its contact page")
                                  + ", or to India's Pharmacovigilance Programme (PvPI).")
    return c
