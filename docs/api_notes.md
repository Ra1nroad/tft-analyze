# MetaTFT API Notes

Captured 2026-05-02 via Chrome DevTools on https://www.metatft.com/comps.

## Endpoints

Two endpoints, both `GET`, no auth:

### 1. Comp definitions (units / traits / items / augments / difficulty)

```
GET https://api-hc.metatft.com/tft-comps-api/comps_data?queue=1100
```

Static-ish — the cluster definitions only change when the model is retrained
(roughly once per patch). Cache locally for the day, no need to refetch.

Response top-level shape:
```json
{
  "results": {
    "data": {
      "cluster_id": 405,
      "tft_set": "TFTSet17",
      "cluster_details": {
        "405000": { ...one comp... },
        "405001": { ...another... },
        "...": "..."
      }
    }
  },
  "updated": <epoch_ms>,
  "tft_set": "TFTSet17",
  "queue_id": 1100
}
```

Each `cluster_details[clusterId]` entry exposes:

| Field | Type | Notes |
|-------|------|-------|
| `Cluster` | int | Numeric comp id (matches the `cluster` field in stats response, but as a number not string). |
| `name_string` | string | Internal slug, e.g. `"TFT17_Augment_LeonaCarry"`. We use this as a stable display name. |
| `name` | list[{name, type, score}] | Top units/traits with weights — useful for short labels. |
| `units_string` | string | Comma-separated unit slugs, e.g. `"TFT17_Illaoi, TFT17_Karma, TFT17_Leona, ..."`. |
| `traits_string` | string | Comma-separated trait slugs with breakpoints, e.g. `"TFT17_DarkStar_1, TFT17_ShieldTank_2, ..."`. |
| `top_headliner` | list | Set 17 has no headliners (returns empty). Field exists for backward compat. |
| `top_itemNames`, `top_items`, `build_items` | list | Recommended items per carry. |
| `top_augments` | list | Recommended augments. |
| `difficulty` | float | MetaTFT's own difficulty score (-1.0 to 1.0 ish). |
| `levelling`, `builds`, `stars`, `stargazer_traits` | misc | Positioning/leveling guides — not needed for our use case. |
| `centroid` | list[float] | Feature vector — ignore. |

### 2. Daily stats (placements + counts per comp)

```
GET https://api-hc.metatft.com/tft-comps-api/comps_stats
    ?queue=1100
    &patch=current
    &days=3
    &rank=<comma-separated tiers>
    &permit_filter_adjustment=true
```

This is what we call **once per rank tier per day**.

Response shape:
```json
{
  "results": [
    { "cluster": "",       "places": [543552] },                                  // [0] = aggregate baseline
    { "cluster": "405000", "places": [293,363,377,364,279,223,182,121,2202], "count": 2202 },
    { "cluster": "405001", "places": [85,203,195,221,211,229,176,114,1434],  "count": 1434 },
    "..."
  ],
  "updated": <epoch_ms>,
  "tft_set": "TFTSet17",
  "queue_id": 1100,
  "cluster_id": 405,
  "filter_adjustment": {
    "override_applied": false,
    "rank_filter": "CHALLENGER,DIAMOND,GRANDMASTER,MASTER",
    "sample_size": 543904
  }
}
```

`places` is a **9-element array**:
- indices 0–7 = number of games at placements 1st through 8th
- index 8 = total game count for this comp (== `count`)

Skip `results[0]` — that's the global "all comps" baseline (`cluster: ""`).

### Parameters

| Param | Values | Notes |
|-------|--------|-------|
| `queue` | `1100` | TFT Ranked. (Other values: Double Up, Hyperroll — out of scope.) |
| `patch` | `current` \| `17.2b` etc. | Use `current` to always get the live patch. |
| `days` | `3`, `7`, `14`, `30` | Aggregation window. Page default is 3. We'll use 3 for daily snapshots. |
| `rank` | comma-separated tier list | See below. |
| `permit_filter_adjustment` | `true` | Lets the server widen the filter if sample is too small. We pass `true` and check `filter_adjustment.override_applied` in the response. |

### Rank tier values

Verified by clicking the dropdown / inspecting `filter_adjustment.rank_filter`:

| User-facing | URL value |
|------------|-----------|
| **Diamond+** (our main tier) | `CHALLENGER,DIAMOND,GRANDMASTER,MASTER` |
| **Master+** (our control tier) | `CHALLENGER,GRANDMASTER,MASTER` |
| Platinum+ (page default) | `CHALLENGER,DIAMOND,EMERALD,GRANDMASTER,MASTER,PLATINUM` |

Sample sizes observed (3-day window, 2026-05-02 ~04:00 UTC):
- **Diamond+**: 543,904 games
- **Master+**: 135,816 games

Both massively above the 50-game `min_games` threshold we set.

## Region — IMPORTANT

**There is no `region` parameter on this API.** `cluster_id: 405` in the response
appears to be a fixed global cluster bucket (the same value comes back for both
Diamond+ and Master+ requests). The page also has no region selector.

**Conclusion: data is global, not NA-only.** This deviates from the original
spec ("美服 NA"). Surface this to the user — options:

1. **Accept global** (recommended): With 540k games over 3 days, the statistical
   power is overwhelming. Regional meta differences exist but for finding genuine
   "underrated" comps the global signal is fine and arguably more robust.
2. **Switch source**: tactics.tools or lolchess do support per-region filtering,
   but require auth (membership) for full data.

Decision pending user confirmation. Plan continues with global aggregation.

## Computed metrics

From `count` and `places`:

```python
play_rate     = count / sample_size                    # from filter_adjustment
avg_placement = sum((i+1) * places[i] for i in 0..7) / count
top4_rate     = sum(places[0:4]) / count
win_rate      = places[0] / count
```

Sanity check on `results[1]` (cluster 405000) at Diamond+:
- count = 2202, sample_size = 543904
- play_rate = 0.405%
- avg_placement = (1·293 + 2·363 + 3·377 + 4·364 + 5·279 + 6·223 + 7·182 + 8·121) / 2202 = 8581 / 2202 ≈ **3.90**
- top4_rate = (293+363+377+364)/2202 ≈ **63.4%**
- win_rate = 293/2202 ≈ **13.3%**

## Reproducible curl commands

```bash
# Comp definitions (call once per session)
curl 'https://api-hc.metatft.com/tft-comps-api/comps_data?queue=1100' \
  -H 'Accept: application/json' \
  -H 'Origin: https://www.metatft.com' \
  -H 'Referer: https://www.metatft.com/' \
  -H 'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'

# Diamond+ stats
curl 'https://api-hc.metatft.com/tft-comps-api/comps_stats?queue=1100&patch=current&days=3&rank=CHALLENGER,DIAMOND,GRANDMASTER,MASTER&permit_filter_adjustment=true' \
  -H 'Accept: application/json' \
  -H 'Origin: https://www.metatft.com' \
  -H 'Referer: https://www.metatft.com/' \
  -H 'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'

# Master+ stats
curl 'https://api-hc.metatft.com/tft-comps-api/comps_stats?queue=1100&patch=current&days=3&rank=CHALLENGER,GRANDMASTER,MASTER&permit_filter_adjustment=true' \
  -H 'Accept: application/json' \
  -H 'Origin: https://www.metatft.com' \
  -H 'Referer: https://www.metatft.com/' \
  -H 'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
```

`Origin` and `Referer` headers may not be strictly required (didn't test without
them), but mirroring browser headers is the safest default for keeping access.

## Patch detection

Bonus endpoint, useful for tagging snapshots:
```
GET https://api-hc.metatft.com/tft-stat-api/patch
```
Returns the current patch string. We embed this in every snapshot row so
trend calculations don't bleed across patches.
