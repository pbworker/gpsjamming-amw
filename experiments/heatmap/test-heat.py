import requests
import pandas as pd
import folium
from folium.plugins import HeatMap
import sys
from datetime import datetime

# Optional fix for Unicode on Windows
try:
    sys.stdout.reconfigure(encoding='utf-8')
except:
    pass

# === CONFIG ===
LAT, LON, DIST_KM = 54.5168, 18.5419, 125
API_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
MAP_FILE = "jammer_map.html"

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
no_data = []

for _, row in df.iterrows():
    if row["nic"] == 0 and row["nac_p"] == 0:
        print(f"[INFO] No NIC/NAC data: {row.get('flight', 'Unknown')} at ({row['lat']}, {row['lon']})")
        no_data.append(row)
    elif row["nic"] < 5 or row["nac_p"] > 9:
        anomalies.append(row)

# === GENERATE FOLIUM MAP ===
m = folium.Map(location=[LAT, LON], zoom_start=7)

# Add anomaly markers (red)
for row in anomalies:
    popup = f"Flight: {row.get('flight', '')}<br>NIC: {row['nic']}, NACp: {row['nac_p']}<br>Status: GNSS anomaly"
    folium.CircleMarker(
        location=[row["lat"], row["lon"]],
        radius=6,
        color="red",
        fill=True,
        fill_opacity=0.8,
        popup=popup
    ).add_to(m)

# Add no-data markers (gray)
for row in no_data:
    popup = f"Flight: {row.get('flight', '')}<br>NIC: {row['nic']}, NACp: {row['nac_p']}<br>Status: No NIC/NAC data"
    folium.CircleMarker(
        location=[row["lat"], row["lon"]],
        radius=6,
        color="gray",
        fill=True,
        fill_opacity=0.6,
        popup=popup
    ).add_to(m)

# Add heatmap for anomalies only
heat_data = [[row["lat"], row["lon"]] for row in anomalies]
if heat_data:
    HeatMap(heat_data).add_to(m)

# Save map
m.save(MAP_FILE)
print(f"[INFO] Map saved: {MAP_FILE}")