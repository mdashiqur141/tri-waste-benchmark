"""Tests on the vendored real extract: EPA TRI Basic Data File, Texas, reporting year 2023."""
from pathlib import Path

import pandas as pd
import pytest

from tri_benchmark import (chemical_pareto, facility_table, flag_outliers, load_tri, manufacturing_only,
                           sector_benchmark, waste_hierarchy)
from tri_benchmark.core import PATHWAYS

DATA = Path(__file__).resolve().parents[1] / "data" / "tri_basic_2023_tx.csv.gz"


@pytest.fixture(scope="module")
def tri() -> pd.DataFrame:
    return load_tri(DATA)


@pytest.fixture(scope="module")
def mfg(tri) -> pd.DataFrame:
    return manufacturing_only(tri)


@pytest.fixture(scope="module")
def fac(mfg) -> pd.DataFrame:
    return facility_table(mfg)


def test_extract_shape(tri):
    assert len(tri) == 9_601
    assert tri["trifd"].nunique() == 1_989 and tri["chemical"].nunique() == 381
    assert set(tri["year"]) == {2023} and set(tri["state"]) == {"TX"}
    assert tri["form_type"].value_counts().to_dict() == {"R": 8_463, "A": 1_138}


def test_only_dioxins_are_reported_in_grams(tri):
    grams = tri[tri["reported_unit"] == "Grams"]
    assert len(grams) == 67
    assert set(grams["chemical"]) == {"Dioxin and dioxin-like compounds"}
    assert grams["released"].max() < 20        # pounds after conversion; would be ~8,450 if left in grams


def test_section_8_components_add_up_to_reported_production_waste(tri):
    total = tri[list(PATHWAYS)].sum(axis=1)
    assert (total - tri["production_waste"]).abs().max() < 0.01


def test_release_totals_add_up(tri):
    diff = tri["on_site_release_total"] + tri["off_site_release_total"] - tri["total_releases"]
    assert diff.abs().max() < 0.01


def test_form_a_certifications_carry_no_quantities(tri):
    a = tri[tri["form_type"] == "A"]
    assert (a["production_waste"] == 0).all() and (a["total_releases"] == 0).all()


def test_manufacturing_scope(mfg, fac):
    assert len(mfg) == 6_928 and len(fac) == 1_621
    assert mfg["primary_naics"].str[:2].isin(["31", "32", "33"]).all()


def test_hierarchy_headline_numbers(mfg):
    h = waste_hierarchy(mfg).iloc[0]
    assert h["production_waste"] / 1e6 == pytest.approx(4_064.0, abs=0.1)
    assert h["recycled_share"] == pytest.approx(0.205, abs=0.001)
    assert h["energy_recovery_share"] == pytest.approx(0.242, abs=0.001)
    assert h["treated_share"] == pytest.approx(0.517, abs=0.001)
    assert h["released_share"] == pytest.approx(0.035, abs=0.001)


def test_sector_and_facility_tables_conserve_totals(mfg, fac):
    sb = sector_benchmark(fac)
    overall = waste_hierarchy(mfg).iloc[0]
    for p in PATHWAYS:
        assert fac[p].sum() == pytest.approx(overall[p])
        assert sb[p].sum() == pytest.approx(overall[p])
    assert sb["facilities"].sum() == 1_621
    assert sb.index[0] == "Chemicals"
    assert sb.loc["Primary Metals", "recycled_share"] > 0.9      # metals are overwhelmingly recycled
    assert sb.loc["Chemicals", "released_share"] < 0.05


def test_releases_are_concentrated(fac):
    assert fac["released"].head(10).sum() / fac["released"].sum() == pytest.approx(0.416, abs=0.001)


def test_chemical_pareto_on_releases(mfg):
    par = chemical_pareto(mfg)
    assert par.index[0] == "Ammonia"
    assert int((par["cum_share"] - par["share"] < 0.8).sum()) == 21
    assert int((par["pounds"] > 0).sum()) == 264
    assert par["cum_share"].iloc[-1] == pytest.approx(1.0)


def test_carcinogen_releases_roll_up(mfg, fac):
    assert fac["carcinogen_released"].sum() == pytest.approx(mfg.loc[mfg["carcinogen"] == "YES", "released"].sum())


def test_outlier_flags(fac):
    fl = flag_outliers(fac)
    scored = fl["robust_z"].notna()
    assert int(scored.sum()) == 957
    assert fl.loc[scored, "primary_naics"].nunique() == 37
    hits = fl[fl["outlier"]]
    assert len(hits) == 3
    assert (hits["robust_z"] > 3.5).all() and (hits["released"] >= 1000).all() and (hits["peers"] >= 8).all()
    assert (hits["times_peer_median"] > 20).all()
    # a lower threshold can only flag more
    assert flag_outliers(fac, threshold=2.5)["outlier"].sum() >= 3
