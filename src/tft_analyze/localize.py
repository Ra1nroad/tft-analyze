"""High-level localization helpers.

Order of resolution for any slug:
1. User override (i18n_overrides.*_OVERRIDE) — player community shorthand
2. Auto-generated official translation (i18n.ITEMS / CHAMPIONS / TRAITS)
3. Fallback to a humanized slug

Centralizing this so fetcher / reporter only need to know which *kind* of
thing they're looking at (unit / item / trait), not where the name comes from.
"""
from __future__ import annotations

from tft_analyze import i18n
from tft_analyze.i18n_overrides import (
    CHAMPIONS_OVERRIDE,
    ITEMS_OVERRIDE,
    TRAITS_OVERRIDE,
)


def _lookup(slug: str, override: dict[str, str], main: dict[str, str]) -> str | None:
    """Resolve a slug; override always wins over main, including case-insensitive matches.

    Important: we must exhaust BOTH exact + case-insensitive override matches
    before falling through to main, otherwise a casing mismatch (RedBuff vs
    Redbuff) silently routes around the user's preferred shorthand.
    """
    slug_lc = slug.lower()

    # 1. Exact then case-insensitive override
    if slug in override:
        return override[slug]
    for k, v in override.items():
        if k.lower() == slug_lc:
            return v

    # 2. Exact then case-insensitive main
    if slug in main:
        return main[slug]
    for k, v in main.items():
        if k.lower() == slug_lc:
            return v

    return None


def localize_unit(slug: str) -> str:
    """'TFT17_Leona' -> '日女' (override) or '蕾欧娜' (official) or 'Leona' (fallback)."""
    hit = _lookup(slug, CHAMPIONS_OVERRIDE, i18n.CHAMPIONS)
    return hit if hit is not None else _humanize_fallback(slug)


def localize_item(slug: str) -> str:
    """'TFT_Item_GuinsoosRageblade' -> '羊刀' / '鬼索的狂暴之刃' / 'Guinsoos Rageblade'."""
    hit = _lookup(slug, ITEMS_OVERRIDE, i18n.ITEMS)
    return hit if hit is not None else _humanize_item_fallback(slug)


def localize_trait(slug: str) -> str:
    """'TFT17_DarkStar' -> '暗星'. For trait_breakpoint slugs like
    'TFT17_DarkStar_3', use `localize_trait_with_breakpoint` instead."""
    hit = _lookup(slug, TRAITS_OVERRIDE, i18n.TRAITS)
    return hit if hit is not None else _humanize_fallback(slug)


def localize_trait_with_breakpoint(slug: str) -> str:
    """'TFT17_DarkStar_3' -> '暗星 3'. Strips the trailing _N if present."""
    parts = slug.rsplit("_", 1)
    if len(parts) == 2 and parts[1].isdigit():
        base, breakpoint_ = parts
        return f"{localize_trait(base)} {breakpoint_}"
    return localize_trait(slug)


def _humanize_fallback(slug: str) -> str:
    """'TFT17_Leona' -> 'Leona'; 'TFT17_AurelionSol' -> 'Aurelion Sol'."""
    bare = slug.split("_", 1)[1] if "_" in slug else slug
    return _camel_split(bare)


def _humanize_item_fallback(slug: str) -> str:
    """'TFT_Item_GuinsoosRageblade' -> 'Guinsoos Rageblade'."""
    parts = slug.split("_Item_", 1)
    bare = parts[1] if len(parts) == 2 else _humanize_fallback(slug)
    return _camel_split(bare)


def _camel_split(s: str) -> str:
    s = s.replace("_", " ")
    out: list[str] = []
    for i, ch in enumerate(s):
        if i > 0 and ch.isupper() and s[i - 1].islower():
            out.append(" ")
        out.append(ch)
    return "".join(out)
