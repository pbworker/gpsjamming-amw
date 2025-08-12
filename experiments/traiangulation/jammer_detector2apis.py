import requests
import numpy as np
import pandas as pd
import folium
from folium import DivIcon
from sklearn.ensemble import RandomForestClassifier
from geopy.distance import geodesic
from pykalman import KalmanFilter
from tqdm import tqdm

# === CONFIGURATION ===
LAT, LON, DIST_KM = 54.5168, 18.5419, 250
API_URL_1 = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
API_URL_2 = f"https://re-api.adsb.lol/?circle={LAT},{LON},{DIST_KM}"
MAP_FILE = "jammer_estimate_haversine_map.html"

print(f"[INFO] Fetching aircraft data from: {API_URL_1}")

# === FETCH DATA FROM BOTH SOURCES ===
def fetch_aircraft_data(url):
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        return response.json().get("aircraft", [])
    except Exception as e:
        raise RuntimeError(f"Failed to fetch data from {url}: {e}")

aircraft_data = fetch_aircraft_data(API_URL_1)
aircraft_data2 = fetch_aircraft_data(API_URL_2)

# === PROCESS AND MERGE DATA ===
def clean_dataframe(data):
    df = pd.DataFrame(data)
    if "nacp" in df.columns and "nac_p" not in df.columns:
        df = df.rename(columns={"nacp": "nac_p"})
    return df

df = clean_dataframe(aircraft_data)
df2 = clean_dataframe(aircraft_data2)
required_cols = {"lat", "lon", "nic", "nac_p"}

df = df.dropna(subset=required_cols)
df2 = df2.dropna(subset=required_cols)

if required_cols.issubset(df2.columns):
    df = pd.concat([df, df2], ignore_index=True)
    print(f"[INFO] Combined aircraft data size: {len(df)} entries (after merge)")

if df.empty:
    raise RuntimeError("No usable aircraft data from both sources.")

# === KALMAN FILTERING (lat/lon/alt smoothing) ===
for coord in ["lat", "lon", "alt_baro"]:
    if coord in df.columns:
        try:
            series = df[coord].astype(float).values
            kf = KalmanFilter(initial_state_mean=series[0], n_dim_obs=1)
            state_means, _ = kf.em(series, n_iter=3).filter(series)
            df[coord] = state_means.flatten()
        except Exception as e:
            print(f"[WARN] Kalman filtering failed for {coord}: {e}")

# === LABEL AND TRAIN ML MODEL ===
df["label"] = ((df["nic"] < 5) | (df["nac_p"] > 9)).astype(int)
features = ["nic", "nac_p"]
model = RandomForestClassifier(n_estimators=50, max_depth=5, random_state=42)
model.fit(df[features], df["label"])
df["prediction"] = model.predict(df[features])

# === FILTER DETECTED ANOMALIES ===
anomalies = df[df["prediction"] == 1].copy()
anomalies = anomalies[anomalies["nic"] + anomalies["nac_p"] > 0]
anomalies["distance_km"] = 500 / (anomalies["nic"] + anomalies["nac_p"])

if len(anomalies) < 3:
    raise RuntimeError("Not enough anomalies to estimate jammer (need at least 3).")

# === HAVERSINE GRID SEARCH TO ESTIMATE JAMMER LOCATION ===
lat_range = np.linspace(anomalies["lat"].min() - 1, anomalies["lat"].max() + 1, 30)
lon_range = np.linspace(anomalies["lon"].min() - 1, anomalies["lon"].max() + 1, 30)

best_score = float("inf")
best_coords = (None, None)

for lat_cand in tqdm(lat_range, desc="Latitude Scan"):
    for lon_cand in lon_range:
        total_error = np.sum([
            (geodesic((lat_cand, lon_cand), (row["lat"], row["lon"])).km - row["distance_km"]) ** 2
            for _, row in anomalies.iterrows()
        ])
        if total_error < best_score:
            best_score = total_error
            best_coords = (lat_cand, lon_cand)

est_lat, est_lon = best_coords

# === CREATE MAP ===
m = folium.Map(location=[LAT, LON], zoom_start=7)

# Plot anomaly aircraft
for _, row in anomalies.iterrows():
    popup_text = f"Flight: {row.get('flight', 'N/A')}<br>NIC: {row['nic']}<br>NACp: {row['nac_p']}"
    if 'alt_baro' in row:
        try:
            popup_text += f"<br>Alt: {float(row['alt_baro']):.0f} ft"
        except (ValueError, TypeError):
            popup_text += f"<br>Alt: {row['alt_baro']}"
    folium.CircleMarker(
        location=[row["lat"], row["lon"]],
        radius=6,
        color="red",
        fill=True,
        fill_opacity=0.8,
        popup=popup_text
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
        radius=150000,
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
