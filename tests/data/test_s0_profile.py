"""E01-REQ-26 … E01-REQ-30: the S0 raw-data profile."""

from __future__ import annotations

import pytest

from substituterank.data_processing.raw_loader import load_raw
from substituterank.data_processing.s0_profile import PUBLISHED, profile

pytestmark = pytest.mark.data


@pytest.fixture
def fixture_profile(tiny_frames):
    return profile(tiny_frames["examples"], tiny_frames["products"], tiny_frames["sources"])


def test_us_counts_on_fixture(fixture_profile):
    counts = fixture_profile["us_counts"]
    expected = {
        ("reduced", "all"): (5, 12), ("reduced", "train"): (3, 8), ("reduced", "test"): (2, 4),
        ("large", "all"): (6, 16), ("large", "train"): (4, 12), ("large", "test"): (2, 4),
    }
    for (version, split), (queries, judgments) in expected.items():
        cell = counts[version][split]
        assert cell["queries"]["measured"] == queries
        assert cell["judgments"]["measured"] == judgments
    assert counts["reduced"]["all"]["queries"]["published"] == 29_844
    assert counts["reduced"]["train"]["queries"]["published"] == 20_888
    assert counts["reduced"]["test"]["queries"]["published"] == 8_956
    assert counts["reduced"]["all"]["judgments"]["published"] == 601_354
    assert counts["large"]["all"]["queries"]["published"] == 97_345
    assert counts["large"]["train"]["queries"]["published"] == 74_888
    assert counts["large"]["test"]["queries"]["published"] == 22_458
    assert counts["large"]["all"]["judgments"]["published"] == 1_818_825
    cell = counts["large"]["all"]["queries"]
    assert cell["difference"] == 6 - 97_345


def test_discrepancy_fields_on_fixture(fixture_profile):
    disc = fixture_profile["discrepancies"]
    assert disc["all_locale_large_judgments"]["measured"] == 17
    assert disc["all_locale_large_judgments"]["published_readme_text"] == 2_621_738
    assert disc["all_locale_large_judgments"]["published_readme_table_sum"] == 2_621_288
    assert disc["split_values"] == ["test", "train"]
    assert disc["public_test_split_present"] is False


def test_raw_label_distribution_on_fixture(fixture_profile):
    labels = fixture_profile["us_labels"]
    assert labels["large"]["train"] == {"E": 6, "S": 2, "C": 1, "I": 3}
    assert labels["large"]["test"] == {"E": 2, "S": 0, "C": 1, "I": 1}
    assert labels["reduced"]["train"] == {"E": 4, "S": 1, "C": 1, "I": 2}
    assert labels["reduced"]["test"] == {"E": 2, "S": 0, "C": 1, "I": 1}


def test_source_values_on_fixture(fixture_profile):
    assert fixture_profile["us_sources"] == {
        "behavioral": 2, "negations": 1, "other": 1, "parse_pattern": 1, "price_pattern": 1,
    }


def test_embedding_storage_budget(fixture_profile):
    storage = fixture_profile["embedding_storage"]
    assert storage["unique_us_products"] == 7
    assert storage["bytes"] == 10_752


@pytest.mark.needs_data
@pytest.mark.slow
def test_real_counts_reported_beside_published(real_raw_dir):
    frames = load_raw(real_raw_dir)
    result = profile(frames["examples"], frames["products"], frames["sources"])
    for version in ("reduced", "large"):
        for split in ("all", "train", "test"):
            for measure in ("queries", "judgments"):
                cell = result["us_counts"][version][split][measure]
                assert isinstance(cell["measured"], int) and cell["measured"] > 0
                published = PUBLISHED[version][split].get(measure)
                assert cell["published"] == published
                if published is not None:
                    assert cell["difference"] == cell["measured"] - published
