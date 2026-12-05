"""Tests run against the built site/products.json (python3 build.py first)."""
import os
from pathlib import Path

import pytest

CATALOGUE = Path(__file__).resolve().parents[2] / "site" / "products.json"
os.environ["BAYLOR_CATALOG_FILE"] = str(CATALOGUE)

from baylor_mcp import catalog  # noqa: E402

pytestmark = pytest.mark.skipif(not CATALOGUE.exists(), reason="run build.py first")


def setup_module():
    catalog.load(force=True)


def test_ten_brands_listed():
    assert len(catalog.search()) == 10


def test_molecule_lookup_finds_both_telmisartan_brands():
    brands = {r["brand"] for r in catalog.find_by_molecule("telmisartan")}
    assert brands == {"Cilnilor T", "Telmibay"}


def test_molecule_with_strength():
    rows = catalog.find_by_molecule("rosuvastatin", "10 mg")
    assert {r["strength"] for r in rows} == {"Bayros 10", "Bayros Gold 10"}


def test_unconfirmed_strength_hidden_by_default():
    assert "Cilnilor 20" not in {r["strength"] for r in catalog.find_by_molecule("cilnidipine")}
    rows = catalog.find_by_molecule("cilnidipine", confirmed_only=False)
    c20 = [r for r in rows if r["strength"] == "Cilnilor 20"]
    assert c20 and c20[0]["status"] == "to_confirm"


def test_longest_brand_wins():
    assert catalog.find_brand("bayros gold 10")["brand"] == "Bayros Gold"
    assert catalog.find_brand("Bayros")["brand"] == "Bayros"
    assert catalog.find_brand("cilnilor-t")["brand"] == "Cilnilor T"
    assert catalog.find_brand("aspirin tablets") is None


def test_detail_never_leaks_unconfirmed_values():
    d = catalog.detail(catalog.find_brand("Bayros Gold"))
    assert d["composition"].startswith("Rosuvastatin 10 mg")
    assert d["manufacturer"] is None              # to_confirm on the site
    assert d["indication"] is None                # to_confirm on the site
    assert "manufacturer" in d["not_confirmed"]
    assert all("status" not in s for s in d["strengths"])
    full = catalog.detail(catalog.find_brand("Bayros Gold"), confirmed_only=False)
    assert full["manufacturer"]["status"] == "to_confirm"


def test_therapy_area_always_carries_status():
    d = catalog.detail(catalog.find_brand("Cefbay"))
    assert d["therapy_area"]["status"] == "to_confirm"


def test_search_by_area_synonym():
    assert {r["brand"] for r in catalog.search(therapy_area="diabetes")} == {"Vildalor-M", "Vildalor 50"}
    assert {r["brand"] for r in catalog.search("hypertension")} >= {"Telmibay", "Cilnilor T"}


def test_company_info():
    c = catalog.company()
    assert c["telephone"] and "PvPI" in c["side_effect_reporting"]
    assert any(m["name"].startswith("Malik") for m in c["manufacturers"])


def test_unreachable_catalogue_gives_readable_error(monkeypatch):
    from baylor_mcp import server
    monkeypatch.delenv("BAYLOR_CATALOG_FILE", raising=False)
    monkeypatch.setenv("BAYLOR_CATALOG_URL", "https://does-not-exist.invalid/products.json")
    catalog._cache.update(at=0.0, data=None)
    out = server.find_by_molecule("telmisartan")
    assert "error" in out and "hint" in out
    catalog._cache.update(at=0.0, data=None)
