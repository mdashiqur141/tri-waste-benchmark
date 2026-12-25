"""Logic tests on a small hand-written fixture (not real data)."""
import numpy as np
import pandas as pd
import pytest

from tri_benchmark import (chemical_pareto, facility_table, flag_outliers, load_tri, manufacturing_only,
                           sector_benchmark, waste_hierarchy)
from tri_benchmark.core import GRAMS_PER_POUND, PATHWAYS, QUANTITY_COLS, robust_z

BASE = {"year": 2023, "city": "X", "county": "Y", "state": "TX", "parent_company": "", "federal_facility": "NO",
        "industry_sector_code": "325", "cas": "0", "pbt": "NO", "pfas": "NO", "form_type": "R",
        "s8_9_production_ratio": 1.0}


def _row(trifd, sector, naics, chemical, unit="Pounds", carcinogen="NO", **qty):
    r = {**BASE, "trifd": trifd, "facility_name": f"Plant {trifd}", "industry_sector": sector,
         "primary_naics": naics, "chemical": chemical, "unit_of_measure": unit, "carcinogen": carcinogen}
    r.update({c: 0.0 for c in QUANTITY_COLS})
    r.update(qty)
    return r


@pytest.fixture
def tri(tmp_path) -> pd.DataFrame:
    rows = [
        _row("F1", "Chemicals", "325199", "Ammonia", s8_4_recycling_onsite=60, s8_1b_onsite_other=40),
        _row("F1", "Chemicals", "325199", "Benzene", carcinogen="YES", s8_6_treatment_onsite=90,
             s8_1a_onsite_contained=5, s8_1d_offsite_other=5),
        _row("F2", "Food", "311511", "Ammonia", s8_2_energy_recovery_onsite=50, s8_3_energy_recovery_offsite=50),
        _row("F3", "Utilities", "221112", "Mercury", s8_1b_onsite_other=200),
        _row("F2", "Food", "311511", "Dioxin", unit="Grams", s8_1b_onsite_other=GRAMS_PER_POUND * 2),
    ]
    path = tmp_path / "tri.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return load_tri(path)


def test_load_converts_grams_to_pounds(tri):
    dioxin = tri[tri["chemical"] == "Dioxin"].iloc[0]
    assert dioxin["released"] == pytest.approx(2.0)
    assert dioxin["reported_unit"] == "Grams" and (tri["unit_of_measure"] == "Pounds").all()


def test_load_rejects_unknown_units(tmp_path):
    f = tmp_path / "bad.csv"
    pd.DataFrame([_row("F1", "Chemicals", "325199", "Ammonia", unit="Kilograms")]).to_csv(f, index=False)
    with pytest.raises(ValueError):
        load_tri(f)


def test_pathway_sums_per_row(tri):
    benzene = tri[tri["chemical"] == "Benzene"].iloc[0]
    assert (benzene["treated"], benzene["released"], benzene["recycled"]) == (90, 10, 0)


def test_waste_hierarchy_overall(tri):
    h = waste_hierarchy(tri).iloc[0]
    # recycled 60, energy 100, treated 90, released 40 + 10 + 200 + 2 = 252 -> total 502
    assert h["production_waste"] == pytest.approx(502)
    assert h["released_share"] == pytest.approx(252 / 502)
    assert sum(h[f"{p}_share"] for p in PATHWAYS) == pytest.approx(1.0)


def test_waste_hierarchy_grouped(tri):
    h = waste_hierarchy(tri, "industry_sector")
    assert h.loc["Chemicals", "production_waste"] == 200 and h.loc["Utilities", "production_waste"] == 200
    assert h.loc["Food", "energy_recovery_share"] == pytest.approx(100 / 102)
    assert h.loc["Utilities", "released_share"] == 1.0


def test_manufacturing_only(tri):
    m = manufacturing_only(tri)
    assert set(m["trifd"]) == {"F1", "F2"} and len(m) == 4


def test_facility_table(tri):
    fac = facility_table(tri)
    assert fac.index[0] == "F3"                            # largest release, 200 lb
    f1 = fac.loc["F1"]
    assert (f1["chemicals"], f1["forms"], f1["production_waste"]) == (2, 2, 200)
    assert f1["released"] == 50 and f1["carcinogen_released"] == 10
    assert fac.loc["F2", "carcinogen_released"] == 0


def test_sector_benchmark(tri):
    sb = sector_benchmark(facility_table(tri))
    assert sb.loc["Chemicals", "facilities"] == 1 and sb["facilities"].sum() == 3
    assert sb.loc["Utilities", "top_facility_share_of_released"] == 1.0
    assert sb.loc["Food", "median_released"] == pytest.approx(2.0)


def test_chemical_pareto(tri):
    par = chemical_pareto(tri)
    assert par.index.tolist()[:2] == ["Mercury", "Ammonia"]          # 200 lb, 40 lb
    assert par.loc["Mercury", "share"] == pytest.approx(200 / 252)
    assert par["cum_share"].iloc[-1] == pytest.approx(1.0)
    assert par.loc["Ammonia", "facilities"] == 2
    with pytest.raises(ValueError):
        chemical_pareto(tri, "nonsense")


def test_robust_z_hand_computed():
    z = robust_z(pd.Series([1.0, 2.0, 3.0, 4.0, 100.0]))
    # median 3, absolute deviations 2,1,0,1,97 -> MAD 1 -> 0.6745 * 97
    assert z.iloc[-1] == pytest.approx(65.4265)
    assert z.iloc[2] == 0
    assert robust_z(pd.Series([5.0, 5.0, 5.0])).isna().all()        # MAD zero -> undefined


def _fac(values, naics="325199"):
    return pd.DataFrame({"released": values, "primary_naics": naics},
                        index=[f"F{i}" for i in range(len(values))])


def test_flag_outliers_flags_only_the_extreme_peer():
    fl = flag_outliers(_fac([100, 110, 120, 130, 140, 150, 160, 1_000_000]))
    assert fl["outlier"].sum() == 1 and fl.index[0] == "F7"
    assert fl.loc["F7", "peers"] == 8
    assert fl.loc["F7", "times_peer_median"] == pytest.approx(1_000_000 / 135)


def test_flag_outliers_needs_enough_peers():
    fl = flag_outliers(_fac([100, 110, 120, 1_000_000]))
    assert fl["robust_z"].isna().all() and not fl["outlier"].any()


def test_flag_outliers_ignores_zero_reporters_and_trivial_amounts():
    # near-zero peers: 500 lb has a huge score but is below the 1,000 lb floor
    fl = flag_outliers(_fac([0, 0.1, 0.11, 0.12, 0.13, 0.14, 0.15, 0.16, 500]))
    assert fl.loc["F8", "robust_z"] > 3.5 and not fl.loc["F8", "outlier"]
    assert np.isnan(fl.loc["F0", "robust_z"])                       # zero release is not scored
    assert flag_outliers(_fac([0, 0.1, 0.11, 0.12, 0.13, 0.14, 0.15, 0.16, 500]), min_pounds=100).loc["F8", "outlier"]
