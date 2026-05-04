from datetime import date, datetime, timedelta, timezone

import pytest

from tft_analyze import storage
from tft_analyze.models import CompStat, TierSnapshot


def _make_snapshot(tier="diamond_plus", patch="17.2", fetched_at=None, snapshot_date=None, comps_count=3):
    fetched_at = fetched_at or datetime.now(timezone.utc)
    snapshot_date = snapshot_date or fetched_at.date().isoformat()
    if isinstance(snapshot_date, date):
        snapshot_date = snapshot_date.isoformat()
    comps = [
        CompStat(
            cluster_id=f"405{i:03d}",
            display_name=f"Test Comp {i}",
            play_rate=0.01 + i * 0.005,
            avg_placement=4.0 + i * 0.1,
            top4_rate=0.6 - i * 0.02,
            win_rate=0.13,
            games_count=1000 + i * 100,
        )
        for i in range(comps_count)
    ]
    return TierSnapshot(
        tier_name=tier,
        tier_label="Diamond+",
        rank_filter="CHALLENGER,DIAMOND,GRANDMASTER,MASTER",
        fetched_at=fetched_at,
        snapshot_date=snapshot_date,
        patch=patch,
        sample_size=500_000,
        days_window=3,
        comps=comps,
    )


def test_init_db_creates_schema(tmp_path):
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    assert db_path.exists()

    # Inserting works after init.
    snap = _make_snapshot()
    inserted = storage.insert_snapshot(db_path, snap)
    assert inserted == 3


def test_init_db_is_idempotent(tmp_path):
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    storage.init_db(db_path)  # second call must not error
    snap = _make_snapshot()
    assert storage.insert_snapshot(db_path, snap) == 3


def test_insert_and_get_latest(tmp_path):
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    older = datetime.now(timezone.utc) - timedelta(days=2)
    newer = datetime.now(timezone.utc)

    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=older, comps_count=2))
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=newer, comps_count=3))

    df = storage.get_latest(db_path, "diamond_plus")
    assert len(df) == 3
    assert df.iloc[0]["snapshot_date"] == newer.date().isoformat()


def test_get_latest_empty_returns_empty_df(tmp_path):
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    df = storage.get_latest(db_path, "diamond_plus")
    assert df.empty


def test_get_history_filters_by_window(tmp_path):
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    now = datetime.now(timezone.utc)
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=now - timedelta(days=10)))
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=now - timedelta(days=3)))
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=now - timedelta(days=1)))

    history = storage.get_history(db_path, "diamond_plus", days=7)
    # Only the 3-day-old and 1-day-old snapshots should be in the 7-day window.
    fetched_ats = sorted(history["fetched_at"].unique())
    assert len(fetched_ats) == 2


def test_get_history_filters_by_patch(tmp_path):
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    now = datetime.now(timezone.utc)
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=now - timedelta(days=2), patch="17.1"))
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=now - timedelta(days=1), patch="17.2"))

    history = storage.get_history(db_path, "diamond_plus", days=7, patch="17.2")
    assert (history["patch"] == "17.2").all()
    assert len(history["fetched_at"].unique()) == 1


def test_insert_replace_on_conflict(tmp_path):
    """Re-inserting the same (snapshot_date, tier_name, cluster_id) replaces the row.

    This is the idempotency guarantee: a network retry or debug rerun on the
    same calendar day does NOT create duplicate history rows.
    """
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    morning = datetime.now(timezone.utc).replace(hour=4, minute=0, second=0, microsecond=0)
    afternoon = morning.replace(hour=15)  # same date, later time

    snap1 = _make_snapshot(fetched_at=morning, comps_count=1)
    storage.insert_snapshot(db_path, snap1)

    # Second snapshot: same calendar day (snapshot_date), different fetched_at, different metrics.
    altered = TierSnapshot(
        tier_name=snap1.tier_name,
        tier_label=snap1.tier_label,
        rank_filter=snap1.rank_filter,
        fetched_at=afternoon,
        snapshot_date=snap1.snapshot_date,  # same date — must collapse
        patch=snap1.patch,
        sample_size=snap1.sample_size,
        days_window=snap1.days_window,
        comps=[CompStat(
            cluster_id="405000", display_name="updated", play_rate=0.99,
            avg_placement=1.0, top4_rate=1.0, win_rate=1.0, games_count=99999,
        )],
    )
    storage.insert_snapshot(db_path, altered)
    df = storage.get_latest(db_path, "diamond_plus")
    assert len(df) == 1
    assert df.iloc[0]["display_name"] == "updated"
    assert df.iloc[0]["games_count"] == 99999
    # The PK collapsed both writes to one row — idempotency confirmed.
    assert df.iloc[0]["fetched_at"] == afternoon.isoformat()


def test_same_day_rerun_is_idempotent(tmp_path):
    """Two writes on the same calendar day yield exactly one history row per cluster."""
    db_path = tmp_path / "tft.db"
    storage.init_db(db_path)
    today = datetime.now(timezone.utc)
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=today, comps_count=3))
    storage.insert_snapshot(db_path, _make_snapshot(fetched_at=today, comps_count=3))
    history = storage.get_history(db_path, "diamond_plus", days=7)
    # 3 comps × 1 day (not 2)
    assert len(history) == 3
