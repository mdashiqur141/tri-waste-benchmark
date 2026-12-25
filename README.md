# tri-waste-benchmark

Compares industrial facilities on what happens to their chemical waste. Using the US EPA
Toxics Release Inventory (TRI), it shows for a facility, an industry or a whole state how
much production-related waste is recycled, burned for energy, treated, or released; which
chemicals dominate; and which facilities release far more than peers in the same industry.
It is meant for plant environmental managers, sustainability analysts and researchers who
want a quick, repeatable benchmark from public data.

## Data

**EPA TRI Basic Data File, Texas, reporting year 2023** (public domain): 9,601 chemical
reports from 1,989 facilities covering 381 chemicals. The repository includes a trimmed
copy (all rows, 37 of 127 columns). See [data/SOURCE.md](data/SOURCE.md) for the exact
columns and checksums. `scripts/fetch_data.py --year YYYY --state XX` fetches any other
state or year.

## Method

| Step | What is computed |
|---|---|
| Units | Dioxin and dioxin-like compounds are reported in grams and converted to pounds (67 rows); everything else is already in pounds. |
| Waste hierarchy | Form R section 8: recycled (8.4 + 8.5), energy recovery (8.2 + 8.3), treated (8.6 + 8.7), disposed of or released (8.1a to 8.1d). Their sum is production-related waste. Shares are pooled pounds, not averages of facility shares. |
| Scope | Manufacturing only by default (primary NAICS 31 to 33); `--all-sectors` includes utilities, waste handlers, terminals and others. |
| Sector benchmark | Per TRI industry sector: facilities, totals, pathway shares, median and 90th percentile of facility releases, and the largest facility's share of the sector's releases. |
| Chemical Pareto | Chemicals ranked by pounds with cumulative share. |
| Outlier flag | Modified z-score, 0.6745 x (x - median) / MAD, on log10 of released pounds among facilities with the same 6-digit NAICS code. A facility is flagged above 3.5 if it released at least 1,000 lb. Codes with fewer than 8 facilities reporting a release are not scored. |

## Quick start

```bash
python -m pip install -e ".[dev]"

python -m tri_benchmark summary
python -m tri_benchmark sectors    --top 12
python -m tri_benchmark facilities --top 10 --out out/facilities.csv
python -m tri_benchmark chemicals  --measure released
python -m tri_benchmark outliers   --threshold 3.5
python -m tri_benchmark summary --all-sectors

python -m pytest -q                              # 25 tests, no network needed

# optional: fetch another state or year
python -m pip install -e ".[fetch]"
python scripts/fetch_data.py --year 2023 --state TX
```

## Results on the real data

Run of 2026-12-25, Texas 2023, manufacturing facilities (6,928 reports, 1,621 facilities,
309 chemicals; 693 of the reports are Form A certifications without quantities).

**What happens to production-related waste (4,064.0 million lb)**

| Pathway | Million lb | Share |
|---|---|---|
| Recycled | 833.3 | 20.5% |
| Energy recovery | 984.9 | 24.2% |
| Treated | 2,102.6 | 51.7% |
| Disposed of or released | 143.4 | 3.5% |

**Sectors with the largest releases**

| Sector | Facilities | Waste (M lb) | Released (M lb) | Recycled | Energy | Treated | Released | Largest facility's share of sector releases |
|---|---|---|---|---|---|---|---|---|
| Chemicals | 437 | 3,455.4 | 89.7 | 17.2% | 24.2% | 56.1% | 2.6% | 20.5% |
| Petroleum | 115 | 262.9 | 23.9 | 6.1% | 54.3% | 30.5% | 9.1% | 28.4% |
| Food | 86 | 31.6 | 7.7 | 0.6% | 0.0% | 75.2% | 24.3% | 23.3% |
| Paper | 8 | 37.6 | 5.3 | 0.0% | 2.0% | 83.8% | 14.2% | 52.7% |
| Fabricated metals | 204 | 40.0 | 3.9 | 81.3% | 0.8% | 8.2% | 9.7% | 11.2% |
| Primary metals | 78 | 157.1 | 3.0 | 97.1% | 0.1% | 0.9% | 1.9% | 41.0% |
| Nonmetallic mineral products | 318 | 4.5 | 2.2 | 26.4% | 0.0% | 25.4% | 48.2% | 17.2% |

Other findings from the same run:

- Chemicals manufacturing produces 85% of the waste and 63% of the releases, but releases
  only 2.6% of its waste. Metals sectors recycle 81% to 97% of theirs.
- 21 of 264 released chemicals account for 80% of released pounds. The largest are ammonia
  (14.2%), nitrate compounds (12.2%) and methanol (7.4%).
- The ten largest releasing facilities account for 41.6% of all manufacturing releases.
- Outlier screen: 957 of the 1,348 facilities with a release could be scored (37 of 210
  NAICS codes have at least 8 such facilities). **3 were flagged** at threshold 3.5:

| Facility | City | NAICS | Peers | Released (lb) | Peer median (lb) | Score |
|---|---|---|---|---|---|---|
| Saint-Gobain NorPro | Bryan | 327999 | 13 | 3,407 | 0.52 | 7.58 |
| Daisy Brand | Garland | 311511 | 9 | 124,053 | 4,775 | 3.79 |
| INEOS Nitriles USA, Green Lake Plant | Port Lavaca | 325998 | 53 | 17,877,555 | 3,092 | 3.72 |

With all reporting sectors included, production-related waste is 4,406.8 million lb with
6.2% released, and 8 of 1,249 scored facilities are flagged.

A flag means "reports much more than same-code peers", nothing more. TRI quantities are
legally reported and largely permitted; a large facility will naturally release more than a
small one, and the first flagged case is large only relative to peers that report almost
nothing.

## Limitations

- No production volume in TRI, so the comparison is in absolute pounds and cannot tell a
  large efficient plant from a small wasteful one. Normalising by output needs outside data.
- Pounds are not risk. A pound of ammonia and a pound of a dioxin are counted the same;
  the tool does not weight by toxicity (EPA's RSEI model does that).
- Data is self-reported, partly estimated, and covers only listed chemicals at facilities
  above the reporting thresholds. Form A filers report no quantities and count as zero.
- "Released" here is section 8.1 (disposal or other releases related to production). It is
  close to, but not the same as, the "total releases" column, which also includes one-time
  events (275.3 against 276.8 million lb for all Texas reports).
- The outlier screen compares facilities sharing a 6-digit NAICS code, which is still a
  rough peer group; 29% of releasing facilities have too few peers to be scored. On a log
  scale with a 3.5 cut-off the screen is conservative by design.
- One state and one year. No trend analysis and no check against EPA's own published
  summaries has been done.

## Development note

The initial version of this project was written with AI assistance (Claude, Anthropic)
in December 2026. Review the code and results before relying on them.
