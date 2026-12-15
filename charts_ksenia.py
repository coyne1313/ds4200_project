"""
charts_ksenia.py  --  3 Altair charts for "The Geography of the Internet".

Run from the repo root AFTER clean_data.py:
    pip install altair pandas
    python charts_ksenia.py

Writes 3 standalone HTML files to charts/ (open them in a browser):
    chart1_top_countries.html    bar chart, colored by region. Interactions: measure dropdown
                                 (incl. per million), hide-US checkbox, legend click, tooltip
    chart2_density_map.html      two maps (total facilities / facilities per million).
                                 Interactions: "Zoom to" dropdown (moves both maps), tooltip
    chart3_growth_by_region.html line chart over time. Interactions: view dropdown
                                 (indexed / running total / new per year), legend click, tooltip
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
# ("Other" = 2 facilities in Antarctica; it is left out so it doesn't clutter the legend.)
REGIONS = ["Europe", "North America", "Asia Pacific", "South America",
           "Africa", "Australia", "Middle East"]
REGION_COLORS = ["#4C78A8", "#F58518", "#54A24B", "#E45756",
                 "#B279A2", "#72B7B2", "#9D755D"]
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
# Top 20 countries, colored by region.
#  - Dropdown: facilities / facilities per million people / network connections / exchanges.
#    The ranking re-sorts itself for whichever measure is chosen.
#  - Checkbox: hide the United States (its bar is so long it squashes everyone else).
#  - Legend click: highlight one region.
MIN_FAC_PER_MILLION = 5   # per-million view only ranks countries with at least this many facilities

metric_param = alt.param(
    name="metric",
    value="facilities",
    bind=alt.binding_select(
        options=["facilities", "fac_per_million", "networks", "exchanges"],
        labels=["Facilities", "Facilities per million people",
                "Network connections", "Exchanges"],
        name="Show: ",
    ),
)
hide_us_param = alt.param(
    name="hide_us",
    value=False,
    bind=alt.binding_checkbox(name="Hide United States: "),
)
pick_region = alt.selection_point(fields=["region"], bind="legend")

with_fac = countries[countries["facilities"] > 0][
    ["country_name", "region", "facilities", "networks", "exchanges", "fac_per_million"]
]

base = (
    alt.Chart(with_fac)
    .transform_fold(["facilities", "fac_per_million", "networks", "exchanges"],
                    as_=["metric", "value"])
    .transform_filter(alt.datum.metric == metric_param)
    .transform_filter("isValid(datum.value)")   # countries with no population drop out of per-million
    .transform_filter(f"datum.metric != 'fac_per_million' || datum.facilities >= {MIN_FAC_PER_MILLION}")
    .transform_filter("!hide_us || datum.country_name != 'United States'")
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
    x=alt.X("value:Q", title="Value of the measure chosen in the dropdown"),
    color=alt.Color("region:N", scale=region_scale,
                    legend=alt.Legend(title="Region (click to highlight)", offset=40)),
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
    text=alt.Text("value:Q", format=",.2~f"),   # 1,381 for counts, 4.06 for per-million
)

chart1 = (
    alt.layer(bars, labels)
    .add_params(metric_param, hide_us_param, pick_region)
    .properties(
        width=620, height=480,
        title=alt.TitleParams(
            "Where the world's interconnection infrastructure is concentrated",
            subtitle=[
                "Top 20 countries for the measure chosen in the dropdown, colored by region.",
                f"By facilities, the top 10 countries hold about 60% of the world total. "
                f"Per-million view only ranks countries with {MIN_FAC_PER_MILLION}+ facilities.",
            ],
        ),
    )
)
style(chart1).save(OUT / "chart1_top_countries.html")

# ================================================================ CHART 2
# Two choropleths stacked (a "facet"): total facilities on top, facilities per million below,
# so you can see which countries change once population is taken into account.
# One "Zoom to" dropdown moves both maps. No-data countries are gray with their own legend swatch.
geo = countries.dropna(subset=["numeric_id"]).copy()
geo["numeric_id"] = geo["numeric_id"].astype(int)

# Heavy-tailed data (US = 1,381; Liechtenstein = 99 per million) would wash out the maps,
# so each color scale is capped at the 95th percentile.
cap_pm = round(float(geo["fac_per_million"].quantile(0.95)), 1)
cap_fac = int(round(float(geo["facilities"].quantile(0.95))))

MAP_W, MAP_H = 720, 340
world = alt.topo_feature(WORLD_URL, "countries")

# ---- zoom presets: name -> (center lon, center lat, visible lon span, visible lat span) in degrees.
# The projection scale is worked out from the spans so the region fills the map.
# If a region looks off-center when you test it, nudge its numbers here.
ZOOMS = {
    "Europe":              (14, 52, 85, 36),
    "North America":       (-97, 42, 150, 62),
    "South America":       (-60, -20, 50, 72),
    "Africa":              (20, 2, 75, 78),
    "Asia & Middle East":  (85, 25, 150, 72),
    "Oceania":             (140, -25, 100, 45),
}
WORLD_VIEW = (0, 10, 131)   # center lon, center lat, scale (Antarctica's coast is cropped on purpose)


def _scale(lon_span, lat_span):
    return round(min(MAP_W * 65.8 / lon_span, MAP_H * 56.2 / lat_span))


zoom_param = alt.param(
    name="zoom_to",
    value="World",
    bind=alt.binding_select(options=["World"] + list(ZOOMS), name="Zoom to: "),
)


def _chain(values, default):
    """Build a nested  zoom_to == 'X' ? a : zoom_to == 'Y' ? b : default  expression."""
    out = str(default)
    for name, val in reversed(list(values.items())):
        out = f"zoom_to == '{name}' ? {val} : {out}"
    return out


scale_expr = _chain({k: _scale(v[2], v[3]) for k, v in ZOOMS.items()}, WORLD_VIEW[2])
center_expr = _chain({k: f"[{v[0]}, {v[1]}]" for k, v in ZOOMS.items()},
                     f"[{WORLD_VIEW[0]}, {WORLD_VIEW[1]}]")


def project(chart):
    return chart.project(
        type="naturalEarth1",
        scale=alt.expr(scale_expr),
        center=alt.expr(center_expr),
        translate=[MAP_W / 2, MAP_H / 2],
    )


lookup_fields = ["country_name", "facilities", "population", "fac_per_million"]
tooltips = [
    alt.Tooltip("country_name:N", title="Country"),
    alt.Tooltip("facilities:Q", title="Facilities", format=","),
    alt.Tooltip("population:Q", title="Population (2024)", format=","),
    alt.Tooltip("fac_per_million:Q", title="Facilities per million people", format=".2f"),
]
# lightest blue is not near-white, so it can't be mistaken for the gray "no data" fill
blues = {"name": "blues", "extent": [0.15, 1]}
purples = {"name": "purples", "extent": [0.15, 1]}


def background(show_legend):
    """Gray base layer: anything not colored by the layer above (no population figure)."""
    fill = alt.Fill(
        "status:N",
        scale=alt.Scale(domain=["No population data"], range=["#d0d0d0"]),
        legend=alt.Legend(title=None, symbolType="square") if show_legend else None,
    )
    return project(
        alt.Chart(world)
        .mark_geoshape(stroke="white", strokeWidth=0.3, clip=True)
        .transform_calculate(status="'No population data'")
        .encode(fill=fill)
    )


def density_layer(field, scale, legend_title):
    return project(
        alt.Chart(world)
        .mark_geoshape(stroke="white", strokeWidth=0.3, clip=True)
        .transform_lookup(lookup="id", from_=alt.LookupData(geo, "numeric_id", lookup_fields))
        .transform_filter("isValid(datum.fac_per_million)")
        .encode(
            color=alt.Color(f"{field}:Q", scale=scale, legend=alt.Legend(title=legend_title)),
            tooltip=tooltips,
        )
    )


sub_title = lambda text: alt.TitleParams(text, fontSize=14, anchor="start", color="#222")

map_total = alt.layer(
    background(show_legend=False),
    density_layer(
        "facilities",
        alt.Scale(scheme=purples, type="sqrt", domain=[0, cap_fac], clamp=True),
        "Facilities",
    ),
).properties(width=MAP_W, height=MAP_H, title=sub_title(f"Total facilities listed in PeeringDB (color capped at {cap_fac})"))

map_density = alt.layer(
    background(show_legend=True),
    density_layer(
        "fac_per_million",
        alt.Scale(scheme=blues, type="sqrt", domain=[0, cap_pm], clamp=True),
        "Per million people",
    ),
).properties(width=MAP_W, height=MAP_H, title=sub_title(f"Facilities per million people, 2024 population (color capped at {cap_pm})"))

chart2 = (
    alt.vconcat(map_total, map_density, spacing=12)
    .resolve_scale(color="independent", fill="independent")
    .add_params(zoom_param)
    .properties(
        title=alt.TitleParams(
            "Population changes the picture: Europe and North America stay dense, much of Africa and Asia stays sparse",
            subtitle=["Top map: raw counts. Bottom map: counts divided by population. "
                      "Use the \"Zoom to\" dropdown BELOW the maps to move both; hover a country for details.",
                      "Gray = no population figure (e.g. Taiwan)."],
        )
    )
)
style(chart2).save(OUT / "chart2_density_map.html")

# ================================================================ CHART 3
# Facility listings over time, by region. A dropdown switches the view:
#   Indexed (2015 = 100)  growth relative to each region's own starting size
#   Running total        cumulative listings
#   New per year         listings added each year
# 'Other' is 2 facilities in Antarctica, so it is left out of this chart.
ts = ts[ts["region"] != "Other"].copy()

base_2015 = ts[ts["year"] == 2015].set_index("region")["cumulative_facilities"]
ts["indexed"] = ts["cumulative_facilities"] / ts["region"].map(base_2015) * 100
ts = ts.rename(columns={"cumulative_facilities": "cumulative", "new_facilities": "new"})
ts = ts[["region", "year", "indexed", "cumulative", "new"]]

growth_param = alt.param(
    name="growth_view",
    value="indexed",
    bind=alt.binding_select(
        options=["indexed", "cumulative", "new"],
        labels=["Indexed growth (2015 = 100)", "Running total of listings", "New listings per year"],
        name="View: ",
    ),
)
pick_region_ts = alt.selection_point(fields=["region"], bind="legend")

lines = (
    alt.Chart(ts)
    .transform_fold(["indexed", "cumulative", "new"], as_=["measure", "value"])
    .transform_filter(alt.datum.measure == growth_param)
    .transform_filter("datum.measure != 'indexed' || datum.year >= 2015")   # index base year
    .transform_filter("datum.measure != 'new' || datum.year >= 2011")       # 2010 = database launch
    .mark_line(point=True, strokeWidth=2.5)
    .encode(
        x=alt.X("year:Q", title="Year the listing was created in PeeringDB",
                axis=alt.Axis(format="d", tickMinStep=1)),
        y=alt.Y("value:Q", title="Facility listings (view chosen in the dropdown)"),
        color=alt.Color("region:N", scale=region_scale,
                        legend=alt.Legend(title="Region (click to highlight)")),
        opacity=alt.condition(pick_region_ts, alt.value(1), alt.value(0.2)),
        tooltip=[
            alt.Tooltip("region:N", title="Region"),
            alt.Tooltip("year:Q", title="Year", format="d"),
            alt.Tooltip("new:Q", title="New listings that year", format=","),
            alt.Tooltip("cumulative:Q", title="Running total", format=","),
            alt.Tooltip("indexed:Q", title="Index (2015 = 100)", format=".0f"),
        ],
    )
    .add_params(growth_param, pick_region_ts)
    .properties(
        width=680, height=400,
        title=alt.TitleParams(
            "PeeringDB listings are growing fastest in newer regions",
            subtitle=["Counts when a facility's record was created in PeeringDB, not when it was built; 2026 is a partial year. "
                      "In absolute terms Europe and North America still lead (see 'Running total').",
                      "Indexed view starts every region at 100 in 2015; new-per-year starts in 2011 "
                      "because 2010 is the database's launch."],
        ),
    )
)
style(lines).save(OUT / "chart3_growth_by_region.html")

print("Done. Open the three files in charts/ in your browser.")
