"""What needs no AI model: a lookup, and a classifier that counts words.

Both answer like a model does, so they're saved and marked the same way.
"""

import time
from collections import Counter

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline

from good_enough.prompt import NAMES
from good_enough.questions import Question
from good_enough.runner import Reply
from good_enough.weakness import OTHER, Types


class Lookup:
    """Says the weakness the text calls by its official name, and "other" without one."""

    name = "lookup"
    version = "1"

    def __init__(self, types: Types, training: list[Question]):
        self._types = types
        # When a text names several, the most common one in the training days wins.
        self._common = Counter(q.answer for q in training)

    def ask(self, text: str) -> Reply:
        start = time.perf_counter()
        named = sorted(self._types.named_in(text), key=lambda t: (-self._common[t], t))
        answer = named[0] if named else OTHER
        return Reply(NAMES[answer], None, 0, 0, time.perf_counter() - start)


class Classifier:
    """Learns from the training days which words and word pairs go with which answer."""

    name = "classifier"
    # Part of what makes two runs comparable. Change it with the settings below.
    version = "1"

    def __init__(self, training: list[Question], alpha: float = 0.1):
        self._model: Pipeline = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
            LogisticRegression(alpha=alpha, max_iter=1000),
        )
        self._model.fit([q.text for q in training], [q.answer for q in training])

    def ask(self, text: str) -> Reply:
        start = time.perf_counter()
        chances = self._model.predict_proba([text])[0]
        best = chances.argmax()
        seconds = time.perf_counter() - start
        return Reply(NAMES[self._model.classes_[best]], float(chances[best]), 0, 0, seconds)
