from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import click
import pandas as pd
import yaml

# Windows consoles often default to legacy code pages (GBK on zh-CN systems).
# Force UTF-8 so emoji and CJK in the report render correctly.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001 - best effort
            pass

from tft_analyze import analyzer, fetcher, reporter, storage
from tft_analyze.models import TierSnapshot

log = logging.getLogger(__name__)


def _setup_logging(cfg: dict) -> None:
    level = getattr(logging, str(cfg.get("level", "INFO")).upper(), logging.INFO)
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    log_file = cfg.get("file")
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def _load_config(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


@click.group()
def cli() -> None:
    """tft-analyze CLI."""


@cli.command()
@click.option("--config", "config_path", default="config.yaml", show_default=True,
              type=click.Path(exists=True, dir_okay=False))
@click.option("--dry-run", is_flag=True, help="Print report to stdout, don't write file or DB.")
def run(config_path: str, dry_run: bool) -> None:
    """Fetch fresh stats, persist, render today's report."""
    cfg = _load_config(config_path)
    _setup_logging(cfg.get("logging", {}))

    source_cfg = cfg["source"]
    tiers_cfg = cfg["tiers"]
    if len(tiers_cfg) < 2:
        raise click.ClickException("config.tiers must list at least 2 tiers (main + control)")
    diamond_tier_cfg, master_tier_cfg = tiers_cfg[0], tiers_cfg[1]

    log.info("fetching patch")
    patch = fetcher.fetch_patch(source_cfg)
    log.info("current patch: %s", patch)

    log.info("fetching cluster definitions")
    cluster_defs = fetcher.fetch_cluster_definitions(source_cfg)
    log.info("loaded %d cluster definitions", len(cluster_defs))

    log.info("fetching diamond+ tier stats")
    diamond_snap = fetcher.fetch_tier_stats(source_cfg, diamond_tier_cfg, cluster_defs, patch)
    log.info("fetching master+ tier stats")
    master_snap = fetcher.fetch_tier_stats(source_cfg, master_tier_cfg, cluster_defs, patch)

    db_path = cfg["storage"]["db_path"]
    if not dry_run:
        storage.init_db(db_path)
        storage.insert_snapshot(db_path, diamond_snap)
        storage.insert_snapshot(db_path, master_snap)

    diamond_df = _snapshot_to_df(diamond_snap)
    master_df = _snapshot_to_df(master_snap)

    thresholds = cfg["filter"]["thresholds"]
    trend_window_days = int(cfg["filter"]["trend_window_days"])

    diamond_filtered = analyzer.find_hidden_gems(diamond_df, thresholds)
    master_filtered = analyzer.find_hidden_gems(master_df, thresholds)

    if not dry_run:
        diamond_history = storage.get_history(db_path, diamond_tier_cfg["name"], trend_window_days, patch=patch)
        master_history = storage.get_history(db_path, master_tier_cfg["name"], trend_window_days, patch=patch)
    else:
        diamond_history = pd.DataFrame()
        master_history = pd.DataFrame()

    diamond_filtered = analyzer.compute_trends(diamond_history, diamond_filtered, trend_window_days)
    master_filtered = analyzer.compute_trends(master_history, master_filtered, trend_window_days)

    cross = analyzer.cross_tier_join(diamond_filtered, master_filtered)

    report_md = reporter.render_report(
        template_path=cfg["report"]["template"],
        patch=patch,
        days_window=int(source_cfg["days"]),
        trend_window_days=trend_window_days,
        thresholds=thresholds,
        sample_size_diamond=diamond_snap.sample_size,
        sample_size_master=master_snap.sample_size,
        cross=cross,
        cluster_defs=cluster_defs,
        newly_entered=[],
        newly_exited=[],
        now=datetime.now(timezone.utc),
    )

    if dry_run:
        click.echo(report_md)
    else:
        report_path = reporter.write_report(report_md, cfg["report"]["output_dir"])
        click.echo(f"Report: {report_path}")
        click.echo(
            f"Filtered comps — Diamond+: {len(diamond_filtered)} · "
            f"Master+: {len(master_filtered)} · "
            f"Cross-tier rows: {len(cross)}"
        )


@cli.command()
@click.option("--config", "config_path", default="config.yaml", show_default=True,
              type=click.Path(exists=True, dir_okay=False))
def init_db(config_path: str) -> None:
    """Create the SQLite schema (idempotent)."""
    cfg = _load_config(config_path)
    _setup_logging(cfg.get("logging", {}))
    db_path = cfg["storage"]["db_path"]
    storage.init_db(db_path)
    click.echo(f"DB initialized: {db_path}")


def _snapshot_to_df(snap: TierSnapshot) -> pd.DataFrame:
    if not snap.comps:
        return pd.DataFrame()
    return pd.DataFrame([
        {
            "snapshot_date": snap.snapshot_date,
            "fetched_at": snap.fetched_at.isoformat(),
            "tier_name": snap.tier_name,
            "tier_label": snap.tier_label,
            "patch": snap.patch,
            "cluster_id": c.cluster_id,
            "display_name": c.display_name,
            "play_rate": c.play_rate,
            "avg_placement": c.avg_placement,
            "top4_rate": c.top4_rate,
            "win_rate": c.win_rate,
            "games_count": c.games_count,
            "sample_size": snap.sample_size,
        }
        for c in snap.comps
    ])


if __name__ == "__main__":
    cli()
