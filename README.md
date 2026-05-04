# tft-analyze

Daily MetaTFT scraper that surfaces underrated-but-strong TFT comps —
play rate < 5% AND average placement < 4.5 — across **Diamond+** and **Master+**
tiers, with 7-day trend annotations.

> **Region**: data is **global aggregation**. MetaTFT's API does not expose
> per-region filtering. See [docs/api_notes.md](docs/api_notes.md).

## Usage

```powershell
# one-off run
uv run tft-analyze run

# dry-run (print to stdout, don't write report file)
uv run tft-analyze run --dry-run

# explicit config
uv run tft-analyze run --config config.yaml
```

Output: `reports/YYYY-MM-DD.md`. SQLite history at `data/tft.db`.

## Daily schedule

```powershell
.\scripts\schedule_task.ps1     # registers Windows Scheduled Task at 04:00 local
.\scripts\unschedule_task.ps1   # removes it
```

Trend column ▲/▼ becomes meaningful after ~7 days of accumulated snapshots.

## Layout

```
src/tft_analyze/   models, fetcher, storage, analyzer, reporter, cli
templates/         Jinja2 report template
docs/              API discovery notes
data/              SQLite (gitignored)
reports/           daily Markdown (gitignored)
logs/              run logs (gitignored)
tests/             pytest
scripts/           PowerShell scheduling
```
