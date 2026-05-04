import pandas as pd
import pytest

from tft_analyze import analyzer

THRESHOLDS = {"max_play_rate": 0.05, "max_avg_placement": 4.5, "min_games": 50}


def test_find_hidden_gems_filters_correctly(sample_diamond_snapshot):
    result = analyzer.find_hidden_gems(sample_diamond_snapshot, THRESHOLDS)
    # 5 input rows, only 2 should pass: ShieldTank Leona + DarkStar Hidden
    assert len(result) == 2
    assert set(result["cluster_id"]) == {"405000", "405040"}
    # Sorted by avg_placement ascending
    assert list(result["cluster_id"]) == ["405000", "405040"]


def test_find_hidden_gems_min_games_guards_against_small_samples(sample_diamond_snapshot):
    # Tiny Sample Fluke has the best avg_placement (3.5) but only 30 games — should be excluded.
    result = analyzer.find_hidden_gems(sample_diamond_snapshot, THRESHOLDS)
    assert "405030" not in set(result["cluster_id"])


def test_find_hidden_gems_empty_input_returns_empty():
    result = analyzer.find_hidden_gems(pd.DataFrame(), THRESHOLDS)
    assert result.empty


def test_compute_trends_no_history_marks_dot(sample_diamond_snapshot):
    current = analyzer.find_hidden_gems(sample_diamond_snapshot, THRESHOLDS)
    result = analyzer.compute_trends(pd.DataFrame(), current, window_days=7)
    assert (result["trend_marker"] == "·").all()


def test_compute_trends_detects_improvement_and_regression(sample_diamond_snapshot, diamond_history):
    current = analyzer.find_hidden_gems(sample_diamond_snapshot, THRESHOLDS)
    result = analyzer.compute_trends(diamond_history, current, window_days=7)

    # Cluster 405000: history avg of 4.10/4.08/4.06 ≈ 4.08, current 3.91 → ▲
    leona = result[result["cluster_id"] == "405000"].iloc[0]
    assert leona["trend_marker"] == "▲"

    # Cluster 405040: history avg of 4.05/4.08/4.11 ≈ 4.08, current 4.25 → ▼
    hidden = result[result["cluster_id"] == "405040"].iloc[0]
    assert hidden["trend_marker"] == "▼"


def test_cross_tier_join_marks_cohorts(sample_diamond_snapshot, sample_master_snapshot):
    diamond = analyzer.find_hidden_gems(sample_diamond_snapshot, THRESHOLDS)
    master = analyzer.find_hidden_gems(sample_master_snapshot, THRESHOLDS)
    diamond = analyzer.compute_trends(pd.DataFrame(), diamond, 7)
    master = analyzer.compute_trends(pd.DataFrame(), master, 7)

    cross = analyzer.cross_tier_join(diamond, master)

    cohorts = dict(zip(cross["cluster_id"], cross["cohort"]))
    # 405000: ShieldTank Leona — passes both → both
    assert cohorts["405000"] == "both"
    # 405040: DarkStar Hidden — only in diamond filter
    assert cohorts["405040"] == "diamond_only"
    # 405050: Astronaut Poppy — only in master filter
    assert cohorts["405050"] == "master_only"


def test_cross_tier_join_sort_puts_both_first(sample_diamond_snapshot, sample_master_snapshot):
    diamond = analyzer.find_hidden_gems(sample_diamond_snapshot, THRESHOLDS)
    master = analyzer.find_hidden_gems(sample_master_snapshot, THRESHOLDS)
    diamond = analyzer.compute_trends(pd.DataFrame(), diamond, 7)
    master = analyzer.compute_trends(pd.DataFrame(), master, 7)
    cross = analyzer.cross_tier_join(diamond, master)

    # First row must be cohort='both'
    assert cross.iloc[0]["cohort"] == "both"
    # The "both" rows come before any single-tier rows
    cohort_seq = list(cross["cohort"])
    first_non_both = next((i for i, c in enumerate(cohort_seq) if c != "both"), len(cohort_seq))
    assert all(c == "both" for c in cohort_seq[:first_non_both])
