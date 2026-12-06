"""Law-area matching (Wave 2): law_area_for over law_areas.json data.

The folder list is data at the repo root — never hardcoded wording in
anv/ or web/ (tests/base/test_no_topic_wording.py).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anv.organiser.areas import law_area_for, reset_cache

ROOT = Path(__file__).resolve().parent.parent.parent


@pytest.fixture(autouse=True)
def _fresh_cache():
    reset_cache()
    yield
    reset_cache()


def test_law_areas_json_shape():
    """The data file is a list of {folder, match} entries with sensible
    folder names — a fixture contract, not topic wording in code."""
    data = json.loads((ROOT / "law_areas.json").read_text(encoding="utf-8"))
    assert isinstance(data, list) and len(data) >= 12
    for entry in data:
        assert set(entry) == {"folder", "match"}
        assert entry["folder"].strip() and "/" not in entry["folder"]
        assert entry["match"] and all(
            isinstance(k, str) and k.strip() for k in entry["match"])


def test_root_match_by_keyword():
    assert law_area_for("Bail") == "Criminal Law & Procedure"
    assert law_area_for("civil procedure") == "Civil Procedure"
    assert law_area_for("Guarantees") == "Contract"


def test_child_names_match_when_root_does_not():
    """A specific root rolls up by its child keyword: the AI often tags
    the area as the child, the specific issue as the root."""
    assert law_area_for("Conditions", ["Bail"]) == \
        "Criminal Law & Procedure"
    assert law_area_for("Setting aside", ["Civil Procedure", "Judgments"]) \
        == "Civil Procedure"


def test_unknown_root_becomes_its_own_folder():
    """A root that matches nothing is its own top-level folder — never
    'Other' — so new areas of law still appear."""
    assert law_area_for("Admiralty") == "Admiralty"
    assert law_area_for("Something Novel") == "Something Novel"


def test_match_is_case_insensitive():
    assert law_area_for("EVIDENCE") == "Evidence"
    assert law_area_for("contract") == "Contract"


def test_env_override(monkeypatch, tmp_path):
    """ANV_LAW_AREAS points at another file (tests, future tuning)."""
    alt = tmp_path / "areas.json"
    alt.write_text(json.dumps(
        [{"folder": "Only Area", "match": ["Everything"]}]),
        encoding="utf-8")
    monkeypatch.setenv("ANV_LAW_AREAS", str(alt))
    reset_cache()
    assert law_area_for("Everything") == "Only Area"
    assert law_area_for("Bail") == "Bail"   # falls back to its own name


def test_missing_file_falls_back_to_root_name(monkeypatch):
    monkeypatch.setenv("ANV_LAW_AREAS", "Z:/nowhere/law_areas.json")
    reset_cache()
    assert law_area_for("Bail") == "Bail"
    assert law_area_for("Land Law") == "Land Law"


def test_folder_name_cleaning():
    """The folder name derived from an unknown root is Windows-safe."""
    assert law_area_for('Weird:Name "Quoted"') == 'Weird Name Quoted'
    assert law_area_for("Trailing dots... ") == "Trailing dots"
