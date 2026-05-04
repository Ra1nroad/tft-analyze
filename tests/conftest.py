from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import pytest


_TODAY = "2026-05-02"


def _row(cluster_id, display_name, play_rate, avg_placement, top4_rate, win_rate,
         games_count, *, snapshot_date=_TODAY, tier="diamond_plus", sample_size=555000):
    return {
        "snapshot_date": snapshot_date,
        "fetched_at": f"{snapshot_date}T04:00:00+00:00",
        "tier_name": tier,
        "patch": "17.2",
        "cluster_id": cluster_id,
        "display_name": display_name,
        "play_rate": play_rate,
        "avg_placement": avg_placement,
        "top4_rate": top4_rate,
        "win_rate": win_rate,
        "games_count": games_count,
        "sample_size": sample_size,
    }


@pytest.fixture
def sample_diamond_snapshot() -> pd.DataFrame:
    """Hand-crafted snapshot with known stats for analyzer tests.

    Threshold reference: max_play_rate=0.025, max_avg_placement=4.5, min_games=50.
    """
    return pd.DataFrame([
        # passes: low play_rate, strong placement, enough games
        _row("405000", "ShieldTank Leona", 0.004, 3.91, 0.63, 0.13, 2200),
        # fails: avg_placement too high
        _row("405010", "Mediocre Comp", 0.02, 4.6, 0.48, 0.12, 11000),
        # fails: play_rate too high (popular)
        _row("405020", "Popular Strong Comp", 0.08, 4.2, 0.55, 0.14, 44000),
        # fails: too few games (noise guard)
        _row("405030", "Tiny Sample Fluke", 0.0001, 3.5, 0.7, 0.2, 30),
        # passes: second hidden gem
        _row("405040", "DarkStar Hidden", 0.012, 4.25, 0.56, 0.14, 6660),
    ])


@pytest.fixture
def sample_master_snapshot() -> pd.DataFrame:
    """Master+ snapshot — intentionally overlaps and diverges from diamond."""
    return pd.DataFrame([
        # same as diamond[0] — passes (cohort='both')
        _row("405000", "ShieldTank Leona", 0.0041, 3.92, 0.635, 0.13, 562,
             tier="master_plus", sample_size=138000),
        # master-only hidden gem
        _row("405050", "Astronaut Poppy", 0.0017, 4.26, 0.58, 0.10, 231,
             tier="master_plus", sample_size=138000),
    ])


@pytest.fixture
def diamond_history() -> pd.DataFrame:
    """Three prior days of snapshots — enough for a meaningful 7-day trend."""
    days = ["2026-04-29", "2026-04-30", "2026-05-01"]
    rows = []
    # cluster 405000: improving (avg_placement going DOWN over time → ▲)
    for i, d in enumerate(days):
        rows.append(_row("405000", "ShieldTank Leona", 0.004, 4.10 - i * 0.02,
                         0.62, 0.12, 2100 + i * 30, snapshot_date=d, sample_size=550000))
    # cluster 405040: regressing (avg_placement going UP over time → ▼)
    for i, d in enumerate(days):
        rows.append(_row("405040", "DarkStar Hidden", 0.012, 4.05 + i * 0.03,
                         0.56, 0.14, 6500, snapshot_date=d, sample_size=550000))
    return pd.DataFrame(rows)
