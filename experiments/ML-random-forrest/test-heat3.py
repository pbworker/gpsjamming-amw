import requests
import pandas as pd
import folium
from folium.plugins import MarkerCluster
from sklearn.ensemble import RandomForestClassifier

# === CONFIGURATION ===
LAT, LON, DIST_KM = 54.5168, 18.5419, 125
API_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
MAP_FILE = "real_jamming_map.html"

# === FETCH DATA ===
try:
    response = requests.get(API_URL, timeout=10)
    response.raise_for_status()
    data = response.json()
    aircraft_data = data.get("aircraft", [])
except Exception as e:
    print(f"[ERROR] Failed to fetch data: {e}")
    aircraft_data = []

# === PROCESS DATA ===
if aircraft_data:
    df = pd.DataFrame(aircraft_data)

    print("Available columns:", df.columns.tolist())

    fields = ["hex", "flight", "lat", "lon", "nic", "nac_p", "gs"]
    df = df[[f for f in fields if f in df.columns]].dropna()

    # Separate entries with nic=0 and nac_p=0
    no_data_df = df[(df["nic"] == 0) & (df["nac_p"] == 0)].copy()
    usable_df = df[~((df["nic"] == 0) & (df["nac_p"] == 0))].copy()

    if not usable_df.empty:
        usable_df["label"] = ((usable_df["nic"] < 5) | (usable_df["nac_p"] > 9)).astype(int)

        # Train a simple model
        X = usable_df[["nic", "nac_p", "gs"]]
        y = usable_df["label"]
        model = RandomForestClassifier(n_estimators=100, random_state=42)
        model.fit(X, y)
        usable_df["prediction"] = model.predict(X)
    else:
        usable_df["prediction"] = []

    # === GENERATE MAP ===
    m = folium.Map(location=[LAT, LON], zoom_start=7)
    marker_cluster = MarkerCluster().add_to(m)

    # Plot usable aircraft with prediction
    for _, row in usable_df.iterrows():
        color = "red" if row["prediction"] == 1 else "green"
        popup = f"Flight: {row.get('flight', 'N/A')}<br>NIC: {row['nic']}<br>NACp: {row['nac_p']}<br>Prediction: {'Jamming' if row['prediction'] == 1 else 'Normal'}"
        folium.Marker(
            location=[row["lat"], row["lon"]],
            popup=popup,
            icon=folium.Icon(color=color)
        ).add_to(marker_cluster)

    # Plot aircraft with no NIC/NAC data in gray
    for _, row in no_data_df.iterrows():
        popup = f"Flight: {row.get('flight', 'N/A')}<br>NIC: {row['nic']}<br>NACp: {row['nac_p']}<br>Status: No NIC/NAC data"
        folium.Marker(
            location=[row["lat"], row["lon"]],
            popup=popup,
            icon=folium.Icon(color="gray")
        ).add_to(marker_cluster)

    m.save(MAP_FILE)
    print(f"[INFO] Map saved to {MAP_FILE}")
else:
    print("[INFO] No aircraft data available from API.")