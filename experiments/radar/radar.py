import streamlit as st
import requests
import pandas as pd
from geopy.distance import geodesic
import math
import plotly.graph_objects as go

# === CONFIG ===
LAT, LON = 54.5168, 18.5419
DIST_KM = 125
API_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
RING_STEP_KM = 25

st.set_page_config(page_title="Radar", layout="wide")

# === FETCH DATA ===
try:
    response = requests.get(API_URL, timeout=10)
    data = response.json()
except:
    st.error("Failed to fetch aircraft data.")
    st.stop()

aircraft = data.get("aircraft", [])
if not aircraft:
    st.warning("No aircraft found.")
    st.stop()

df = pd.DataFrame(aircraft)
required = ["hex", "flight", "lat", "lon", "nic", "nac_p", "alt_baro", "track", "gs"]
df = df[[f for f in required if f in df.columns]].dropna(subset=["lat", "lon", "nic", "nac_p"])

# === CLASSIFY ===
def classify(row):
    if row["nic"] == 0 and row["nac_p"] == 0:
        return "no_data"
    elif row["nic"] < 5 or row["nac_p"] > 9:
        return "anomaly"
    return "normal"

df["status"] = df.apply(classify, axis=1)

# === POLAR COORDINATES ===
def to_polar(lat, lon):
    dist = geodesic((LAT, LON), (lat, lon)).km
    angle = math.atan2(lat - LAT, lon - LON)
    return dist, (math.degrees(angle) + 360) % 360

df[["r", "theta"]] = df.apply(lambda row: pd.Series(to_polar(row["lat"], row["lon"])), axis=1)

# === COLOR MAPPING & HOVER TEXT ===
color_map = {
    "normal": "limegreen",
    "anomaly": "red",
    "no_data": "gray"
}
df["color"] = df["status"].map(color_map)

df["hover"] = df.apply(lambda row: (
    f"Flight: {row.get('flight', 'N/A')}<br>"
    f"Hex: {row['hex']}<br>"
    f"Alt: {row.get('alt_baro', 'N/A')} ft<br>"
    f"Speed: {row.get('gs', 'N/A')} kt<br>"
    f"Track: {row.get('track', 'N/A')}°<br>"
    f"NIC: {row['nic']}, NACp: {row['nac_p']}<br>"
    f"Status: {row['status']}"
), axis=1)

# === BUILD PLOT ===
fig = go.Figure()

# Aircraft dots (color-coded)
fig.add_trace(go.Scatterpolar(
    r=df["r"],
    theta=df["theta"],
    mode="markers",
    marker=dict(
        color=df["color"],
        size=10,
        line=dict(color="black", width=1)
    ),
    hovertext=df["hover"],
    hoverinfo="text"
))

# Range rings
for r in range(RING_STEP_KM, DIST_KM + RING_STEP_KM, RING_STEP_KM):
    fig.add_trace(go.Scatterpolar(
        r=[r] * 361,
        theta=list(range(361)),
        mode="lines",
        line=dict(color="limegreen", width=0.4, dash="dot"),
        hoverinfo="skip",
        showlegend=False
    ))

# Layout styling
fig.update_layout(
    polar=dict(
        bgcolor="black",
        radialaxis=dict(
            range=[0, DIST_KM],
            gridcolor="limegreen",
            tickfont=dict(color="limegreen")
        ),
        angularaxis=dict(
            rotation=90,
            direction="clockwise",
            gridcolor="limegreen",
            tickfont=dict(color="limegreen")
        )
    ),
    paper_bgcolor="black",
    plot_bgcolor="black",
    font=dict(color="limegreen"),
    margin=dict(t=10, b=10, l=10, r=10),
    height=750,
    showlegend=False
)

st.plotly_chart(fig, use_container_width=True)
