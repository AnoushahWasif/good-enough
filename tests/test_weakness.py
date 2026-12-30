import io
import zipfile
from collections import Counter

import httpx
import pytest
from defusedxml import EntitiesForbidden
from helpers import WEAKNESSES

from good_enough import weakness
from good_enough.weakness import Types

XML = b"""<Weakness_Catalog xmlns="http://cwe.mitre.org/cwe-7"><Weaknesses>
<Weakness ID="89" Name="Bad SQL ('SQL Injection')">
  <Related_Weaknesses>
    <Related_Weakness Nature="ChildOf" CWE_ID="943" View_ID="1000"/>
    <Related_Weakness Nature="ChildOf" CWE_ID="74" View_ID="1003"/>
    <Related_Weakness Nature="CanPrecede" CWE_ID="7" View_ID="1000"/>
  </Related_Weaknesses>
  <Alternate_Terms><Alternate_Term><Term>SQLi</Term></Alternate_Term></Alternate_Terms>
  <Mapping_Notes><Usage>Allowed</Usage></Mapping_Notes>
</Weakness>
<Weakness ID="1" Name="Bare"/>
</Weaknesses></Weakness_Catalog>"""


def test_reads_the_official_list() -> None:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("cwec.xml", XML)
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=archive.getvalue()))
    with httpx.Client(transport=transport) as client:
        found = weakness.download(client)
    sql = found["CWE-89"]
    assert sql.parents == ("CWE-943",)
    assert sql.terms == ("SQLi", "SQL Injection")
    assert sql.is_clear
    assert not found["CWE-1"].is_clear
    assert weakness.from_json(weakness.to_json(found)) == found


def test_an_xml_bomb_is_refused() -> None:
    with pytest.raises(EntitiesForbidden):
        weakness.parse(b'<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>')


@pytest.mark.parametrize(
    ("cwe", "answer"),
    [
        ("CWE-79", "CWE-79"),
        ("CWE-80", "CWE-79"),
        ("CWE-122", "CWE-787"),
        ("CWE-89", "other"),
        ("CWE-74", "other"),
        ("CWE-900", "other"),
        ("CWE-12345", "other"),
    ],
)
def test_a_label_counts_as_the_nearest_listed_type_above_it(cwe: str, answer: str) -> None:
    assert Types(("CWE-787", "CWE-79"), WEAKNESSES).of(cwe) == answer


def test_vague_types_are_never_chosen() -> None:
    counts = Counter({"CWE-20": 99, "CWE-74": 98, "CWE-77777": 97, "CWE-89": 1})
    assert weakness.choose(counts, WEAKNESSES, 5).ids == ("CWE-89",)


@pytest.mark.parametrize("heap", [1, 9])
def test_a_type_and_its_parent_take_one_place(heap: int) -> None:
    counts = Counter({"CWE-122": heap, "CWE-787": 5, "CWE-79": 3, "CWE-80": 2, "CWE-89": 1})
    assert set(weakness.choose(counts, WEAKNESSES, 3).ids) == {"CWE-787", "CWE-79", "CWE-89"}


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("A heap-based buffer overflow in Word", {"CWE-787"}),
        ("Stored XSS, or cross site scripting", {"CWE-79"}),
        ("The xssfilter crashes", set()),
        ("SQL injection leads to XSS", {"CWE-79", "CWE-89"}),
        ("", set()),
    ],
)
def test_types_called_by_name(text: str, named: set[str]) -> None:
    assert Types(("CWE-787", "CWE-79", "CWE-89"), WEAKNESSES).named_in(text) == named
