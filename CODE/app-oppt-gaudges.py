import streamlit as st
import pandas as pd
import os
import ntplib
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
from geopy.distance import geodesic
import math
import plotly.graph_objects as go
import requests

# === Page setup ===
st.set_page_config(page_title="Navigation Control Room - GPS Monitor", layout="wide")
st_autorefresh(interval=600000, limit=None, key="refresh")  # 10 minutes

# === Custom styles ===
st.markdown("""
    <style>
        .block-container {
            background-color: #0b1e2d;
            color: #ffffff;
        }
        .stMetric {
            background-color: #112b3c;
            border-radius: 10px;
            padding: 10px;
            margin-bottom: 10px;
        }
        .gauge-container {
            padding: 10px;
            background-color: #112b3c;
            border-radius: 10px;
        }
    </style>
""", unsafe_allow_html=True)

# === Constants ===
GPS_FILE = "gps.csv"
DEFAULT_LOCATION = {
    "latitude": 54.5189,
    "longitude": 18.5305,
    "altitude": 0,
    "hdop": 0,
    "satellites": 0,
    "fix_quality": 0,
    "jamming_status": "no data"
}

# === Helper Functions ===
def get_atomic_datetime():
    try:
        client = ntplib.NTPClient()
        response = client.request('pool.ntp.org', version=3, timeout=1)
        return datetime.fromtimestamp(response.tx_time)
    except:
        return None

def create_compact_gauge(value, title, min_val, good_thresh, warn_thresh, max_val, unit=""):
    # Use jamming-aware logic: higher values are worse
    if title.lower() == "hdop":
        steps = [
            {'range': [min_val, good_thresh], 'color': "#1aff1a"},
            {'range': [good_thresh, warn_thresh], 'color': "#ffff00"},
            {'range': [warn_thresh, max_val], 'color': "#ff4d4d"}
        ]
        bar_color = "#ff4d4d" if value > warn_thresh else "#ffff00" if value > good_thresh else "#1aff1a"
    elif title.lower() == "satellites":
        steps = [
            {'range': [min_val, good_thresh], 'color': "#ff4d4d"},
            {'range': [good_thresh, warn_thresh], 'color': "#ffff00"},
            {'range': [warn_thresh, max_val], 'color': "#1aff1a"}
        ]
        bar_color = "#1aff1a" if value > warn_thresh else "#ffff00" if value > good_thresh else "#ff4d4d"
    elif title.lower() == "fix quality":
        steps = [
            {'range': [min_val, 1], 'color': "#ff4d4d"},
            {'range': [1, max_val], 'color': "#1aff1a"}
        ]
        bar_color = "#1aff1a" if value >= 1 else "#ff4d4d"
    else:
        steps = []
        bar_color = "lightblue"

    fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=value,
        number={
            'suffix': f" {unit}",
            'font': {'size': 26, 'color': "#ffffff"}
        },
        title={
            'text': title,
            'font': {'size': 14, 'color': "#ffffff"}
        },
        gauge={
            'axis': {
                'range': [min_val, max_val],
                'tickfont': {'color': "#ffffff"},
                'tickmode': 'auto'
            },
            'bar': {
                'color': bar_color,
                'thickness': 0.4
            },
            'bgcolor': "#112b3c",
            'steps': steps,
            'threshold': {
                'line': {'color': "black", 'width': 4},
                'thickness': 1.0,
                'value': value
            }
        },
        domain={'x': [0, 1], 'y': [0, 1]}
    ))

    fig.update_layout(
        height=240,
        margin=dict(t=40, b=10, l=10, r=10),
        paper_bgcolor="#112b3c",
        font=dict(color="#ffffff")
    )

    return fig

# === Sidebar and Time ===
st.title("🛳️ Ship Control Room: Live GPS Monitor")
with st.sidebar:
    try:
        st.image("amw.png", width=180)
    except:
        st.warning("Logo (amw.png) not found.")
    st.subheader("⏱️ Clock Panel")
    atomic_time = get_atomic_datetime()
    system_time = datetime.utcnow()
    if atomic_time:
        st.success(f"Atomic Time (UTC): {atomic_time.strftime('%H:%M:%S')}")
    else:
        st.warning("Atomic time not available")
    st.info(f"System Time (UTC): {system_time.strftime('%H:%M:%S')}")
    if atomic_time:
        delta = abs((atomic_time - system_time).total_seconds())
        if delta > 1:
            st.markdown(f"<span style='color:red;'>⛔ Clock mismatch: {delta:.3f} sec</span>", unsafe_allow_html=True)
        else:
            st.markdown(f"<span style='color:lightgreen;'>✅ Clock synced: {delta:.3f} sec</span>", unsafe_allow_html=True)

# === Load GPS Data ===
if os.path.exists(GPS_FILE):
    try:
        df = pd.read_csv(GPS_FILE)
        latest = df.iloc[-1].fillna("") if not df.empty else pd.Series(DEFAULT_LOCATION)
    except Exception as e:
        st.error(f"Failed to read gps.csv: {e}")
        latest = pd.Series(DEFAULT_LOCATION)
else:
    latest = pd.Series(DEFAULT_LOCATION)

# === Navigation Panel ===
st.subheader("🧭 Navigation Panel")
nav_cols = st.columns(3)
nav_cols[0].metric("Latitude", f"{latest['latitude']}")
nav_cols[1].metric("Longitude", f"{latest['longitude']}")
nav_cols[2].metric("Altitude (m)", f"{latest['altitude']}")

# === Jamming Indicator ===
status = str(latest.get("jamming_status", "")).strip().lower()
if status == "jamming":
    st.markdown('<div style="background-color:red;padding:20px;text-align:center;"><h1>🚨 JAMMING DETECTED</h1></div>', unsafe_allow_html=True)
elif status == "possible jamming":
    st.markdown('<div style="background-color:orange;padding:20px;text-align:center;"><h1>⚠️ POSSIBLE JAMMING</h1></div>', unsafe_allow_html=True)
else:
    st.markdown('<div style="background-color:green;padding:20px;text-align:center;"><h1>✅ NO JAMMING</h1></div>', unsafe_allow_html=True)

# === Gauges Panel ===
st.subheader("📡 Satellite & Fix Status")
sat_cols = st.columns(3)

sats = float(latest.get("satellites", 0) or 0)
fix = float(latest.get("fix_quality", 0) or 0)
hdop = float(latest.get("hdop", 0) or 0)

sat_cols[0].plotly_chart(create_compact_gauge(sats, "Satellites", 0, 4, 8, 20), use_container_width=True)
sat_cols[1].plotly_chart(create_compact_gauge(fix, "Fix Quality", 0, 1, 2, 5), use_container_width=True)
sat_cols[2].plotly_chart(create_compact_gauge(hdop, "HDOP", 0, 2, 5, 10), use_container_width=True)



# === Radar View ===
try:
    LAT = float(latest["latitude"])
    LON = float(latest["longitude"])
    DIST_KM = 50
    RING_STEP_KM = 10
    API_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST_KM}"
    response = requests.get(API_URL, timeout=10)
    data = response.json()
    aircraft = data.get("aircraft", [])

    if aircraft:
        df = pd.DataFrame(aircraft)
        df = df[[f for f in ["hex", "flight", "lat", "lon", "nic", "nac_p", "alt_baro", "track", "gs"] if f in df.columns]].dropna(subset=["lat", "lon", "nic", "nac_p"])

        def classify(row):
            if row["nic"] == 0 and row["nac_p"] == 0:
                return "no_data"
            elif row["nic"] < 5 or row["nac_p"] > 9:
                return "anomaly"
            return "normal"

        df["status"] = df.apply(classify, axis=1)

        def to_polar(lat, lon):
            dist = geodesic((LAT, LON), (lat, lon)).km
            angle = math.atan2(lat - LAT, lon - LON)
            return dist, (math.degrees(angle) + 360) % 360

        df[["r", "theta"]] = df.apply(lambda row: pd.Series(to_polar(row["lat"], row["lon"])), axis=1)

        color_map = {"normal": "limegreen", "anomaly": "red", "no_data": "gray"}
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

        fig = go.Figure()
        fig.add_trace(go.Scatterpolar(
            r=df["r"], theta=df["theta"], mode="markers",
            marker=dict(color=df["color"], size=10, line=dict(color="black", width=1)),
            hovertext=df["hover"], hoverinfo="text"
        ))

        for r in range(RING_STEP_KM, DIST_KM + RING_STEP_KM, RING_STEP_KM):
            fig.add_trace(go.Scatterpolar(
                r=[r]*361, theta=list(range(361)), mode="lines",
                line=dict(color="limegreen", width=0.4, dash="dot"),
                hoverinfo="skip", showlegend=False
            ))

        fig.update_layout(
            polar=dict(
                bgcolor="black",
                radialaxis=dict(range=[0, DIST_KM], gridcolor="limegreen", tickfont=dict(color="limegreen")),
                angularaxis=dict(rotation=90, direction="clockwise", gridcolor="limegreen", tickfont=dict(color="limegreen"))
            ),
            paper_bgcolor="black",
            plot_bgcolor="black",
            font=dict(color="limegreen"),
            margin=dict(t=10, b=10, l=10, r=10),
            height=750,
            showlegend=False
        )

        st.subheader("Radar View")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.warning("No aircraft found in radar area.")
except Exception as e:
    st.warning(f"Could not render radar: {e}")
