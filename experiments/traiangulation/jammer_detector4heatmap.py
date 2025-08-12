import traceback
import sys

try:
    import requests
    import numpy as np
    import pandas as pd
    import folium
    from folium import DivIcon
    from sklearn.ensemble import RandomForestClassifier
    from geopy.distance import geodesic
    from pykalman import KalmanFilter
    from tqdm import tqdm
    from folium.plugins import HeatMap

    # === CONFIGURATION ===
    LAT, LON, DIST_KM = 54.5168, 18.5419, 250
    API_URL_1 = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
    API_URL_2 = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
   # API_URL_2 = f"https://re-api.adsb.lol/?circle={LAT},{LON},{DIST_KM}"
    MAP_FILE = "jammer_estimate_haversine_map1.html"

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
    # For testing, we can use the same data for both sources
    # This is useful if you want to test the merging logic without needing a second API
    aircraft_data2 = aircraft_data
    # Uncomment the next line to fetch from a second API source
    #aircraft_data2 = fetch_aircraft_data(API_URL_2)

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
                df[coord] = pd.to_numeric(df[coord], errors='coerce')
                series = df[coord].dropna().values
                if len(series) > 0:
                    kf = KalmanFilter(initial_state_mean=series[0], n_dim_obs=1)
                    state_means, _ = kf.em(series, n_iter=3).filter(series)
                    df.loc[df[coord].notna(), coord] = state_means.flatten()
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

    # === CREATE MAP ===
    m = folium.Map(location=[LAT, LON], zoom_start=7)

    for _, row in anomalies.iterrows():
        popup_text = f"Flight: {row.get('flight', 'N/A')}<br>NIC: {row['nic']}<br>NACp: {row['nac_p']}"
        alt = row.get('alt_baro')
        if isinstance(alt, (int, float)):
            popup_text += f"<br>Alt: {alt:.0f} ft"
        else:
            try:
                popup_text += f"<br>Alt: {float(alt):.0f} ft"
            except (ValueError, TypeError):
                pass
        folium.CircleMarker(
            location=[row["lat"], row["lon"]],
            radius=6,
            color="red",
            fill=True,
            fill_opacity=0.8,
            popup=popup_text
        ).add_to(m)

    # === ADD HEATMAP OF DISTORTION ===
    anomalies['distortion_power'] = anomalies.apply(
        lambda row: max(0.1, min((10 - row['nic']) + row['nac_p'], 20)), axis=1
    )
    heat_data = []
    grid_lat = np.linspace(anomalies['lat'].min() - 1, anomalies['lat'].max() + 1, 80)
    grid_lon = np.linspace(anomalies['lon'].min() - 1, anomalies['lon'].max() + 1, 80)

    for lat in grid_lat:
        for lon in grid_lon:
            weights = []
            for _, row in anomalies.iterrows():
                dist = geodesic((lat, lon), (row['lat'], row['lon'])).km
                if dist < row['distance_km'] * 2:
                    weight = row['distortion_power'] / (dist + 1)
                    weights.append(weight)
            if weights:
                heat_data.append([lat, lon, min(sum(weights), 20)])

    HeatMap(heat_data, radius=30, max_zoom=9, min_opacity=0.3, blur=20, gradient={0.2: 'green', 0.5: 'orange', 0.8: 'red'}).add_to(m)

    # === ADD LEGEND ===
    legend_html = '''
    <div style="position: fixed; 
         bottom: 40px; left: 40px; width: 260px; height: 90px; 
         background-color: white; border:2px solid grey; z-index:9999; font-size:14px; padding: 10px;">
    <b>GPS Distortion Intensity</b><br>
    <span style='color:#FF0000;'>&#9608;&#9608;</span> Severe<br>
    <span style='color:#FFA500;'>&#9608;&#9608;</span> Moderate<br>
    <span style='color:#00FF00;'>&#9608;&#9608;</span> Low
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))

    # === SAVE MAP ===
    m.save(MAP_FILE)
    print(f"[INFO] Map saved as: {MAP_FILE}")

except Exception as e:
    print("[FATAL ERROR]", e)
    traceback.print_exc()
    sys.exit(1)
