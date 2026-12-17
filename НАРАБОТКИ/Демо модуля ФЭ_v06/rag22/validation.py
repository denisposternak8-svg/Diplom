"""Привязка к исходным предложениям. Экспертная разметка здесь не используется."""

import re
from functools import lru_cache

import pymorphy3

MORPH = pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=12000)
def lemma(word):
    return MORPH.parse(word.casefold().replace("ё", "е"))[0].normal_form


def tokens(text):
    return list(re.finditer(r"[а-яёa-z0-9]+", text, re.I))


def aliases(name):
    # Only explicit alternatives present in the catalogue name.
    parts = re.split(r"\s+или\s+|[();]", name)
    return [p.strip() for p in parts if len(tokens(p)) >= 2]


def name_quote(name, sentence):
    wanted = [lemma(t.group()) for t in tokens(name)]
    actual = tokens(sentence)
    if not wanted:
        return ""
    values = [lemma(t.group()) for t in actual]
    for start in range(len(values) - len(wanted) + 1):
        if values[start:start + len(wanted)] == wanted:
            return sentence[actual[start].start():actual[start + len(wanted) - 1].end()]
    return ""
