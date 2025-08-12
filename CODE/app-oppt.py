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
        .jamming-alert {
            padding: 20px;
            text-align: center;
            margin: 10px 0;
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
NTP_SERVER = 'pool.ntp.org'
RADAR_DISTANCE_KM = 50
RADAR_RING_STEP_KM = 10

# === Helper Functions ===
@st.cache_data(ttl=60)
def get_atomic_datetime():
    try:
        client = ntplib.NTPClient()
        response = client.request(NTP_SERVER, version=3, timeout=1)
        return datetime.fromtimestamp(response.tx_time)
    except Exception:
        return None

def create_gauge(value, title, min_val, good_thresh, warn_thresh, max_val, unit=""):
    color = "lightgreen" if value <= good_thresh else "yellow" if value <= warn_thresh else "red"
    return go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        number={'suffix': unit},
        title={'text': title},
        gauge={
            'axis': {'range': [min_val, max_val]},
            'bar': {'color': color},
            'steps': [
                {'range': [min_val, good_thresh], 'color': "lightgreen"},
                {'range': [good_thresh, warn_thresh], 'color': "yellow"},
                {'range': [warn_thresh, max_val], 'color': "red"}
            ]
        }
    ))

# === Load GPS Data ===
def load_gps_data():
    if os.path.exists(GPS_FILE):
        try:
            df = pd.read_csv(GPS_FILE)
            return df.iloc[-1].fillna("") if not df.empty else pd.Series(DEFAULT_LOCATION)
        except Exception as e:
            st.error(f"Failed to read gps.csv: {str(e)}")
            return pd.Series(DEFAULT_LOCATION)
    return pd.Series(DEFAULT_LOCATION)

# === Radar Data Processing ===
def fetch_radar_data(lat, lon):
    try:
        api_url = f"https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{RADAR_DISTANCE_KM}"
        response = requests.get(api_url, timeout=5)
        response.raise_for_status()
        return response.json().get("aircraft", [])
    except requests.RequestException as e:
        st.warning(f"Radar API error: {str(e)}")
    except Exception as e:
        st.warning(f"Radar data processing error: {str(e)}")
    return []

def to_polar(target_lat, target_lon, base_lat, base_lon):
    dist = geodesic((base_lat, base_lon), (target_lat, target_lon)).km
    angle = math.atan2(target_lat - base_lat, target_lon - base_lon)
    return dist, (math.degrees(angle) + 360) % 360

def classify_aircraft(row):
    if row["nic"] == 0 and row["nac_p"] == 0:
        return "no_data"
    elif row["nic"] < 5 or row["nac_p"] > 9:
        return "anomaly"
    return "normal"

# === Page Layout ===
# Title and Sidebar
st.title("🛳️ Ship Control Room: Live GPS Monitor")
with st.sidebar:
    if os.path.exists("amw.png"):
        st.image("amw.png", width=180)
    else:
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
        status_style = "color:red;" if delta > 1 else "color:lightgreen;"
        status_text = "⛔ Clock mismatch" if delta > 1 else "✅ Clock synced"
        st.markdown(f"<span style='{status_style}'>{status_text}: {delta:.3f} sec</span>", 
                    unsafe_allow_html=True)

# Load GPS data
latest = load_gps_data()

# Navigation Panel
st.subheader("🧭 Navigation Panel")
nav_cols = st.columns(3)
nav_cols[0].metric("Latitude", f"{latest['latitude']:.6f}")
nav_cols[1].metric("Longitude", f"{latest['longitude']:.6f}")
nav_cols[2].metric("Altitude (m)", f"{latest['altitude']:.1f}")

# Satellite Status
st.subheader("📡 Satellite & Fix Status")
sat_cols = st.columns(3)

# CORRECTED LINES: Added missing closing parentheses
sats = float(latest.get("satellites", 0) or 0)
fix = float(latest.get("fix_quality", 0) or 0)
hdop = float(latest.get("hdop", 0) or 0)

sat_cols[0].metric("Satellites", f"{sats:.0f}", help="Higher is better")
sat_cols[1].metric("Fix Quality", f"{fix:.0f}", help="Higher is better")
sat_cols[2].metric("HDOP", f"{hdop:.1f}", help="Lower is better")

# Jamming Indicator
status = str(latest.get("jamming_status", "")).strip().lower()
jamming_status = {
    "jamming": ("🚨 JAMMING DETECTED", "red"),
    "possible jamming": ("⚠️ POSSIBLE JAMMING", "orange"),
}.get(status, ("✅ NO JAMMING", "green"))

st.markdown(
    f'<div class="jamming-alert" style="background-color:{jamming_status[1]};">'
    f'<h1>{jamming_status[0]}</h1></div>',
    unsafe_allow_html=True
)

# Radar View
try:
    base_lat = float(latest["latitude"])
    base_lon = float(latest["longitude"])
    aircraft_data = fetch_radar_data(base_lat, base_lon)
    
    if aircraft_data:
        df = pd.DataFrame(aircraft_data)
        required_cols = ["hex", "flight", "lat", "lon", "nic", "nac_p", "alt_baro", "track", "gs"]
        df = df[[col for col in required_cols if col in df.columns]]
        df = df.dropna(subset=["lat", "lon", "nic", "nac_p"])
        
        if not df.empty:
            df["status"] = df.apply(classify_aircraft, axis=1)
            polar_coords = df.apply(
                lambda row: to_polar(row["lat"], row["lon"], base_lat, base_lon), 
                axis=1, 
                result_type='expand'
            )
            df[["r", "theta"]] = polar_coords
            
            color_map = {"normal": "limegreen", "anomaly": "red", "no_data": "gray"}
            df["color"] = df["status"].map(color_map)
            df["hover"] = df.apply(
                lambda row: "<br>".join([
                    f"Flight: {row.get('flight', 'N/A')}",
                    f"Hex: {row['hex']}",
                    f"Alt: {row.get('alt_baro', 'N/A')} ft",
                    f"Speed: {row.get('gs', 'N/A')} kt",
                    f"Track: {row.get('track', 'N/A')}°",
                    f"NIC: {row['nic']}, NACp: {row['nac_p']}",
                    f"Status: {row['status']}"
                ]), 
                axis=1
            )

            fig = go.Figure()
            fig.add_trace(go.Scatterpolar(
                r=df["r"],
                theta=df["theta"],
                mode="markers",
                marker=dict(color=df["color"], size=10, line=dict(color="black", width=1)),
                hovertext=df["hover"],
                hoverinfo="text"
            ))

            # Add distance rings
            for r in range(RADAR_RING_STEP_KM, RADAR_DISTANCE_KM + RADAR_RING_STEP_KM, RADAR_RING_STEP_KM):
                fig.add_trace(go.Scatterpolar(
                    r=[r] * 361,
                    theta=list(range(361)),
                    mode="lines",
                    line=dict(color="limegreen", width=0.4, dash="dot"),
                    hoverinfo="skip",
                    showlegend=False
                ))

            fig.update_layout(
                polar=dict(
                    bgcolor="black",
                    radialaxis=dict(
                        range=[0, RADAR_DISTANCE_KM],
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

            st.subheader("Radar View")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("No valid aircraft data found in radar area.")
    else:
        st.warning("No aircraft found in radar area.")
except Exception as e:
    st.warning(f"Radar rendering error: {str(e)}")