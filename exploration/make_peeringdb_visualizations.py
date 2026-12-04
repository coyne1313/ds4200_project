from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


folder = Path(__file__).parent
data = pd.read_csv(folder / 'peeringdb_fac.csv')

for column in ['net_count', 'ix_count', 'carrier_count']:
    data[column] = pd.to_numeric(data[column], errors='coerce')

data = data.dropna(subset=['net_count', 'carrier_count', 'region_continent'])

continents = sorted(data['region_continent'].unique())
colors = plt.cm.Paired.colors
color_by_continent = {
    continent: colors[index % len(colors)]
    for index, continent in enumerate(continents)
}

fig, ax = plt.subplots(figsize=(10, 7))
for continent in continents:
    group = data[data['region_continent'] == continent]
    ax.scatter(
        group['net_count'],
        group['carrier_count'],
        label=continent,
        color=color_by_continent[continent],
        alpha=0.55,
        s=45,
        edgecolors='none',
    )

ax.set_xscale('symlog', linthresh=1)
ax.set_yscale('symlog', linthresh=1)
ax.set_title('Networks and Carriers at PeeringDB Facilities')
ax.set_xlabel('Networks connected to facility (symlog scale)')
ax.set_ylabel('Carriers available at facility (symlog scale)')
ax.grid(True, alpha=0.2)
ax.legend(title='Continent', frameon=False)
fig.tight_layout()
fig.savefig(folder / 'networks_vs_carriers.png', dpi=200)
plt.close(fig)

box_data = []
box_labels = []
for continent in continents:
    values = data.loc[data['region_continent'] == continent, 'net_count'].dropna()
    if len(values) > 0:
        box_data.append(values)
        box_labels.append(continent)

fig, ax = plt.subplots(figsize=(11, 7))
box = ax.boxplot(
    box_data,
    tick_labels=box_labels,
    patch_artist=True,
    showfliers=False,
    medianprops={'color': 'black', 'linewidth': 1.5},
)
for patch, label in zip(box['boxes'], box_labels):
    patch.set_facecolor('lightskyblue')
    patch.set_alpha(0.7)

ax.set_yscale('symlog', linthresh=1)
ax.set_title('Facility Network Counts by Continent')
ax.set_xlabel('Continent')
ax.set_ylabel('Networks connected to facility (symlog scale)')
ax.grid(True, axis='y', alpha=0.2)
ax.tick_params(axis='x', rotation=20)
fig.tight_layout()
fig.savefig(folder / 'facility_networks_by_continent.png', dpi=200)
plt.close(fig)

print(f'Used {len(data):,} facilities from {folder / "peeringdb_fac.csv"}')
print(f'Saved {folder / "networks_vs_carriers.png"}')
print(f'Saved {folder / "facility_networks_by_continent.png"}')
