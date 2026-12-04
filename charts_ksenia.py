"""
charts_ksenia.py  --  3 Altair charts for "The Geography of the Internet".

Run from the repo root AFTER clean_data.py:
    pip install altair pandas
    python charts_ksenia.py

Writes 3 standalone HTML files to charts/ (open them in a browser):
    chart1_top_countries.html   bar chart, colored by region      (interactive: dropdown + legend click + tooltip)
    chart2_density_map.html     choropleth, facilities per million (tooltip)
    chart3_growth_by_region.html line chart over time              (interactive: legend click + tooltip)
"""

from pathlib import Path

import altair as alt
import pandas as pd

CLEAN = Path("data/clean")
OUT = Path("charts")
OUT.mkdir(exist_ok=True)

WORLD_URL = "https://cdn.jsdelivr.net/npm/vega-datasets@v1.29.0/data/world-110m.json"

# ---------------------------------------------------------------- shared look
# One color per region, used in charts 1 and 3 so the figures match.
REGIONS = ["Europe", "North America", "Asia Pacific", "South America",
           "Africa", "Australia", "Middle East", "Other"]
REGION_COLORS = ["#4C78A8", "#F58518", "#54A24B", "#E45756",
                 "#B279A2", "#72B7B2", "#9D755D", "#BAB0AC"]
region_scale = alt.Scale(domain=REGIONS, range=REGION_COLORS)


def style(chart):
    """Same fonts / title style on every chart. Call this LAST (top-level chart only)."""
    return (chart
            .configure_view(stroke=None)
            .configure_title(fontSize=18, subtitleFontSize=12, anchor="start",
                             subtitleColor="#555")
            .configure_axis(labelFontSize=12, titleFontSize=13)
            .configure_legend(labelFontSize=12, titleFontSize=13))


# ---------------------------------------------------------------- data
countries = pd.read_csv(CLEAN / "country_table.csv", keep_default_na=False, na_values=[""])
ts = pd.read_csv(CLEAN / "facilities_by_year.csv")

# ================================================================ CHART 1
# Top 20 countries, colored by region. A dropdown switches what is being counted:
# facilities, network connections, or exchanges. The ranking re-sorts itself.
metric_param = alt.param(
    name="metric",
    value="facilities",
    bind=alt.binding_select(
        options=["facilities", "networks", "exchanges"],
        labels=["Facilities", "Network connections", "Exchanges"],
        name="Show: ",
    ),
)
pick_region = alt.selection_point(fields=["region"], bind="legend")

with_fac = countries[countries["facilities"] > 0][
    ["country_name", "region", "facilities", "networks", "exchanges", "fac_per_million"]
]

base = (
    alt.Chart(with_fac)
    .transform_fold(["facilities", "networks", "exchanges"], as_=["metric", "value"])
    .transform_filter(alt.datum.metric == metric_param)
    .transform_window(
        row="row_number()",
        sort=[alt.SortField("value", order="descending")],
    )
    .transform_filter("datum.row <= 20")
)

# same y definition for bars and labels; bars are ordered by the value being shown
y_enc = alt.Y(
    "country_name:N",
    sort=alt.EncodingSortField(field="value", op="max", order="descending"),
    title=None,
)

bars = base.mark_bar().encode(
    y=y_enc,
    x=alt.X("value:Q", title="Count (change with the dropdown)"),
    color=alt.Color("region:N", scale=region_scale,
                    legend=alt.Legend(title="Region (click to highlight)")),
    opacity=alt.condition(pick_region, alt.value(1), alt.value(0.25)),
    tooltip=[
        alt.Tooltip("country_name:N", title="Country"),
        alt.Tooltip("region:N", title="Region"),
        alt.Tooltip("facilities:Q", title="Facilities", format=","),
        alt.Tooltip("networks:Q", title="Network connections", format=","),
        alt.Tooltip("exchanges:Q", title="Exchanges", format=","),
        alt.Tooltip("fac_per_million:Q", title="Facilities per million people", format=".2f"),
    ],
)

labels = base.mark_text(align="left", dx=4, fontSize=11).encode(
    y=y_enc,
    x="value:Q",
    text=alt.Text("value:Q", format=","),
)

chart1 = (
    alt.layer(bars, labels)
    .add_params(metric_param, pick_region)
    .properties(
        width=620, height=480,
        title=alt.TitleParams(
            "Where the world's interconnection infrastructure is concentrated",
            subtitle="Top 20 countries for the measure chosen in the dropdown, colored by region. "
                     "By facilities, the top 10 countries hold about 60% of the world total.",
        ),
    )
)
style(chart1).save(OUT / "chart1_top_countries.html")

# ================================================================ CHART 2
# Choropleth: facilities per million people (population year set in clean_data.py).
geo = countries.dropna(subset=["numeric_id"]).copy()
geo["numeric_id"] = geo["numeric_id"].astype(int)

# Tiny countries (Liechtenstein ~99 per million) would wash out the map,
# so cap the color scale at the 95th percentile.
cap = round(float(geo["fac_per_million"].quantile(0.95)), 1)

world = alt.topo_feature(WORLD_URL, "countries")

background = (  # gray = no population data (or not in the map file)
    alt.Chart(world)
    .mark_geoshape(fill="#e3e3e3", stroke="white", strokeWidth=0.3)
    .project("naturalEarth1")
)

density = (
    alt.Chart(world)
    .mark_geoshape(stroke="white", strokeWidth=0.3)
    .transform_lookup(
        lookup="id",
        from_=alt.LookupData(
            geo, "numeric_id",
            ["country_name", "facilities", "population", "fac_per_million"],
        ),
    )
    .transform_filter("isValid(datum.fac_per_million)")
    .encode(
        color=alt.Color(
            "fac_per_million:Q",
            scale=alt.Scale(scheme="blues", type="sqrt", domain=[0, cap], clamp=True),
            legend=alt.Legend(title=f"Facilities per million people (capped at {cap})"),
        ),
        tooltip=[
            alt.Tooltip("country_name:N", title="Country"),
            alt.Tooltip("facilities:Q", title="Facilities"),
            alt.Tooltip("population:Q", title="Population", format=","),
            alt.Tooltip("fac_per_million:Q", title="Facilities per million people", format=".2f"),
        ],
    )
    .project("naturalEarth1")
)

chart2 = (background + density).properties(
    width=820, height=430,
    title=alt.TitleParams(
        "Adjusted for population, Europe and North America are still far denser than Africa and Asia",
        subtitle="Facilities per million people. Gray = no population data.",
    ),
)
style(chart2).save(OUT / "chart2_density_map.html")

# ================================================================ CHART 3
# Cumulative facilities over time, by region.
# 'Other' is 2 facilities in Antarctica, so it is left out of this chart.
ts = ts[ts["region"] != "Other"]

pick_region_ts = alt.selection_point(fields=["region"], bind="legend")

lines = (
    alt.Chart(ts)
    .mark_line(point=True, strokeWidth=2.5)
    .encode(
        x=alt.X("year:Q", title="Year the facility was added to PeeringDB",
                axis=alt.Axis(format="d", tickMinStep=1)),
        y=alt.Y("cumulative_facilities:Q", title="Cumulative number of facilities"),
        color=alt.Color("region:N", scale=region_scale,
                        legend=alt.Legend(title="Region (click to highlight)")),
        opacity=alt.condition(pick_region_ts, alt.value(1), alt.value(0.2)),
        tooltip=[
            alt.Tooltip("region:N", title="Region"),
            alt.Tooltip("year:Q", title="Year", format="d"),
            alt.Tooltip("new_facilities:Q", title="Added that year"),
            alt.Tooltip("cumulative_facilities:Q", title="Total so far"),
        ],
    )
    .add_params(pick_region_ts)
    .properties(
        width=680, height=400,
        title=alt.TitleParams(
            "Newer regions are growing fastest, but Europe and North America still lead by a wide margin",
            subtitle="Based on the date each record was created in PeeringDB, not when the site was built. "
                     "The 2010 jump likely reflects the database's start; 2026 is a partial year.",
        ),
    )
)
style(lines).save(OUT / "chart3_growth_by_region.html")

print("Done. Open the three files in charts/ in your browser.")
