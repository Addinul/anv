"""R19: canonical court names — one level tag, place as a child."""

from __future__ import annotations

import pytest

from anv.reader.courts import canonical_court


@pytest.mark.parametrize("name,expected", [
    ("Court of Appeal", ("Court of Appeal", None)),
    ("Court of Appeal of Malaysia", ("Court of Appeal", None)),
    ("Federal Court of Malaysia", ("Federal Court", None)),
    ("High Court in Sabah and Sarawak at Kota Kinabalu",
     ("High Court", "Kota Kinabalu")),
    ("High Court of Sabah and Sarawak at Kota Kinabalu",
     ("High Court", "Kota Kinabalu")),
    ("High Court of Malaya", ("High Court", None)),
    ("High Court of Malaya at Butterworth", ("High Court", "Butterworth")),
    ("MAHKAMAH TINGGI MALAYA", ("High Court", None)),
    ("Mahkamah Tinggi Malaya Temerloh", ("High Court", "Temerloh")),
    ("Mahkamah Tinggi Johor Bahru", ("High Court", "Johor Bahru")),
    ("High Court, Fictional City", ("High Court", "Fictional City")),
    ("MAHKAMAH MAJISTRET KLANG", ("Magistrates' Court", "Klang")),
    ("Magistrate's Court Klang", ("Magistrates' Court", "Klang")),
    ("Mahkamah Sessyen Kuala Lumpur", ("Sessions Court", "Kuala Lumpur")),
    ("Sessions Court (SC)", ("Sessions Court", None)),
    ("Sessions Court at Butterworth", ("Sessions Court", "Butterworth")),
    ("Syeen Court Butterworth", ("Sessions Court", "Butterworth")),
    ("eFILING", None),
])
def test_canonical_court(name, expected):
    assert canonical_court(name) == expected
