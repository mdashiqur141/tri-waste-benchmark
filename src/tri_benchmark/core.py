"""Waste-management hierarchy, sector benchmarks, chemical Pareto and outlier flags for TRI data.

TRI Form R section 8 splits each chemical's production-related waste into:
  8.1a-d  disposed of or otherwise released (on- and off-site)
  8.2-8.3 burned for energy recovery
  8.4-8.5 recycled
  8.6-8.7 treated (destroyed)
The waste management hierarchy prefers recycling over energy recovery over treatment
over disposal/release.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

GRAMS_PER_POUND = 453.59237
PATHWAYS: dict[str, list[str]] = {
    "recycled": ["s8_4_recycling_onsite", "s8_5_recycling_offsite"],
    "energy_recovery": ["s8_2_energy_recovery_onsite", "s8_3_energy_recovery_offsite"],
    "treated": ["s8_6_treatment_onsite", "s8_7_treatment_offsite"],
    "released": ["s8_1a_onsite_contained", "s8_1b_onsite_other", "s8_1c_offsite_contained",
                 "s8_1d_offsite_other"],
}
QUANTITY_COLS = sorted({c for cols in PATHWAYS.values() for c in cols} | {
    "fugitive_air", "stack_air", "water", "on_site_release_total", "off_site_release_total",
    "total_releases", "production_waste", "s8_8_one_time_release"})
MANUFACTURING_NAICS = ("31", "32", "33")


def load_tri(path: str | Path) -> pd.DataFrame:
    """Read the trimmed TRI extract and return quantities in pounds.

    Dioxin and dioxin-like compounds are reported in grams; they are converted to pounds so
    that all rows share one unit. Four pathway totals (``recycled``, ``energy_recovery``,
    ``treated``, ``released``) are added per row.
    """
    df = pd.read_csv(path, dtype={"primary_naics": str, "industry_sector_code": str, "trifd": str, "cas": str})
    units = set(df["unit_of_measure"].unique())
    if not units <= {"Pounds", "Grams"}:
        raise ValueError(f"unexpected units: {units - {'Pounds', 'Grams'}}")
    grams = df["unit_of_measure"] == "Grams"
    qty = df[QUANTITY_COLS].astype(float)
    qty[grams] = qty[grams] / GRAMS_PER_POUND
    df[QUANTITY_COLS] = qty
    df["reported_unit"] = df["unit_of_measure"]
    df["unit_of_measure"] = "Pounds"
    for name, cols in PATHWAYS.items():
        df[name] = df[cols].sum(axis=1)
    return df


def manufacturing_only(df: pd.DataFrame) -> pd.DataFrame:
    """Keep rows whose primary NAICS code is in manufacturing (sectors 31-33)."""
    return df[df["primary_naics"].str[:2].isin(MANUFACTURING_NAICS)]


def _with_shares(tab: pd.DataFrame) -> pd.DataFrame:
    total = tab[list(PATHWAYS)].sum(axis=1)
    tab["production_waste"] = total
    for name in PATHWAYS:
        tab[f"{name}_share"] = (tab[name] / total).where(total > 0)
    return tab


def waste_hierarchy(df: pd.DataFrame, by: str | list[str] | None = None) -> pd.DataFrame:
    """Pounds and share of production-related waste per pathway, overall or grouped by ``by``."""
    if by is None:
        tab = df[list(PATHWAYS)].sum().to_frame("all").T
    else:
        tab = df.groupby(by)[list(PATHWAYS)].sum()
    return _with_shares(tab).sort_values("production_waste", ascending=False)


def facility_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per facility (TRI facility ID) with pathway totals, shares and chemical counts.

    A facility is assigned the sector and NAICS code of its first form in the file; a few
    facilities report forms under more than one sector, so sector totals built from this
    table can differ slightly from ``waste_hierarchy(df, "industry_sector")``.
    """
    g = df.groupby("trifd")
    tab = g[list(PATHWAYS)].sum()
    info = g.agg(facility_name=("facility_name", "first"), city=("city", "first"), county=("county", "first"),
                 industry_sector=("industry_sector", "first"), primary_naics=("primary_naics", "first"),
                 chemicals=("chemical", "nunique"), forms=("chemical", "size"))
    carc = df[df["carcinogen"] == "YES"].groupby("trifd")["released"].sum().rename("carcinogen_released")
    tab = info.join(_with_shares(tab)).join(carc)
    tab["carcinogen_released"] = tab["carcinogen_released"].fillna(0.0)
    return tab.sort_values("released", ascending=False)


def sector_benchmark(fac: pd.DataFrame) -> pd.DataFrame:
    """Per industry sector: facility count, totals, pooled pathway shares and release percentiles."""
    g = fac.groupby("industry_sector")
    tab = g[list(PATHWAYS)].sum()
    tab = _with_shares(tab)
    tab.insert(0, "facilities", g.size())
    tab["median_released"] = g["released"].median()
    tab["p90_released"] = g["released"].quantile(0.90)
    tab["top_facility_share_of_released"] = (g["released"].max() / g["released"].sum()).where(g["released"].sum() > 0)
    return tab.sort_values("released", ascending=False)


def chemical_pareto(df: pd.DataFrame, measure: str = "released") -> pd.DataFrame:
    """Chemicals ranked by ``measure`` with share and cumulative share."""
    if measure not in list(PATHWAYS) + ["production_waste"]:
        raise ValueError(f"unknown measure: {measure}")
    tab = df.groupby("chemical").agg(pounds=(measure, "sum"), facilities=("trifd", "nunique"),
                                     carcinogen=("carcinogen", "first"), pbt=("pbt", "first"))
    tab = tab.sort_values("pounds", ascending=False)
    total = tab["pounds"].sum()
    tab["share"] = tab["pounds"] / total if total > 0 else np.nan
    tab["cum_share"] = tab["share"].cumsum()
    return tab


def robust_z(values: pd.Series) -> pd.Series:
    """Modified z-score (Iglewicz-Hoaglin): 0.6745 * (x - median) / MAD. NaN when MAD is zero."""
    med = values.median()
    mad = (values - med).abs().median()
    if mad == 0:
        return pd.Series(np.nan, index=values.index)
    return 0.6745 * (values - med) / mad


def flag_outliers(fac: pd.DataFrame, value: str = "released", group: str = "primary_naics",
                  threshold: float = 3.5, min_group: int = 8, min_pounds: float = 1000.0) -> pd.DataFrame:
    """Flag facilities whose ``value`` is unusually high compared with their peers.

    Peers are facilities with the same ``group`` value (default: 6-digit primary NAICS code;
    the broad TRI industry sectors mix very different processes). The modified z-score is
    computed on log10(pounds) among peers reporting a positive amount, because quantities
    are heavily right-skewed. Groups with fewer than ``min_group`` such facilities are not
    scored. A facility is flagged when its score exceeds ``threshold`` (3.5 is the usual
    cut-off) and its amount is at least ``min_pounds``, so that trivial quantities are not
    flagged for being large relative to near-zero peers.
    """
    out = fac.copy()
    out["robust_z"] = np.nan
    out["peers"] = 0
    pos = out[out[value] > 0]
    for _, g in pos.groupby(group):
        out.loc[g.index, "peers"] = len(g)
        if len(g) >= min_group:
            out.loc[g.index, "robust_z"] = robust_z(np.log10(g[value]))
    out["peer_median"] = out[group].map(pos.groupby(group)[value].median())
    out["times_peer_median"] = out[value] / out["peer_median"]
    out["outlier"] = (out["robust_z"] > threshold) & (out[value] >= min_pounds)
    return out.sort_values("robust_z", ascending=False)
