"""Signal-preserving HTML normalization (E01-REQ-45 … E01-REQ-47, INV-6).

Each tag becomes one space, entities are unescaped, whitespace collapses. Numbers, units,
model numbers and negations (`not`, `without`, `no`) survive unchanged.
"""

from __future__ import annotations

import html
import re

# A tag must start with a letter (or `/` + letter) so text like "<5W" or "< 2m" is kept.
TAG_RE = re.compile(r"</?[A-Za-z][^<>]*>")
WHITESPACE_RE = re.compile(r"\s+")
DIGIT_RE = re.compile(r"\d")
NEGATION_RE = re.compile(r"\b(?:not|without|no)\b", re.IGNORECASE)


def strip_tags(text: str) -> str:
    return TAG_RE.sub(" ", text)


def normalize_text(text: str | None) -> str | None:
    """Return the normalized text, or None for a missing value."""
    if text is None:
        return None
    text = html.unescape(strip_tags(str(text)))
    return WHITESPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


def reference_text(text: str) -> str:
    """The tag-free, entity-unescaped source that normalized text is compared against."""
    return html.unescape(strip_tags(text))


def count_digits(text: str) -> int:
    return len(DIGIT_RE.findall(text))


def count_negations(text: str) -> int:
    return len(NEGATION_RE.findall(text))
