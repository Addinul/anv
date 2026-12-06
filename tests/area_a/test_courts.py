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
    # header forms the reader returns (6 Dec re-seed): words before the
    # level ("IN THE", "DALAM") are never the place
    ("IN THE HIGH COURT OF MALAYA AT TEMERLOH", ("High Court", "Temerloh")),
    ("IN THE HIGH COURT OF MALAYA", ("High Court", None)),
    ("IN THE HIGH COURT IN SABAH AND SARAWAK", ("High Court", None)),
    ("DALAM MAHKAMAH TINGGI MALAYA DI KUALA LUMPUR",
     ("High Court", "Kuala Lumpur")),
    ("DALAM MAHKAMAH TINGGI DI JOHOR BAHRU", ("High Court", "Johor Bahru")),
    ("DALAM MAHKAMAH TINGGI MALAYA", ("High Court", None)),
    ("DALAM MAHKAMAH MAJISTRET KLANG", ("Magistrates' Court", "Klang")),
    ("DALAM MAHKAMAH SESYEN DI BUTTERWORTH", ("Sessions Court", "Butterworth")),
    ("IN THE FEDERAL COURT OF MALAYSIA", ("Federal Court", None)),
    ("IN THE FEDERAL COURT OF MALAYSIA AT PUTRAJAYA",
     ("Federal Court", "Putrajaya")),
    ("IN THE FEDERAL COURT OF MALAYSIA (APPELLATE", ("Federal Court", None)),
    ("IN THE FEDERAL COURT OF MALAYSIA (APPELLATE JURISDICTION)",
     ("Federal Court", None)),
    ("COURT OF APPEAL, MALAYSIA", ("Court of Appeal", None)),
    # LexisNexis header forms (his files): the place is in brackets
    ("HIGH COURT (KUALA LUMPUR)", ("High Court", "Kuala Lumpur")),
    ("MAHKAMAH TINGGI (TEMERLOH)", ("High Court", "Temerloh")),
    ("COURT OF APPEAL (KUALA LUMPUR)", ("Court of Appeal", "Kuala Lumpur")),
    ("MAHKAMAH RAYUAN (PUTRAJAYA)", ("Court of Appeal", "Putrajaya")),
    ("SUPREME COURT (IPOH)", ("Supreme Court", "Ipoh")),
    ("HIGH COURT (PULAU PINANG)", ("High Court", "Penang")),
    ("HIGH COURT (PENANG)", ("High Court", "Penang")),
])
def test_canonical_court(name, expected):
    assert canonical_court(name) == expected
