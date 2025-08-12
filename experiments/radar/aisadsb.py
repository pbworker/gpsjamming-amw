import streamlit as st
import requests
import pandas as pd
import math
import random
from geopy.distance import geodesic
import plotly.graph_objects as go

# === CONFIG ===
LAT, LON = 54.5168, 18.5419  # Gdynia
DIST_KM = 125
RING_STEP_KM = 25
API_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"

st.set_page_config(page_title="Radar", layout="wide")
st.title("🛡️ Maritime Radar – GPS Jamming & Spoofing Detection (AIS Only)")

# === POLAR COORDINATES ===
def to_polar(lat, lon):
    dist = geodesic((LAT, LON), (lat, lon)).km
    angle = math.atan2(lat - LAT, lon - LON)
    return dist, (math.degrees(angle) + 360) % 360

# === FETCH AIRCRAFT ===
try:
    response = requests.get(API_URL, timeout=10)
    data = response.json()
    aircraft = data.get("aircraft", [])
except:
    st.error("❌ Could not connect to ADS-B API.")
    aircraft = []

df = pd.DataFrame(aircraft)
if df.empty:
    st.warning("No aircraft data found.")
else:
    df = df[["hex", "flight", "lat", "lon", "nic", "nac_p", "alt_baro", "track", "gs"]].dropna(subset=["lat", "lon", "nic", "nac_p"])
    df["status"] = df.apply(lambda row: (
        "anomaly" if row["nic"] < 5 or row["nac_p"] > 9 else "normal"
    ), axis=1)
    df[["r", "theta"]] = df.apply(lambda row: pd.Series(to_polar(row["lat"], row["lon"])), axis=1)

    color_map = {
        "normal": "limegreen",
        "anomaly": "red",
        "spoofed": "blue",
        "jammed": "gray"
    }

    df["color"] = df["status"].map(color_map)
    df["hover"] = df.apply(lambda row: (
        f"Flight: {row.get('flight', 'N/A')}<br>"
        f"Status: {row['status']}<br>"
        f"Alt: {row.get('alt_baro', 'N/A')} ft<br>"
        f"Speed: {row.get('gs', 'N/A')} kt"
    ), axis=1)

# === FAKE SHIP DATA WITH SPOOF/JAM LOGIC ===
ship_df = pd.DataFrame([
    {"mmsi": "SHIP001", "lat": LAT + 0.03, "lon": LON + 0.04, "speed": 14, "heading": 120},
    {"mmsi": "SHIP002", "lat": LAT + 0.07, "lon": LON + 0.01, "speed": 0, "heading": None, "jammed": True},
    {"mmsi": "SHIP003", "lat": LAT - 0.1, "lon": LON + 0.12, "speed": 33, "heading": 380, "spoofed": True},
])

def classify_ship(row):
    if row.get("spoofed"):
        return "spoofed"
    if row.get("jammed") or row["speed"] == 0:
        return "jammed"
    if row["speed"] > 25 or row["heading"] is None or row["heading"] > 360:
        return "anomaly"
    return "normal"

ship_df["status"] = ship_df.apply(classify_ship, axis=1)
ship_df[["r", "theta"]] = ship_df.apply(lambda row: pd.Series(to_polar(row["lat"], row["lon"])), axis=1)
ship_df["color"] = ship_df["status"].map(color_map)
ship_df["hover"] = ship_df.apply(lambda row: (
    f"MMSI: {row['mmsi']}<br>"
    f"Status: {row['status']}<br>"
    f"Speed: {row.get('speed', 'N/A')} kn<br>"
    f"Heading: {row.get('heading', 'N/A')}°"
), axis=1)

# === PLOT ===
fig = go.Figure()

# Aircraft (circles)
if not df.empty:
    fig.add_trace(go.Scatterpolar(
        r=df["r"],
        theta=df["theta"],
        mode="markers",
        marker=dict(color=df["color"], size=10, line=dict(color="black", width=1)),
        hovertext=df["hover"],
        hoverinfo="text"
    ))

# Ships (triangles)
fig.add_trace(go.Scatterpolar(
    r=ship_df["r"],
    theta=ship_df["theta"],
    mode="markers",
    marker=dict(
        color=ship_df["color"],
        symbol="triangle-up",
        size=12,
        line=dict(color="black", width=1)
    ),
    hovertext=ship_df["hover"],
    hoverinfo="text"
))

# Radar rings
for r in range(RING_STEP_KM, DIST_KM + RING_STEP_KM, RING_STEP_KM):
    fig.add_trace(go.Scatterpolar(
        r=[r] * 361,
        theta=list(range(361)),
        mode="lines",
        line=dict(color="limegreen", width=0.4, dash="dot"),
        hoverinfo="skip"
    ))

fig.update_layout(
    polar=dict(
        bgcolor="black",
        radialaxis=dict(range=[0, DIST_KM], gridcolor="limegreen", tickfont=dict(color="limegreen")),
        angularaxis=dict(rotation=90, direction="clockwise", gridcolor="limegreen", tickfont=dict(color="limegreen"))
    ),
    paper_bgcolor="black",
    font=dict(color="limegreen"),
    margin=dict(t=10, b=10, l=10, r=10),
    height=750,
    showlegend=False
)

st.plotly_chart(fig, use_container_width=True)
