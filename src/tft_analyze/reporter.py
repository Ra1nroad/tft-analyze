from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

log = logging.getLogger(__name__)


def render_report(
    *,
    template_path: str | Path,
    patch: str,
    days_window: int,
    trend_window_days: int,
    thresholds: dict,
    sample_size_diamond: int,
    sample_size_master: int,
    cross: pd.DataFrame,
    cluster_defs: dict | None = None,
    newly_entered: list[dict] | None = None,
    newly_exited: list[dict] | None = None,
    now: datetime | None = None,
) -> str:
    """Render the daily report Markdown."""
    template_path = Path(template_path)
    env = Environment(
        loader=FileSystemLoader(template_path.parent),
        autoescape=select_autoescape(disabled_extensions=("j2",)),
        trim_blocks=False,
        lstrip_blocks=False,
    )
    template = env.get_template(template_path.name)

    cross_both = _attach_defs(_to_records(cross[cross["cohort"] == "both"]) if not cross.empty else [], cluster_defs)
    diamond_only = _attach_defs(_to_records(cross[cross["cohort"] == "diamond_only"]) if not cross.empty else [], cluster_defs)
    master_only = _attach_defs(_to_records(cross[cross["cohort"] == "master_only"]) if not cross.empty else [], cluster_defs)

    return template.render(
        date=(now or datetime.now(timezone.utc)).date().isoformat(),
        patch=patch,
        days_window=days_window,
        trend_window_days=trend_window_days,
        thresholds=thresholds,
        sample_size_diamond=sample_size_diamond,
        sample_size_master=sample_size_master,
        cross=cross,
        cross_both=cross_both,
        diamond_only=diamond_only,
        master_only=master_only,
        newly_entered=newly_entered or [],
        newly_exited=newly_exited or [],
    )


def _attach_defs(records: list[dict], cluster_defs: dict | None) -> list[dict]:
    """Inject ClusterDef into each record under key 'def_' for template lookup."""
    if not cluster_defs:
        return records
    for rec in records:
        rec["def_"] = cluster_defs.get(rec.get("cluster_id"))
    return records


def write_report(content: str, output_dir: str | Path, date_str: str | None = None) -> Path:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    date_str = date_str or datetime.now(timezone.utc).date().isoformat()
    path = out_dir / f"{date_str}.md"
    path.write_text(content, encoding="utf-8")
    log.info("wrote report to %s", path)
    return path


def _to_records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    # Replace NaN with None so Jinja `or '·'` style fallbacks work.
    return df.where(pd.notna(df), None).to_dict("records")
