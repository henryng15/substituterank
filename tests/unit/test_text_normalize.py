"""E01-REQ-45, E01-REQ-46: HTML normalization keeps every signal token."""

import pytest

from substituterank.data_processing.text_normalize import normalize_text

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("<p>Supports charging up to 100W.</p>", "Supports charging up to 100W."),
        ("<p>Charges at 65W.</p><p>Not braided.</p>", "Charges at 65W. Not braided."),
        ("Tom &amp; Jerry", "Tom & Jerry"),
        ("  2m \n\t cable  ", "2m cable"),
        ("<div>No&nbsp;ring holder</div>", "No ring holder"),
    ],
)
def test_html_normalization(raw, expected):
    assert normalize_text(raw) == expected


@pytest.mark.parametrize(
    ("raw", "tokens"),
    [
        ("<b>100W</b> USB-C", ["100W"]),
        ("Length <i>2m</i>", ["2m"]),
        ("USB-C 100W cable, not braided", ["100W", "not"]),
        ("Phone case <i>without</i> ring", ["without"]),
        ("<span>no</span> cable included", ["no"]),
        ("Fits model A2337", ["A2337"]),
        ("Cord length 6.6&nbsp;ft", ["6.6 ft"]),
        ("Charger for <5W devices", ["<5W"]),
    ],
)
def test_signal_tokens_survive(raw, tokens):
    out = normalize_text(raw)
    position = 0
    for token in tokens:
        found = out.find(token, position)
        assert found >= 0, (token, out)
        position = found + len(token)
