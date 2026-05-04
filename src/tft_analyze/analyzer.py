from __future__ import annotations

import logging

import pandas as pd

log = logging.getLogger(__name__)

TREND_FLAT_EPSILON = 0.05  # avg_placement diff under this = neither up nor down


def find_hidden_gems(snapshot: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """
    Apply the three thresholds: max_play_rate, max_avg_placement, min_games.
    Returns a sorted DataFrame (best avg_placement first).
    """
    if snapshot.empty:
        return snapshot
    mask = (
        (snapshot["play_rate"] < thresholds["max_play_rate"])
        & (snapshot["avg_placement"] < thresholds["max_avg_placement"])
        & (snapshot["games_count"] >= thresholds["min_games"])
    )
    return (
        snapshot.loc[mask]
        .sort_values(["avg_placement", "play_rate"], ascending=[True, True])
        .reset_index(drop=True)
    )


def compute_trends(history: pd.DataFrame, current: pd.DataFrame, window_days: int) -> pd.DataFrame:
    """
    For each cluster_id in `current`, compute the rolling-mean avg_placement of
    snapshots STRICTLY BEFORE today's snapshot_date. Adds three columns:

      prev_avg_placement (float | NaN)
      placement_delta    (float | NaN — current - prev; negative = improving)
      trend_marker       ('▲' | '▼' | '→' | '·')   '·' = no history

    Cutoff uses snapshot_date (calendar day) not fetched_at, so a same-day
    re-run won't be treated as "history" against itself.

    Caller filters `history` by patch — if we're on day 2 of a new patch,
    history will only have 1 row per cluster, and the comparison naturally
    falls back to "today vs yesterday".
    """
    if current.empty:
        return current.assign(prev_avg_placement=pd.NA, placement_delta=pd.NA, trend_marker="·")

    if history.empty:
        return current.assign(prev_avg_placement=pd.NA, placement_delta=pd.NA, trend_marker="·")

    cutoff = current["snapshot_date"].max() if "snapshot_date" in current.columns else None
    if cutoff is not None and "snapshot_date" in history.columns:
        prior = history[history["snapshot_date"] < cutoff]
    else:
        # Backwards compatibility for old fixtures without snapshot_date
        prior = history[history["fetched_at"] < current["fetched_at"].max()]
    if prior.empty:
        return current.assign(prev_avg_placement=pd.NA, placement_delta=pd.NA, trend_marker="·")

    prev_means = (
        prior.groupby("cluster_id")["avg_placement"]
        .mean()
        .rename("prev_avg_placement")
    )
    out = current.merge(prev_means, on="cluster_id", how="left")
    out["placement_delta"] = out["avg_placement"] - out["prev_avg_placement"]
    out["trend_marker"] = out["placement_delta"].apply(_marker)
    return out


def cross_tier_join(diamond: pd.DataFrame, master: pd.DataFrame) -> pd.DataFrame:
    """
    Combine the two tiers' filtered comp lists. Returns a DataFrame keyed on
    cluster_id with a `cohort` column: 'both' | 'diamond_only' | 'master_only'.
    Diamond's metrics are in *_d columns, master's in *_m.
    """
    metric_cols = ["play_rate", "avg_placement", "top4_rate", "win_rate", "games_count", "trend_marker"]
    name_col = ["display_name"]
    keep = ["cluster_id"] + name_col + metric_cols

    d = diamond[keep].copy() if not diamond.empty else pd.DataFrame(columns=keep)
    m = master[keep].copy() if not master.empty else pd.DataFrame(columns=keep)

    d = d.rename(columns={c: f"{c}_d" for c in metric_cols + name_col})
    m = m.rename(columns={c: f"{c}_m" for c in metric_cols + name_col})

    merged = d.merge(m, on="cluster_id", how="outer")
    merged["display_name"] = merged["display_name_d"].fillna(merged["display_name_m"])
    merged = merged.drop(columns=["display_name_d", "display_name_m"])

    def cohort(row: pd.Series) -> str:
        in_d = pd.notna(row.get("avg_placement_d"))
        in_m = pd.notna(row.get("avg_placement_m"))
        if in_d and in_m:
            return "both"
        if in_d:
            return "diamond_only"
        return "master_only"

    merged["cohort"] = merged.apply(cohort, axis=1)
    # Sort: both first (most reliable signal), then by best avg_placement
    # available across the two tiers.
    merged["sort_key"] = merged[["avg_placement_d", "avg_placement_m"]].min(axis=1)
    cohort_order = pd.Categorical(merged["cohort"], categories=["both", "diamond_only", "master_only"], ordered=True)
    merged = merged.assign(cohort=cohort_order).sort_values(["cohort", "sort_key"]).drop(columns="sort_key").reset_index(drop=True)
    return merged


def _marker(delta) -> str:
    if pd.isna(delta):
        return "·"
    if delta < -TREND_FLAT_EPSILON:
        return "▲"
    if delta > TREND_FLAT_EPSILON:
        return "▼"
    return "→"
