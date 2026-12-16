from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "img"

# Match the region order and colors in charts_ksenia.py.
REGION_COLORS = {
    "Europe": "#4C78A8",
    "North America": "#F58518",
    "Asia Pacific": "#54A24B",
    "South America": "#E45756",
    "Africa": "#B279A2",
    "Australia": "#72B7B2",
    "Middle East": "#9D755D",
}

data = pd.read_csv(ROOT / "data" / "clean" / "facilities_clean.csv")
data = data[data["region"] != "Other"]
unknown = set(data["region"].dropna()) - set(REGION_COLORS)
if unknown or data["region"].isna().any():
    raise ValueError(f"Unknown or missing regions in facility data: {sorted(unknown)}")
data = data.dropna(subset=["networks", "carriers"])
order = [region for region in REGION_COLORS if region in data["region"].unique()]
if not order:
    raise ValueError("No facilities with known regions and network/carrier counts.")

saved_rc = plt.rcParams.copy()
plt.rcParams.update({"font.family": "sans-serif", "font.size": 11})

fig, axes = plt.subplots(2, 4, figsize=(14, 7), sharex=True, sharey=True)
rng = np.random.default_rng(0)
for ax, region in zip(axes.flat, order):
    group = data[data["region"] == region]
    ax.scatter(
        group["networks"] + rng.uniform(-0.15, 0.15, len(group)),
        group["carriers"] + rng.uniform(-0.15, 0.15, len(group)),
        s=14, alpha=0.35, color=REGION_COLORS[region], linewidths=0,
    )
    ax.set_xscale("symlog", linthresh=1)
    ax.set_yscale("symlog", linthresh=1)
    ax.set_title(f"{region} (n={len(group):,})")
for ax in axes.flat[len(order):]:
    ax.set_visible(False)
fig.supxlabel("Networks listed at facility")
fig.supylabel("Carriers listed at facility")
fig.suptitle("Most facilities are small; a few are very large", y=0.98)
fig.tight_layout(rect=(0.03, 0.03, 1, 0.94))
fig.savefig(OUTPUT / "networks_vs_carriers.png", dpi=500, bbox_inches="tight")
plt.close(fig)
plt.rcParams.update(saved_rc)

print(f"Used {len(data):,} facilities from {len(order)} regions.")
print(f"Saved {OUTPUT / 'networks_vs_carriers.png'}")

folder = Path(__file__).parent
data = pd.read_csv(folder / 'peeringdb_fac.csv')

for column in ['net_count', 'ix_count', 'carrier_count']:
    data[column] = pd.to_numeric(data[column], errors='coerce')

data = data.dropna(subset=['net_count', 'carrier_count', 'region_continent'])

continents = sorted(data['region_continent'].unique())

box_data = []
box_labels = []
for continent in continents:
    values = data.loc[data['region_continent'] == continent, 'net_count'].dropna()
    if len(values) > 0:
        box_data.append(values)
        box_labels.append(continent)

for show_outliers, image_path in (
    (False, folder / 'facility_networks_by_continent.png'),
    (True, OUTPUT / 'facility_networks_by_continent_outliers.png'),
):
    fig, ax = plt.subplots(figsize=(11, 7))
    box = ax.boxplot(
        box_data,
        tick_labels=box_labels,
        patch_artist=True,
        showfliers=show_outliers,
        medianprops={'color': 'black', 'linewidth': 1.5},
        flierprops={'markersize': 3, 'markeredgecolor': '#4c78a8', 'alpha': 0.6},
    )
    for patch in box['boxes']:
        patch.set_facecolor('lightskyblue')
        patch.set_alpha(0.7)

    ax.set_yscale('symlog', linthresh=1)
    ax.set_title('Facility Network Counts by Continent')
    ax.set_xlabel('Continent')
    ax.set_ylabel('Networks connected to facility (symlog scale)')
    ax.grid(True, axis='y', alpha=0.2)
    ax.tick_params(axis='x', rotation=20)
    fig.tight_layout()
    fig.savefig(image_path, dpi=200)
    plt.close(fig)
    print(f'Saved {image_path}')

print(f'Used {len(data):,} facilities from {folder / "peeringdb_fac.csv"}')
