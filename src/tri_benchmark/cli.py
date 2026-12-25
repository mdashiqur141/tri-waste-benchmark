"""Command line interface: ``python -m tri_benchmark {summary,sectors,facilities,chemicals,outliers}``."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .core import (PATHWAYS, chemical_pareto, facility_table, flag_outliers, load_tri, manufacturing_only,
                   sector_benchmark, waste_hierarchy)

SHARES = [f"{p}_share" for p in PATHWAYS]


def _load(a: argparse.Namespace) -> pd.DataFrame:
    df = load_tri(a.data)
    return df if a.all_sectors else manufacturing_only(df)


def _save(df: pd.DataFrame, out: str | None) -> None:
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out)
        print(f"\nwritten: {out}")


def _mlb(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Show pound columns in million pounds."""
    v = df.copy()
    v[cols] = (v[cols] / 1e6).round(3)
    return v


def cmd_summary(a: argparse.Namespace) -> int:
    df = _load(a)
    scope = "all reporting sectors" if a.all_sectors else "manufacturing (NAICS 31-33)"
    print(f"scope: {scope}")
    print(f"forms: {len(df):,}  facilities: {df['trifd'].nunique():,}  chemicals: {df['chemical'].nunique():,}")
    print(f"Form A certifications (no quantities reported): {(df['form_type'] == 'A').sum():,}")
    h = waste_hierarchy(df).iloc[0]
    print(f"\nproduction-related waste: {h['production_waste'] / 1e6:,.1f} million lb")
    for p in PATHWAYS:
        print(f"  {p:<16}{h[p] / 1e6:>10,.1f} million lb  {h[p + '_share']:>6.1%}")
    par = chemical_pareto(df)
    n80 = int((par["cum_share"] - par["share"] < 0.8).sum())
    print(f"\nchemicals making up 80% of releases: {n80} of {int((par['pounds'] > 0).sum())}")
    fac = facility_table(df)
    top = fac["released"].head(10).sum() / fac["released"].sum()
    print(f"ten largest releasing facilities: {top:.1%} of releases")
    fl = flag_outliers(fac, threshold=a.threshold)
    print(f"facilities flagged as high outliers among same-NAICS peers: {int(fl['outlier'].sum())} "
          f"of {int(fl['robust_z'].notna().sum())} scored")
    return 0


def cmd_sectors(a: argparse.Namespace) -> int:
    tab = sector_benchmark(facility_table(_load(a)))
    pd.set_option("display.width", 250)
    cols = ["facilities", "production_waste", "released", *SHARES, "median_released", "p90_released",
            "top_facility_share_of_released"]
    print(_mlb(tab[cols], ["production_waste", "released"]).round(3).head(a.top).to_string())
    _save(tab, a.out)
    return 0


def cmd_facilities(a: argparse.Namespace) -> int:
    fac = facility_table(_load(a))
    pd.set_option("display.width", 250, "display.max_colwidth", 40)
    cols = ["facility_name", "city", "industry_sector", "chemicals", "production_waste", "released",
            "released_share", "recycled_share"]
    print(_mlb(fac[cols], ["production_waste", "released"]).round(3).head(a.top).to_string())
    _save(fac, a.out)
    return 0


def cmd_chemicals(a: argparse.Namespace) -> int:
    par = chemical_pareto(_load(a), a.measure)
    pd.set_option("display.width", 250, "display.max_colwidth", 45)
    print(_mlb(par, ["pounds"]).rename(columns={"pounds": "million_lb"}).round(3).head(a.top).to_string())
    _save(par, a.out)
    return 0


def cmd_outliers(a: argparse.Namespace) -> int:
    fl = flag_outliers(facility_table(_load(a)), threshold=a.threshold)
    hits = fl[fl["outlier"]]
    pd.set_option("display.width", 250, "display.max_colwidth", 40)
    print(f"{len(hits)} facilities above the threshold {a.threshold} (of {int(fl['robust_z'].notna().sum())} scored)")
    cols = ["facility_name", "city", "primary_naics", "peers", "released", "peer_median", "times_peer_median",
            "robust_z"]
    print(hits[cols].round(2).head(a.top).to_string())
    _save(fl, a.out)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tri_benchmark", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("summary", cmd_summary), ("sectors", cmd_sectors), ("facilities", cmd_facilities),
                     ("chemicals", cmd_chemicals), ("outliers", cmd_outliers)):
        p = sub.add_parser(name)
        p.add_argument("--data", default="data/tri_basic_2023_tx.csv.gz")
        p.add_argument("--all-sectors", action="store_true", help="include non-manufacturing reporters")
        p.add_argument("--top", type=int, default=15)
        p.add_argument("--threshold", type=float, default=3.5, help="modified z-score cut-off")
        p.add_argument("--measure", default="released", choices=[*PATHWAYS, "production_waste"])
        p.add_argument("--out")
        p.set_defaults(fn=fn)
    a = ap.parse_args(argv)
    return a.fn(a)
