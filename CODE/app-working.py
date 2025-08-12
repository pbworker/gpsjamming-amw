import streamlit as st
import pandas as pd
import os
import ntplib
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
import streamlit.components.v1 as components

# === Page setup ===
st.set_page_config(page_title="Ship Control Room - GPS Monitor", layout="wide")
st_autorefresh(interval=1000, limit=None, key="refresh")

# === Custom styles for ship control room ===
st.markdown("""
    <style>
        .block-container {
            background-color: #0b1e2d;
            color: #ffffff;
        }
        .metric-label {
            font-weight: bold;
            color: #1f77b4;
        }
        .stMetric {
            background-color: #112b3c;
            border-radius: 10px;
            padding: 10px;
            margin-bottom: 10px;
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

st.title("🛳️ Ship Control Room: Live GPS Monitor")

# === Sidebar content ===
with st.sidebar:
    try:
        st.image("amw.png", width=180)
    except:
        st.warning("Logo (amw.png) not found.")

    st.subheader("⏱️ Clock Panel")

    def get_atomic_datetime():
        try:
            client = ntplib.NTPClient()
            response = client.request('pool.ntp.org', version=3, timeout=1)
            return datetime.fromtimestamp(response.tx_time)
        except:
            return None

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

# === Read GPS Data ===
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
with st.container():
    st.subheader("🧭 Navigation Panel")
    nav_cols = st.columns(3)
    nav_cols[0].metric("Latitude", f"{latest['latitude']}")
    nav_cols[1].metric("Longitude", f"{latest['longitude']}")
    nav_cols[2].metric("Altitude (m)", f"{latest['altitude']}")

# === Satellite Status Panel ===
with st.container():
    st.subheader("📡 Satellite & Fix Status")
    sat_cols = st.columns(3)
    sat_cols[0].metric("Satellites", f"{latest['satellites']}")
    sat_cols[1].metric("Fix Quality", f"{latest['fix_quality']}")
    sat_cols[2].metric("HDOP", f"{latest['hdop']}")

# === Jamming Indicator ===
status = str(latest.get("jamming_status", "")).strip().lower()
if status == "jamming":
    st.markdown('<div style="background-color:red;padding:20px;text-align:center;"><h1>🚨 JAMMING DETECTED</h1></div>', unsafe_allow_html=True)
elif status == "possible jamming":
    st.markdown('<div style="background-color:orange;padding:20px;text-align:center;"><h1>⚠️ POSSIBLE JAMMING</h1></div>', unsafe_allow_html=True)
else:
    st.markdown('<div style="background-color:green;padding:20px;text-align:center;"><h1>✅ NO JAMMING</h1></div>', unsafe_allow_html=True)

# === Map Panel ===
try:
    lat = float(latest["latitude"])
    lon = float(latest["longitude"])
    timestamp = latest.get("timestamp", "")
    date_part = timestamp.split("T")[0] if "T" in timestamp else "2025-06-11"
    map_url = f"https://gpsjam.org/?lat={lat}&lon={lon}&z=6&date={date_part}"

    st.subheader("🗺️ Tactical Map")
    components.iframe(map_url, height=500, scrolling=True)
except Exception as e:
    st.warning(f"Could not embed GPSJam map: {e}")
