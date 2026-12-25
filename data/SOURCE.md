# Data source

| | |
|---|---|
| Dataset | Toxics Release Inventory (TRI) Basic Data File, Texas, reporting year 2023 |
| Publisher | US Environmental Protection Agency |
| Landing page | https://www.epa.gov/toxics-release-inventory-tri-program/tri-basic-data-files-calendar-years-1987-present |
| URL | https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/2023_TX/csv |
| Licence | Work of the US federal government; no copyright restrictions in the United States |
| Retrieved | 2026-12-25 |
| Source file SHA-256 | `f9c1f16242733d7fd7561100c7a5bae860e013b13b9bc938a1727c26e5ab923b` (7,652,786 bytes, 9,601 rows x 127 columns) |

Each row is one chemical reported by one facility for the year (TRI Form R, or the
shorter Form A certification, which carries no quantities). Quantities are self-reported
by facilities under section 313 of the Emergency Planning and Community Right-to-Know Act.

## How `tri_basic_2023_tx.csv.gz` was derived

`scripts/fetch_data.py` keeps all 9,601 rows and 37 of the 127 columns, and renames them
(the original headers carry a number prefix such as `37. CHEMICAL`). No values are changed;
unit conversion happens at load time in the package, not in the file.

Kept: year, TRI facility ID, facility name, city, county, state, standard parent company
name, federal facility flag, industry sector code and name, primary NAICS code, chemical
name, CAS number, carcinogen / PBT / PFAS flags, form type, unit of measure, fugitive air,
stack air and water releases, on-site / off-site / total releases, section 8.1a to 8.7
quantities, total production-related waste, one-time release (8.8) and production ratio (8.9).

Dropped: street address, ZIP, coordinates, tribal fields, parent company identifiers,
SIC codes, secondary NAICS codes, document control number, and the detailed section 5 and 6
disposal and transfer breakdowns.

| File | Rows | SHA-256 |
|---|---|---|
| `tri_basic_2023_tx.csv.gz` | 9,601 | `128474006d800ab195039735cd415182aeafa4c0451e6addd26411b8fe53bdf7` |

EPA revises TRI data as facilities submit corrections, so a later download can differ.
