from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

import pandas as pd

from tft_analyze.models import TierSnapshot

log = logging.getLogger(__name__)


# snapshot_date is the daily idempotency key. PK includes it so multiple runs
# the same day (retries, debugging) all upsert into the same row instead of
# leaving stale duplicates that skew Pandas rolling averages.
SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_date TEXT    NOT NULL,        -- YYYY-MM-DD local date
    tier_name     TEXT    NOT NULL,
    cluster_id    TEXT    NOT NULL,
    fetched_at    TEXT    NOT NULL,        -- precise ISO8601 UTC
    patch         TEXT    NOT NULL,
    display_name  TEXT    NOT NULL,
    play_rate     REAL    NOT NULL,
    avg_placement REAL    NOT NULL,
    top4_rate     REAL    NOT NULL,
    win_rate      REAL    NOT NULL,
    games_count   INTEGER NOT NULL,
    sample_size   INTEGER NOT NULL,
    PRIMARY KEY (snapshot_date, tier_name, cluster_id)
);

CREATE INDEX IF NOT EXISTS idx_comp_history ON snapshots(tier_name, cluster_id, snapshot_date);
CREATE INDEX IF NOT EXISTS idx_patch_lookup ON snapshots(patch, tier_name);
CREATE INDEX IF NOT EXISTS idx_recent ON snapshots(snapshot_date DESC);
"""


def init_db(db_path: str | Path) -> None:
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with _connect(p) as conn:
        conn.executescript(SCHEMA)


@contextmanager
def _connect(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def insert_snapshot(db_path: str | Path, snapshot: TierSnapshot) -> int:
    """Upserts every comp in a snapshot. Returns rows written.

    Idempotent for same-day reruns: PK is (snapshot_date, tier_name, cluster_id)
    so re-running today simply replaces today's rows in place.
    """
    rows = [
        (
            snapshot.snapshot_date,
            snapshot.tier_name,
            c.cluster_id,
            snapshot.fetched_at.isoformat(),
            snapshot.patch,
            c.display_name,
            c.play_rate,
            c.avg_placement,
            c.top4_rate,
            c.win_rate,
            c.games_count,
            snapshot.sample_size,
        )
        for c in snapshot.comps
    ]
    if not rows:
        return 0
    with _connect(db_path) as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO snapshots (
                snapshot_date, tier_name, cluster_id, fetched_at, patch,
                display_name, play_rate, avg_placement, top4_rate, win_rate,
                games_count, sample_size
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    log.info(
        "upserted %d rows for tier=%s patch=%s snapshot_date=%s",
        len(rows), snapshot.tier_name, snapshot.patch, snapshot.snapshot_date,
    )
    return len(rows)


def get_latest(db_path: str | Path, tier_name: str) -> pd.DataFrame:
    """Returns the most recent day's snapshot for one tier as a DataFrame."""
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT MAX(snapshot_date) FROM snapshots WHERE tier_name = ?",
            (tier_name,),
        ).fetchone()
        if not row or not row[0]:
            return pd.DataFrame()
        latest_date = row[0]
        return pd.read_sql_query(
            """
            SELECT * FROM snapshots
            WHERE tier_name = ? AND snapshot_date = ?
            ORDER BY avg_placement ASC
            """,
            conn,
            params=(tier_name, latest_date),
        )


def get_history(
    db_path: str | Path,
    tier_name: str,
    days: int,
    patch: str | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    """Rows from the last `days` days for one tier (optionally same patch).

    Date math is on snapshot_date (calendar day), not fetched_at — so a window
    of "7 days" is exactly 7 calendar snapshots regardless of when each was taken.
    """
    # Use UTC to match how snapshot_date is set on insert (TierSnapshot.fetched_at
    # is always UTC). Mixing local and UTC here was a real bug — when local time
    # is in the day before UTC midnight, today's freshly-written rows get filtered
    # out by an `end = date.today()` (local) cutoff.
    end = end_date or datetime.now(timezone.utc).date()
    start = end - timedelta(days=days)
    sql = """
        SELECT * FROM snapshots
        WHERE tier_name = ?
          AND snapshot_date >= ?
          AND snapshot_date <= ?
    """
    params: list = [tier_name, start.isoformat(), end.isoformat()]
    if patch is not None:
        sql += " AND patch = ?"
        params.append(patch)
    sql += " ORDER BY snapshot_date ASC"
    with _connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=tuple(params))
