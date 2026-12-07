"""Phase 2 validation and API tests for the 118-element Periodic Table."""

import pytest
from fastapi.testclient import TestClient

from app.data.elements_data import VALIDATED_ELEMENTS, validate_elements_dataset
from app.main import app


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_dataset_contains_all_118_validated_elements():
    """All 118 chemical elements pass schema, uniqueness, and 18-column grid checks."""
    validated = validate_elements_dataset()
    assert len(validated) == 118
    assert validated[0].symbol == "H"
    assert validated[-1].symbol == "Og"
    assert validated[78].name == "Gold"
    assert validated[78].atomic_number == 79


def test_elements_endpoint_returns_118_records(client):
    """GET /api/elements returns all 118 elements by default."""
    response = client.get("/api/elements")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 118
    assert data["filtered_count"] == 118
    assert len(data["elements"]) == 118


def test_elements_search_by_name_symbol_and_number(client):
    """Search supports element names, chemical symbols, and atomic numbers."""
    by_name = client.get("/api/elements", params={"search": "Carbon"}).json()
    assert any(el["symbol"] == "C" and el["atomic_number"] == 6 for el in by_name["elements"])

    by_symbol = client.get("/api/elements", params={"search": "Fe"}).json()
    assert any(el["name"] == "Iron" and el["atomic_number"] == 26 for el in by_symbol["elements"])

    by_number = client.get("/api/elements", params={"search": "79"}).json()
    assert [el["symbol"] for el in by_number["elements"]] == ["Au"]


def test_elements_filters_category_group_period_state(client):
    """Category, group, period, and physical state filters return accurate subsets."""
    liquids = client.get("/api/elements", params={"state": "Liquid"}).json()
    assert {el["symbol"] for el in liquids["elements"]} == {"Br", "Hg"}

    period_1 = client.get("/api/elements", params={"period": 1}).json()
    assert [el["symbol"] for el in period_1["elements"]] == ["H", "He"]

    group_1 = client.get("/api/elements", params={"group": "1"}).json()
    assert [el["symbol"] for el in group_1["elements"]] == ["H", "Li", "Na", "K", "Rb", "Cs", "Fr"]

    f_block = client.get("/api/elements", params={"group": "f-block"}).json()
    assert f_block["filtered_count"] == 30

    noble_gases = client.get("/api/elements", params={"category": "noble-gas"}).json()
    assert [el["symbol"] for el in noble_gases["elements"]] == ["He", "Ne", "Ar", "Kr", "Xe", "Rn"]


def test_element_detail_by_number_and_symbol(client):
    """Detail endpoints fetch exact element records and return 404 for invalid IDs."""
    cu = client.get("/api/elements/29")
    assert cu.status_code == 200
    assert cu.json()["name"] == "Copper"
    assert cu.json()["electron_configuration"] == "[Ar] 3d10 4s1"

    ag = client.get("/api/elements/symbol/ag")
    assert ag.status_code == 200
    assert ag.json()["atomic_number"] == 47

    missing = client.get("/api/elements/999")
    assert missing.status_code == 404

    # Verify Og (118) has honest null electronegativity & Unknown bulk state
    og = client.get("/api/elements/118").json()
    assert og["electronegativity"] is None
    assert og["physical_state"] == "Unknown"
    assert len(VALIDATED_ELEMENTS) == 118
