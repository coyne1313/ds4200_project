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
fig.savefig(OUTPUT / "networks_vs_carriers.png", dpi=200, bbox_inches="tight")
plt.close(fig)

fig, ax = plt.subplots(figsize=(9, 5))
values = [data.loc[data["region"] == region, "networks"] for region in order]
box = ax.boxplot(values, patch_artist=True, showfliers=False)
ax.set_xticks(range(1, len(order) + 1), order, rotation=20, ha="right")
for patch, region in zip(box["boxes"], order):
    patch.set_facecolor(REGION_COLORS[region])
    patch.set_alpha(0.85)
for median in box["medians"]:
    median.set_color("black")
ax.set_yscale("symlog", linthresh=1)
ax.set_ylim(bottom=0)
ax.set_xlabel("Continent")
ax.set_ylabel("Networks per facility")
ax.set_title("A typical facility looks similar on every continent")
fig.tight_layout()
fig.savefig(OUTPUT / "facility_networks_by_continent.png", dpi=200, bbox_inches="tight")
plt.close(fig)

print(f"Used {len(data):,} facilities from {len(order)} regions.")
print(f"Saved charts to {OUTPUT}")
