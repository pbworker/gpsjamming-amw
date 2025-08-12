
import requests
import numpy as np
import pandas as pd
import folium
from folium import DivIcon
from sklearn.ensemble import RandomForestClassifier
from geopy.distance import geodesic
from itertools import product

# === CONFIGURATION ===
LAT, LON, DIST_KM = 54.5168, 18.5419, 250
API_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
MAP_FILE = "jammer_estimate_haversine_map.html"

print(f"[INFO] Fetching aircraft data from: {API_URL}")

# === FETCH DATA ===
try:
    response = requests.get(API_URL, timeout=15)
    response.raise_for_status()
    data = response.json()
    aircraft_data = data.get("aircraft", [])
except Exception as e:
    raise RuntimeError(f"Failed to fetch data: {e}")

if not aircraft_data:
    raise RuntimeError("No aircraft data returned from API.")

df = pd.DataFrame(aircraft_data)
required_cols = {"lat", "lon", "nic", "nac_p"}
if not required_cols.issubset(df.columns):
    raise RuntimeError("Missing required fields from API data.")

df = df.dropna(subset=["lat", "lon", "nic", "nac_p"])

# === LABEL AND TRAIN ML MODEL ===
df["label"] = ((df["nic"] < 5) | (df["nac_p"] > 9)).astype(int)
features = ["nic", "nac_p"]
X = df[features]
y = df["label"]
model = RandomForestClassifier(n_estimators=100, random_state=42)
model.fit(X, y)
df["prediction"] = model.predict(X)

# === FILTER DETECTED ANOMALIES ===
anomalies = df[df["prediction"] == 1].copy()
anomalies = anomalies[anomalies["nic"] + anomalies["nac_p"] > 0]
anomalies["distance_km"] = 500 / (anomalies["nic"] + anomalies["nac_p"])

if len(anomalies) < 3:
    raise RuntimeError("Not enough anomalies to estimate jammer (need at least 3).")

# === HAVERSINE GRID SEARCH TO ESTIMATE JAMMER LOCATION ===
lat_range = np.linspace(anomalies["lat"].min()-1, anomalies["lat"].max()+1, 50)
lon_range = np.linspace(anomalies["lon"].min()-1, anomalies["lon"].max()+1, 50)

best_score = float("inf")
best_coords = (None, None)

for lat_cand, lon_cand in product(lat_range, lon_range):
    total_error = 0
    for _, row in anomalies.iterrows():
        actual_distance = geodesic((lat_cand, lon_cand), (row["lat"], row["lon"])).km
        expected_distance = row["distance_km"]
        total_error += (actual_distance - expected_distance) ** 2
    if total_error < best_score:
        best_score = total_error
        best_coords = (lat_cand, lon_cand)

est_lat, est_lon = best_coords

# === CREATE MAP ===
m = folium.Map(location=[LAT, LON], zoom_start=7)

# Plot anomaly aircraft
for _, row in anomalies.iterrows():
    folium.CircleMarker(
        location=[row["lat"], row["lon"]],
        radius=6,
        color="red",
        fill=True,
        fill_opacity=0.8,
        popup=f"Flight: {row.get('flight', 'N/A')}<br>NIC: {row['nic']}<br>NACp: {row['nac_p']}"
    ).add_to(m)

# Plot estimated jammer location and jamming circle
if est_lat and est_lon:
    folium.Marker(
        location=[est_lat, est_lon],
        popup="Estimated Jammer Location (Haversine)",
        icon=folium.Icon(color="black", icon="star")
    ).add_to(m)

    folium.Circle(
        location=[est_lat, est_lon],
        radius=150000,  # 150 km radius
        color='black',
        fill=True,
        fill_opacity=0.2
    ).add_to(m)

    coords_text = f"Jammer Estimate: {est_lat:.4f}, {est_lon:.4f}"
    folium.map.Marker(
        [LAT - 1.5, LON + 3.0],
        icon=DivIcon(
            icon_size=(250, 36),
            icon_anchor=(0, 0),
            html=f'<div style="font-size: 14px; background-color: white; padding: 4px; border: 1px solid black;">{coords_text}</div>'
        )
    ).add_to(m)

    print(f"[INFO] Estimated jammer location: {coords_text}")
else:
    print("[WARN] Could not determine jammer location using Haversine method.")

# === SAVE MAP ===
m.save(MAP_FILE)
print(f"[INFO] Map saved as: {MAP_FILE}")
