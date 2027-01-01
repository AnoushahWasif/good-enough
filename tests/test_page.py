import json
from pathlib import Path

from good_enough import page

ROOT = Path(__file__).parent.parent


def test_the_page_shows_the_saved_answers() -> None:
    assert (ROOT / page.RESULTS).read_text(encoding="utf-8") == page.results(ROOT)


def test_what_the_page_gets() -> None:
    results = json.loads(page.results(ROOT))
    assert {name: len(rows) for name, rows in results["sets"].items()} == {"tune": 200, "test": 400}
    # A page can only quote what a model said if it couldn't be read.
    for row in results["sets"]["test"]:
        for answer in row["answers"].values():
            assert ("text" in answer) == (answer["said"] is None)
