"""
clean_data.py  --  builds the clean tables that all 3 Altair charts use.

Run from the repo root:
    pip install pandas pycountry
    python clean_data.py

Reads:
    data/snapshot/peeringdb_fac.csv
    data/snapshot/wb_population.csv
    data/country_regions.csv          (put your country_regions.csv here)

Writes to data/clean/:
    facilities_clean.csv     one row per facility (all rows kept; has_coords flags the ones with lat/lon)
    country_table.csv        one row per country (facility counts, population, facilities per million)
    facilities_by_year.csv   region x year (new + cumulative facilities)
"""

from pathlib import Path

import pandas as pd
import pycountry

SNAP = Path("data/snapshot")
OUT = Path("data/clean")
OUT.mkdir(parents=True, exist_ok=True)

POP_YEAR = 2024  # population year used for "per million" (change if you want a different year)

# keep_default_na=False is IMPORTANT: Namibia's country code is "NA",
# and pandas would otherwise read it as a missing value.
READ = dict(keep_default_na=False)

# ---------------------------------------------------------------- load
fac = pd.read_csv(SNAP / "peeringdb_fac.csv", low_memory=False, **READ)
pop = pd.read_csv(SNAP / "wb_population.csv", **READ)
cr = pd.read_csv("data/country_regions.csv", **READ)

# ---------------------------------------------------------------- full country names
# country_regions.csv uses formal ISO names ("Russian Federation", "Korea, Republic of").
# These overrides give the friendlier names people expect on a chart.
SHORT_NAMES = {
    "US": "United States", "GB": "United Kingdom", "RU": "Russia",
    "KR": "South Korea", "KP": "North Korea", "IR": "Iran", "VN": "Vietnam",
    "BO": "Bolivia", "VE": "Venezuela", "TZ": "Tanzania", "SY": "Syria",
    "MD": "Moldova", "CD": "DR Congo", "CG": "Republic of the Congo",
    "LA": "Laos", "TW": "Taiwan", "PS": "Palestine", "FM": "Micronesia",
    "MO": "Macao", "BN": "Brunei", "TR": "Turkey",
    "NL": "Netherlands", "BQ": "Caribbean Netherlands",
    "MF": "Saint Martin", "SX": "Sint Maarten",
}
cr["country_name"] = cr["name"]
for code, nice in SHORT_NAMES.items():
    cr.loc[cr["iso2"] == code, "country_name"] = nice


def numeric_id(iso2):
    """ISO numeric code (e.g. US -> 840). The Altair world map joins on this."""
    c = pycountry.countries.get(alpha_2=iso2)
    return int(c.numeric) if c else None


cr["numeric_id"] = cr["iso2"].map(numeric_id)

# ---------------------------------------------------------------- facilities
f = fac.rename(columns={
    "id": "facility_id",
    "name": "facility_name",
    "country": "country_code",
    "region_continent": "region",
    "net_count": "networks",
    "ix_count": "exchanges",
    "carrier_count": "carriers",
})

# coordinates: blank -> NaN, drop anything out of range, flag the rest
f["latitude"] = pd.to_numeric(f["latitude"], errors="coerce")
f["longitude"] = pd.to_numeric(f["longitude"], errors="coerce")
bad = (f["latitude"].abs() > 90) | (f["longitude"].abs() > 180)
f.loc[bad, ["latitude", "longitude"]] = float("nan")
f["has_coords"] = f["latitude"].notna() & f["longitude"].notna()

# region: 26 facilities have a blank region.
# 1) fill from other facilities in the same country, 2) manual list for the rest.
REGION_FIX = {
    "SX": "North America", "CW": "North America", "BQ": "North America",
    "MF": "North America", "BL": "North America", "GP": "North America",
    "MQ": "North America", "GF": "South America", "GU": "Asia Pacific",
    "MP": "Asia Pacific", "MO": "Asia Pacific", "PS": "Middle East",
    "IM": "Europe", "SS": "Africa", "NC": "Asia Pacific", "AQ": "Other",
}
f["region"] = f["region"].replace("", pd.NA)
country_region = f.dropna(subset=["region"]).groupby("country_code")["region"].first()
f["region"] = f["region"].fillna(f["country_code"].map(country_region))
f["region"] = f["region"].fillna(f["country_code"].map(REGION_FIX))
assert f["region"].notna().all(), "some facilities still have no region"

# every country should map to exactly one region (promised in the proposal)
assert f.groupby("country_code")["region"].nunique().max() == 1

# country names + year the record was added to PeeringDB
f = f.merge(cr[["iso2", "country_name"]], left_on="country_code", right_on="iso2", how="left")
f["year_added"] = pd.to_datetime(f["created"], errors="coerce", utc=True).dt.year

fac_clean = f[[
    "facility_id", "facility_name", "org_name", "city", "country_code",
    "country_name", "region", "latitude", "longitude", "has_coords",
    "networks", "exchanges", "carriers", "year_added",
]]
fac_clean.to_csv(OUT / "facilities_clean.csv", index=False)

# ---------------------------------------------------------------- country table
# Start from ALL countries so countries with 0 facilities show up as 0
# (not as "no data") and countries with no population are flagged, not dropped.
by_country = f.groupby("country_code").agg(
    facilities=("facility_id", "count"),
    networks=("networks", "sum"),      # network connections, summed over facilities
    exchanges=("exchanges", "sum"),
    carriers=("carriers", "sum"),
)

c = cr[["iso2", "iso3", "numeric_id", "country_name"]].rename(columns={"iso2": "country_code"})
c = c.merge(by_country, left_on="country_code", right_index=True, how="left")
for col in ["facilities", "networks", "exchanges", "carriers"]:
    c[col] = c[col].fillna(0).astype(int)
c["region"] = c["country_code"].map(country_region).fillna(c["country_code"].map(REGION_FIX))
c["region"] = c["region"].fillna("No facilities listed")

p = pop[pop["year"].astype(int) == POP_YEAR][["iso2", "population"]]
c = c.merge(p, left_on="country_code", right_on="iso2", how="left").drop(columns="iso2")
c["population"] = pd.to_numeric(c["population"], errors="coerce")
c["pop_missing"] = c["population"].isna()
c["fac_per_million"] = c["facilities"] / c["population"] * 1_000_000
c.to_csv(OUT / "country_table.csv", index=False)

# ---------------------------------------------------------------- facilities by year
years = range(int(f["year_added"].min()), int(f["year_added"].max()) + 1)
new = (f.groupby(["region", "year_added"]).size()
         .unstack(fill_value=0)
         .reindex(columns=years, fill_value=0))
ts = new.stack().rename("new_facilities").reset_index()
ts.columns = ["region", "year", "new_facilities"]
ts = ts.sort_values(["region", "year"])
ts["cumulative_facilities"] = ts.groupby("region")["new_facilities"].cumsum()
ts.to_csv(OUT / "facilities_by_year.csv", index=False)

# ---------------------------------------------------------------- quick report
print(f"facilities_clean.csv   : {len(fac_clean)} rows, {fac_clean.shape[1]} columns")
print(f"   with coordinates    : {int(fac_clean['has_coords'].sum())}")
print(f"country_table.csv      : {len(c)} countries, {int(c['pop_missing'].sum())} without population")
print(f"   countries w/ facilities: {int((c['facilities'] > 0).sum())}")
print(f"   missing numeric id  : {int(c['numeric_id'].isna().sum())}")
print(f"facilities_by_year.csv : {len(ts)} rows")
print("Top 5 countries:")
print(c.nlargest(5, "facilities")[["country_name", "facilities", "fac_per_million"]].to_string(index=False))
