"""Re-create ``data/tri_basic_<year>_<state>.csv.gz`` from the EPA TRI Basic Data File.

Source: US EPA, Toxics Release Inventory (TRI) Basic Data Files (public domain),
https://www.epa.gov/toxics-release-inventory-tri-program/tri-basic-data-files-calendar-years-1987-present

Usage:  python scripts/fetch_data.py [--year 2023] [--state TX] [--out data]
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
from pathlib import Path

import pandas as pd
import requests

URL = "https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{year}_{state}/csv"

# original header (without its "12. " style number prefix) -> name used in this project
KEEP = {
    "YEAR": "year", "TRIFD": "trifd", "FACILITY NAME": "facility_name", "CITY": "city", "COUNTY": "county",
    "ST": "state", "STANDARD PARENT CO NAME": "parent_company", "FEDERAL FACILITY": "federal_facility",
    "INDUSTRY SECTOR CODE": "industry_sector_code", "INDUSTRY SECTOR": "industry_sector",
    "PRIMARY NAICS": "primary_naics", "CHEMICAL": "chemical", "CAS#": "cas", "CARCINOGEN": "carcinogen",
    "PBT": "pbt", "PFAS": "pfas", "FORM TYPE": "form_type", "UNIT OF MEASURE": "unit_of_measure",
    "5.1 - FUGITIVE AIR": "fugitive_air", "5.2 - STACK AIR": "stack_air", "5.3 - WATER": "water",
    "ON-SITE RELEASE TOTAL": "on_site_release_total", "OFF-SITE RELEASE TOTAL": "off_site_release_total",
    "TOTAL RELEASES": "total_releases",
    "8.1A - ON-SITE CONTAINED": "s8_1a_onsite_contained", "8.1B - ON-SITE OTHER": "s8_1b_onsite_other",
    "8.1C - OFF-SITE CONTAIN": "s8_1c_offsite_contained", "8.1D - OFF-SITE OTHER R": "s8_1d_offsite_other",
    "8.2 - ENERGY RECOVER ON": "s8_2_energy_recovery_onsite", "8.3 - ENERGY RECOVER OF": "s8_3_energy_recovery_offsite",
    "8.4 - RECYCLING ON SITE": "s8_4_recycling_onsite", "8.5 - RECYCLING OFF SIT": "s8_5_recycling_offsite",
    "8.6 - TREATMENT ON SITE": "s8_6_treatment_onsite", "8.7 - TREATMENT OFF SITE": "s8_7_treatment_offsite",
    "PRODUCTION WSTE (8.1-8.7)": "production_waste", "8.8 - ONE-TIME RELEASE": "s8_8_one_time_release",
    "8.9 - PRODUCTION RATIO": "s8_9_production_ratio",
}


def strip_prefix(col: str) -> str:
    """'37. CHEMICAL' -> 'CHEMICAL'."""
    head, sep, tail = col.partition(". ")
    return tail if sep and head.isdigit() else col


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=2023)
    ap.add_argument("--state", default="TX")
    ap.add_argument("--out", default="data")
    a = ap.parse_args()

    r = requests.get(URL.format(year=a.year, state=a.state), headers={"User-Agent": "data-fetch/1.0"}, timeout=600)
    r.raise_for_status()
    print("source csv sha256:", hashlib.sha256(r.content).hexdigest(), f"({len(r.content)} bytes)")

    raw = pd.read_csv(io.BytesIO(r.content), low_memory=False, dtype={"9. ZIP": str})
    raw.columns = [strip_prefix(c) for c in raw.columns]
    df = raw[list(KEEP)].rename(columns=KEEP)

    dest = Path(a.out) / f"tri_basic_{a.year}_{a.state.lower()}.csv.gz"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
        gz.write(df.to_csv(index=False, lineterminator="\n").encode("utf-8"))
    print(f"{dest}: {len(df)} rows x {df.shape[1]} columns (source had {raw.shape[1]} columns)")
    print("extract sha256:", hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
