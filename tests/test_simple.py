from helpers import WEAKNESSES

from good_enough.questions import Question
from good_enough.simple import Classifier, Lookup
from good_enough.weakness import Types

TYPES = Types(("CWE-787", "CWE-79", "CWE-89"), WEAKNESSES)


def seen(text: str, answer: str) -> Question:
    return Question("", "", "", text, "", answer, False)


TRAINING = [
    *(seen(f"page {w} script in a comment", "CWE-79") for w in ("shop", "blog", "forum")),
    *(seen(f"page {w} query to the database", "CWE-89") for w in ("shop", "blog")),
]


def test_the_lookup_finds_official_names() -> None:
    lookup = Lookup(TYPES, TRAINING)
    assert lookup.ask("A heap-based buffer overflow").text == "out-of-bounds write"
    assert lookup.ask("Something odd").text == "other"
    # Both are named, and cross-site scripting is more common in the training days.
    assert lookup.ask("SQL injection and XSS").text == "cross-site scripting"


def test_the_classifier_learns_from_words() -> None:
    classifier = Classifier(TRAINING)
    script, query = classifier.ask("script in the wiki"), classifier.ask("query in the wiki")
    assert (script.text, query.text) == ("cross-site scripting", "SQL injection")
    assert script.certainty is not None
    assert 0.5 < script.certainty < 1
    assert classifier.ask("script in the wiki").certainty == script.certainty


def test_a_text_without_known_words_still_gets_an_answer() -> None:
    assert Classifier(TRAINING).ask("漏洞").text == "cross-site scripting"
