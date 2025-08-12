import requests
import pandas as pd
import folium
from folium.plugins import HeatMap
import sys
import numpy as np
from scipy.stats import gaussian_kde

# === CONFIG ===
LAT, LON = 54.5168, 18.5419
DIST_KM = 125  # API max
MAX_RADIUS_KM = 370.4  # 200 nautical miles
MAP_FILE = "jammer_map.html"
API_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"

# === UTILITY: Haversine distance ===
def haversine(lat1, lon1, lat2, lon2):
    R = 6371.0  # km
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlambda = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
    return 2 * R * np.arcsin(np.sqrt(a))

# === FETCH DATA ===
print(f"[INFO] Fetching data from: {API_URL}")
try:
    response = requests.get(API_URL, timeout=10)
    response.raise_for_status()
    data = response.json()
except Exception as e:
    print(f"[ERROR] Failed to fetch or parse data: {e}")
    sys.exit(1)

# === PARSE AIRCRAFT DATA ===
if "aircraft" not in data or not data["aircraft"]:
    print("[INFO] No aircraft found in area.")
    sys.exit(0)

df = pd.DataFrame(data["aircraft"])

# === CHECK & CLEAN FIELDS ===
required_fields = ["hex", "flight", "lat", "lon", "nic", "nac_p"]
df = df[[f for f in required_fields if f in df.columns]].dropna(subset=["lat", "lon", "nic", "nac_p"])

# === CLASSIFY AIRCRAFT ===
anomalies = []
suspect_nac = []

for _, row in df.iterrows():
    if row["nic"] == 0 and row["nac_p"] == 0:
        anomalies.append(row)  # Treat as confirmed anomaly
    elif row["nic"] < 5 or row["nac_p"] > 9:
        anomalies.append(row)
    elif row["nac_p"] == 0:
        suspect_nac.append(row)

# === GENERATE FOLIUM MAP ===
m = folium.Map(location=[LAT, LON], zoom_start=7)

# 🔴 GNSS anomaly (red) — includes NIC=0 & NACp=0
for row in anomalies:
    popup = (
        f"Flight: {row.get('flight', '')}<br>"
        f"NIC: {row['nic']}, NACp: {row['nac_p']}<br>"
        f"Status: Confirmed GNSS anomaly (likely jamming/spoofing)"
    )
    folium.CircleMarker(
        location=[row["lat"], row["lon"]],
        radius=6,
        color="red",
        fill=True,
        fill_opacity=0.6,
        popup=popup
    ).add_to(m)

# 🟠 Suspect (NACp = 0 but NIC ≠ 0)
for row in suspect_nac:
    popup = (
        f"Flight: {row.get('flight', '')}<br>"
        f"NIC: {row['nic']}, NACp: 0<br>"
        f"Status: Suspect GNSS anomaly (NACp = 0)"
    )
    folium.CircleMarker(
        location=[row["lat"], row["lon"]],
        radius=6,
        color="orange",
        fill=True,
        fill_opacity=0.5,
        popup=popup
    ).add_to(m)

# === KDE HEATMAP (soft focus, radial limited) ===
anomaly_coords = np.array(
    [[row["lat"], row["lon"]] for row in (anomalies + suspect_nac)]
)

if len(anomaly_coords) >= 2:
    print("[INFO] Generating KDE heatmap (radius ≤ 200 NM).")
    kde = gaussian_kde(anomaly_coords.T, bw_method=0.3)

    lat_vals = np.linspace(LAT - 3, LAT + 3, 60)
    lon_vals = np.linspace(LON - 6, LON + 6, 60)
    grid_lat, grid_lon = np.meshgrid(lat_vals, lon_vals)
    grid_coords = np.vstack([grid_lat.ravel(), grid_lon.ravel()])

    dists = haversine(LAT, LON, grid_coords[0], grid_coords[1])
    mask = dists <= MAX_RADIUS_KM
    grid_filtered = grid_coords[:, mask]

    kde_vals = kde(grid_filtered)
    kde_vals = (kde_vals - kde_vals.min()) / (kde_vals.max() - kde_vals.min() + 1e-6)
    kde_vals = np.clip(kde_vals, 0, 0.4)

    heat_data = [[lat, lon, float(val)] for lat, lon, val in zip(grid_filtered[0], grid_filtered[1], kde_vals)]

    HeatMap(
        heat_data,
        min_opacity=0.2,
        max_opacity=0.6,
        radius=35,
        blur=40
    ).add_to(m)
else:
    print("[INFO] Not enough anomaly points for KDE.")

# === SAVE MAP ===
m.save(MAP_FILE)
print(f"[INFO] Map saved: {MAP_FILE}")
