from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class CarryBuild:
    """One observed carry-with-items pattern inside a cluster."""

    unit: str                     # "Leona"
    items: list[str]              # ["Bloodthirster", "Steraks Gage", "Titans Resolve"]
    games: int                    # number of games this exact build was seen
    avg_placement: float
    score: float                  # MetaTFT's "build impact" score


@dataclass(frozen=True)
class ClusterDef:
    """Static-ish comp definition from /comps_data — names, units, traits, builds."""

    cluster_id: str               # "405000" — matches stats response.
    name_string: str              # internal slug, e.g. "TFT17_Augment_LeonaCarry"
    display_name: str             # short human label
    core_units: list[str] = field(default_factory=list)     # top units by score, ≤5
    key_traits: list[str] = field(default_factory=list)     # top traits with breakpoints, ≤4
    top_items: list[str] = field(default_factory=list)      # top items used overall, ≤5
    builds: list[CarryBuild] = field(default_factory=list)  # top carry+items combos, ≤3
    star_units: list[str] = field(default_factory=list)     # units typically prioritized to 2/3-star
    top_augments: list[str] = field(default_factory=list)
    difficulty: float = 0.0


@dataclass(frozen=True)
class CompStat:
    """Per-tier per-comp metrics for one snapshot."""

    cluster_id: str
    display_name: str
    play_rate: float              # 0.0–1.0
    avg_placement: float          # 1.0–8.0
    top4_rate: float              # 0.0–1.0
    win_rate: float               # 0.0–1.0
    games_count: int
    core_units: list[str] = field(default_factory=list)    # ["Leona", "Karma", ...]
    key_traits: list[str] = field(default_factory=list)    # ["ShieldTank 2", "DarkStar 1", ...]
    top_items: list[str] = field(default_factory=list)     # ["Spear of Shojin", "Hextech Gunblade", ...]
    top_augments: list[str] = field(default_factory=list)  # ["Combat Caster", ...]
    difficulty: float = 0.0                                # MetaTFT's score, lower = easier

    @classmethod
    def from_places(
        cls,
        cluster_id: str,
        display_name: str,
        places: list[int],
        sample_size: int,
        core_units: list[str] | None = None,
        key_traits: list[str] | None = None,
        top_items: list[str] | None = None,
        top_augments: list[str] | None = None,
        difficulty: float = 0.0,
    ) -> "CompStat":
        """Build from MetaTFT's `places` array (length 9: [p1..p8, total])."""
        if len(places) != 9:
            raise ValueError(f"places must have 9 elements, got {len(places)}")
        count = places[8]
        if count <= 0:
            raise ValueError(f"comp {cluster_id} has count {count}")
        weighted = sum((i + 1) * places[i] for i in range(8))
        top4 = sum(places[0:4])
        return cls(
            cluster_id=cluster_id,
            display_name=display_name,
            play_rate=count / sample_size if sample_size else 0.0,
            avg_placement=weighted / count,
            top4_rate=top4 / count,
            win_rate=places[0] / count,
            games_count=count,
            core_units=core_units or [],
            key_traits=key_traits or [],
            top_items=top_items or [],
            top_augments=top_augments or [],
            difficulty=difficulty,
        )


@dataclass(frozen=True)
class TierSnapshot:
    """One fetch of one tier at one moment.

    `snapshot_date` (YYYY-MM-DD, local date) is what storage uses as the daily
    idempotency key. `fetched_at` is the precise UTC timestamp, kept for audit.
    Same-day re-runs (network retry, debug, etc.) write to the same primary key
    via INSERT OR REPLACE — no duplicate rows pollute trend computations.
    """

    tier_name: str                # config tier name, e.g. "diamond_plus"
    tier_label: str               # display label, e.g. "Diamond+"
    rank_filter: str              # raw URL filter value
    fetched_at: datetime          # UTC, precise timestamp
    snapshot_date: str            # YYYY-MM-DD local date, idempotency key
    patch: str                    # e.g. "17.2b"
    sample_size: int              # total games in window for this tier
    days_window: int              # config.source.days
    comps: list[CompStat] = field(default_factory=list)
