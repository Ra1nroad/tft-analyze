from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

# curl_cffi mimics real Chrome TLS fingerprints — drop-in replacement for
# requests, but much harder for Cloudflare/WAF to flag as a Bot. Critical for
# scraping game-data sites that aggressively block plain `requests`.
from curl_cffi import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from tft_analyze.localize import (
    localize_item,
    localize_trait,
    localize_trait_with_breakpoint,
    localize_unit,
)
from tft_analyze.models import CarryBuild, ClusterDef, CompStat, TierSnapshot

log = logging.getLogger(__name__)


class FetchError(RuntimeError):
    pass


# Pin a Chrome version curl_cffi knows how to impersonate. Update if Cloudflare
# starts blocking — Chrome major bumps roughly twice a year.
_IMPERSONATE = "chrome131"


def _session(user_agent: str, referer: str) -> requests.Session:
    s = requests.Session(impersonate=_IMPERSONATE)
    s.headers.update({
        "Accept": "application/json",
        "User-Agent": user_agent,
        "Referer": referer,
        "Origin": referer.rstrip("/"),
    })
    return s


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type((requests.RequestsError, FetchError)),
    reraise=True,
)
def _get_json(session: requests.Session, url: str, params: dict[str, Any], timeout: int) -> dict:
    log.info("GET %s params=%s", url, params)
    resp = session.get(url, params=params, timeout=timeout)
    if resp.status_code != 200:
        raise FetchError(f"{url} returned {resp.status_code}: {resp.text[:200]}")
    try:
        return resp.json()
    except ValueError as e:
        raise FetchError(f"{url} returned non-JSON: {e}") from e


def fetch_patch(source_cfg: dict) -> str:
    """Returns the current patch string, e.g. '17.2b'."""
    s = _session(source_cfg["user_agent"], source_cfg["referer"])
    data = _get_json(s, source_cfg["patch_url"], {}, source_cfg["timeout_seconds"])
    # Endpoint returns either {"patch": "17.2b"} or a string — be defensive.
    if isinstance(data, dict):
        for key in ("patch", "current", "version"):
            if key in data and isinstance(data[key], str):
                return data[key]
        # Fall back: stringify whole thing.
        return str(next(iter(data.values()), "unknown"))
    return str(data)


def fetch_cluster_definitions(source_cfg: dict) -> dict[str, ClusterDef]:
    """Pulls /comps_data and flattens cluster_details into ClusterDef objects."""
    s = _session(source_cfg["user_agent"], source_cfg["referer"])
    raw = _get_json(
        s,
        source_cfg["comps_data_url"],
        {"queue": source_cfg["queue"]},
        source_cfg["timeout_seconds"],
    )
    cluster_details = (
        raw.get("results", {}).get("data", {}).get("cluster_details", {})
        or raw.get("cluster_details", {})
    )
    if not cluster_details:
        raise FetchError("comps_data response had no cluster_details")

    out: dict[str, ClusterDef] = {}
    for cluster_id, entry in cluster_details.items():
        cluster_id_str = str(cluster_id)
        out[cluster_id_str] = ClusterDef(
            cluster_id=cluster_id_str,
            name_string=str(entry.get("name_string") or ""),
            display_name=_make_display_name(entry),
            core_units=_extract_top_units(entry, limit=5),
            key_traits=_extract_top_traits(entry, limit=4),
            top_items=_extract_top_items(entry, limit=5),
            builds=_extract_builds(entry, limit=3),
            star_units=_clean_unit_list(entry.get("stars"))[:5],
            top_augments=_extract_top_augments(entry, limit=3),
            difficulty=float(entry.get("difficulty") or 0.0),
        )
    return out


def fetch_tier_stats(
    source_cfg: dict,
    tier_cfg: dict,
    cluster_defs: dict[str, ClusterDef],
    patch: str,
    snapshot_date: date | None = None,
) -> TierSnapshot:
    """Pulls /comps_stats for one tier and joins names from cluster_defs."""
    s = _session(source_cfg["user_agent"], source_cfg["referer"])
    params = {
        "queue": source_cfg["queue"],
        "patch": "current",
        "days": source_cfg["days"],
        "rank": tier_cfg["rank_filter"],
        "permit_filter_adjustment": "true",
    }
    raw = _get_json(s, source_cfg["comps_stats_url"], params, source_cfg["timeout_seconds"])

    filter_adjustment = raw.get("filter_adjustment") or {}
    sample_size = int(filter_adjustment.get("sample_size") or 0)
    if sample_size <= 0:
        raise FetchError(f"comps_stats sample_size invalid: {sample_size}")

    if filter_adjustment.get("override_applied"):
        log.warning(
            "tier %s: server widened filter from %s to %s (sample too small)",
            tier_cfg["name"],
            tier_cfg["rank_filter"],
            filter_adjustment.get("rank_filter"),
        )

    comps: list[CompStat] = []
    for entry in raw.get("results") or []:
        cluster_id = str(entry.get("cluster") or "")
        if not cluster_id:
            # results[0] is the all-comp baseline with empty cluster — skip.
            continue
        if cluster_id.endswith("-1") or cluster_id == "-1":
            # MetaTFT's "unclassified" bucket — comps too rare to cluster.
            continue
        places = entry.get("places")
        if not isinstance(places, list) or len(places) != 9:
            log.debug("skipping cluster %s: invalid places", cluster_id)
            continue
        cluster_def = cluster_defs.get(cluster_id)
        display_name = cluster_def.display_name if cluster_def else f"comp:{cluster_id}"
        try:
            comps.append(CompStat.from_places(
                cluster_id,
                display_name,
                places,
                sample_size,
                core_units=cluster_def.core_units if cluster_def else [],
                key_traits=cluster_def.key_traits if cluster_def else [],
                top_items=cluster_def.top_items if cluster_def else [],
                top_augments=cluster_def.top_augments if cluster_def else [],
                difficulty=cluster_def.difficulty if cluster_def else 0.0,
            ))
        except ValueError as e:
            log.warning("skipping cluster %s: %s", cluster_id, e)

    return TierSnapshot(
        tier_name=tier_cfg["name"],
        tier_label=tier_cfg["label"],
        rank_filter=tier_cfg["rank_filter"],
        fetched_at=datetime.now(timezone.utc),
        # Local date keyed for idempotency; multiple runs the same calendar day
        # (e.g. retry after network blip) collapse to one row in storage.
        snapshot_date=(snapshot_date or date.today()).isoformat(),
        patch=patch,
        sample_size=sample_size,
        days_window=int(source_cfg["days"]),
        comps=comps,
    )


def _split_csv(value: Any) -> list[str]:
    if not isinstance(value, str):
        return []
    return [s.strip() for s in value.split(",") if s.strip()]


def _extract_top_units(entry: dict, *, limit: int) -> list[str]:
    """
    Top units start with the cluster's key carries (from `name` field, sorted by
    score), then fill from `units_string` for context. This way the reader sees
    both "what defines this comp" and "who else is on the board".

    Output is localized to CN names (with overrides applied).
    """
    name_field = entry.get("name") if isinstance(entry.get("name"), list) else []
    keyed = [x for x in name_field if x.get("type") == "unit" and isinstance(x.get("name"), str)]
    keyed.sort(key=lambda x: float(x.get("score") or 0), reverse=True)

    out: list[str] = []
    seen: set[str] = set()
    for u in keyed:
        label = localize_unit(u["name"])
        if label not in seen:
            out.append(label)
            seen.add(label)
        if len(out) >= limit:
            return out

    for raw in _split_csv(entry.get("units_string")):
        label = localize_unit(raw)
        if label not in seen:
            out.append(label)
            seen.add(label)
        if len(out) >= limit:
            break
    return out


def _extract_top_traits(entry: dict, *, limit: int) -> list[str]:
    """Return localized trait labels with breakpoint, e.g. '重装 2', '暗星 3'.

    Skips orphan ``_1`` traits when there are higher-tier ones to show — those
    are usually a single unit's filler trait, not a real synergy."""
    raw = _split_csv(entry.get("traits_string"))
    name_field = entry.get("name") if isinstance(entry.get("name"), list) else []
    trait_scores = {
        t["name"]: float(t.get("score") or 0)
        for t in name_field if t.get("type") == "trait" and isinstance(t.get("name"), str)
    }

    parsed: list[tuple[str, float, int]] = []
    for raw_trait in raw:
        if "UniqueTrait" in raw_trait:
            # Champion-bound traits (e.g. JhinUniqueTrait) don't define the comp.
            continue
        parts = raw_trait.rsplit("_", 1)
        breakpoint_ = int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 1
        score = trait_scores.get(parts[0] if len(parts) == 2 else raw_trait, 0.0)
        label = localize_trait_with_breakpoint(raw_trait)
        parsed.append((label, score, breakpoint_))

    # Prefer breakpoint >= 2 (real synergies). Sort by score desc, breakpoint desc.
    real = [p for p in parsed if p[2] >= 2]
    if len(real) >= limit:
        chosen = real
    else:
        # not enough real synergies — fall back to including _1 traits
        chosen = parsed
    chosen.sort(key=lambda x: (x[1], x[2]), reverse=True)
    return [label for label, _, _ in chosen[:limit]]


def _extract_top_items(entry: dict, *, limit: int) -> list[str]:
    raw = entry.get("top_itemNames")
    if not isinstance(raw, list):
        return []
    raw_sorted = sorted(raw, key=lambda x: float(x.get("pcnt") or 0), reverse=True)
    return [localize_item(it.get("itemNames", "")) for it in raw_sorted[:limit] if isinstance(it.get("itemNames"), str)]


def _extract_top_augments(entry: dict, *, limit: int) -> list[str]:
    raw = entry.get("top_augments")
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for it in raw[:limit]:
        if isinstance(it, str):
            out.append(localize_item(it))
        elif isinstance(it, dict):
            for key in ("name", "augmentName", "id"):
                if isinstance(it.get(key), str):
                    out.append(localize_item(it[key]))
                    break
    return out


def _extract_builds(entry: dict, *, limit: int) -> list[CarryBuild]:
    raw = entry.get("builds")
    if not isinstance(raw, list):
        return []
    raw_sorted = sorted(raw, key=lambda x: float(x.get("score") or 0), reverse=True)
    out: list[CarryBuild] = []
    for b in raw_sorted[:limit]:
        try:
            out.append(CarryBuild(
                unit=localize_unit(b.get("unit", "")),
                items=[localize_item(i) for i in (b.get("buildName") or []) if isinstance(i, str)],
                games=int(b.get("count") or 0),
                avg_placement=float(b.get("avg") or 0.0),
                score=float(b.get("score") or 0.0),
            ))
        except (TypeError, ValueError):
            continue
    return out


def _clean_unit_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [localize_unit(s) for s in value if isinstance(s, str)]


_PLAYSTYLE_HINTS = {
    "Augment": "增强符流派",
    "Carry": "Carry",
    "Reroll": "D 阵",
    "Fast": "速 8",
    "Vertical": "纵深",
    "Hyperroll": "Hyperroll",
}


def _make_display_name(entry: dict) -> str:
    """
    Build a localized cluster label.

    1. If `name_string` contains a playstyle hint (Augment / Carry / Reroll),
       compose "<carry中文名> <playstyle中文>" — that's the most informative.
    2. Else use top trait + top carry from the `name` field, both localized.
    3. Final fallback: humanized English slug.
    """
    name_string = entry.get("name_string")
    if isinstance(name_string, str) and name_string:
        composed = _compose_from_name_string(name_string)
        if composed:
            return composed

    name_field = entry.get("name")
    if isinstance(name_field, list) and name_field:
        ranked = sorted(name_field, key=lambda x: float(x.get("score") or 0), reverse=True)
        top_unit = next((x for x in ranked if x.get("type") == "unit"), None)
        top_trait = next((x for x in ranked if x.get("type") == "trait"), None)
        unit_label = localize_unit(top_unit["name"]) if top_unit else None
        trait_label = localize_trait(top_trait["name"]) if top_trait else None
        if unit_label and trait_label:
            return f"{trait_label}{unit_label}"
        if unit_label:
            return unit_label
        if trait_label:
            return trait_label

    if isinstance(name_string, str) and name_string:
        return _humanize_fallback(name_string)
    return f"cluster:{entry.get('Cluster')}"


def _compose_from_name_string(name_string: str) -> str | None:
    """
    'TFT17_Augment_LeonaCarry' -> '日女 Carry 增强符流派'
    'TFT17_Reroll_BriarReroll' -> '布里尔 D 阵'
    Returns None if no playstyle hint found.
    """
    bare = name_string.split("_", 1)[1] if "_" in name_string else name_string
    hint_translations: list[str] = []
    remainder = bare
    for hint, cn in _PLAYSTYLE_HINTS.items():
        if hint in remainder:
            hint_translations.append(cn)
            remainder = remainder.replace(hint, "")
    if not hint_translations:
        return None

    # Look for an embedded champion slug (e.g. 'LeonaCarry' -> 'Leona')
    cleaned = remainder.replace("_", "").strip()
    unit_label = _resolve_embedded_champion(cleaned) or _humanize_fallback(cleaned)
    if not unit_label:
        return " ".join(hint_translations).strip()
    return f"{unit_label} {' '.join(hint_translations)}".strip()


def _resolve_embedded_champion(text: str) -> str | None:
    """Try '<full text>' as a unit slug first, then strip CamelCase suffix words."""
    from tft_analyze.i18n import CHAMPIONS
    from tft_analyze.i18n_overrides import CHAMPIONS_OVERRIDE

    candidate = text
    while candidate:
        slug = f"TFT17_{candidate}"
        if slug in CHAMPIONS_OVERRIDE:
            return CHAMPIONS_OVERRIDE[slug]
        if slug in CHAMPIONS:
            return CHAMPIONS[slug]
        # Drop a trailing CamelCase word and try again ("LeonaCarry" -> "Leona")
        for i in range(len(candidate) - 1, 0, -1):
            if candidate[i].isupper():
                candidate = candidate[:i]
                break
        else:
            return None
    return None


def _humanize_fallback(s: str) -> str:
    bare = s.split("_", 1)[1] if "_" in s else s
    bare = bare.replace("_", " ")
    out: list[str] = []
    for i, ch in enumerate(bare):
        if i > 0 and ch.isupper() and bare[i - 1].islower():
            out.append(" ")
        out.append(ch)
    return "".join(out)


def _strip_item_prefix(s: str) -> str:
    """Used only by older code paths; localize_item is preferred."""
    return localize_item(s)
