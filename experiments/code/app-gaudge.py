Okay, let's modify the code to replace the text metrics for Satellites Used, Fix Quality, and HDOP with Plotly gauges. We'll define color ranges based on the jamming information provided in the info section.

Here's the plan:
1.  Create a function to generate a Plotly `go.Indicator` gauge.
2.  Define the green (good) and yellow (warning/caution) ranges for each metric (Satellites, Fix Quality, HDOP) based on the info text.
3.  Replace the `st.metric` calls for these three values with calls to the gauge function and `st.plotly_chart` within the same `st.columns(3)` layout.

```python
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import subprocess
import os
import ntplib
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
import streamlit.components.v1 as components
import numpy as np # Import numpy for calculations

# === Page setup ===
st.set_page_config(page_title="Ship Control Room - GNSS Analysis", layout="wide")
# Auto-refresh every 10 seconds
st_autorefresh(interval=10000, limit=None, key="refresh")

# === Custom styles for ship control room ===
st.markdown("""
    <style>
        /* Use a more specific selector for background if needed, e.g., body { ... } */
        .stApp {
            background-color: #0b1e2d;
            color: #ffffff;
        }
        .block-container {
            /* This targets the main content blocks */
            padding: 2rem; /* Add some padding */
        }
        .metric-label {
            font-weight: bold;
            color: #1f77b4; /* Default Plotly blue */
        }
        /* Adjust Streamlit metric styling */
        [data-testid="stMetric"] {
            background-color: #112b3c;
            border-radius: 10px;
            padding: 15px; /* Increased padding */
            margin-bottom: 15px; /* Increased margin */
            border: 1px solid #1f77b4; /* Add a subtle border */
            box-shadow: 2px 2px 5px rgba(0,0,0,0.3); /* Add shadow */
        }
        [data-testid="stMetric"] > div > div:first-child {
            color: #ffffff; /* Ensure value is white */
            font-size: 1.8em; /* Larger value font */
        }
        [data-testid="stMetric"] > div > label {
            color: #1f77b4; /* Label color */
            font-size: 0.9em; /* Smaller label font */
        }

        /* Sidebar styling */
        section[data-testid="stSidebar"] {
            background-color: #0d2a3b; /* Slightly different shade */
            padding-top: 2rem; /* Add padding to top */
        }
        section[data-testid="stSidebar"] > div:first-child {
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            padding-bottom: 1rem;
            border-bottom: 1px solid #1f77b4; /* Separator */
        }
        section[data-testid="stSidebar"] h2 {
            color: #ffffff; /* Sidebar header color */
        }
        section[data-testid="stSidebar"] .stSuccess,
        section[data-testid="stSidebar"] .stInfo,
        section[data-testid="stSidebar"] .stWarning,
        section[data-testid="stSidebar"] .stMarkdown {
             text-align: center; /* Center sidebar text */
        }
         section[data-testid="stSidebar"] img {
            margin-bottom: 10px; /* Space below images */
         }

        /* Button Styling */
        .stButton button {
            background-color: #1f77b4;
            color: white;
            border-radius: 5px;
            padding: 10px 20px;
            border: none;
            cursor: pointer;
        }
        .stButton button:hover {
            background-color: #165a8a;
        }

        /* Warning/Error box styling */
        .stAlert > div[data-testid="stMarkdownContainer"] {
             color: #ffffff !important; /* Ensure text is readable on dark bg */
        }
        .stWarning > div[data-testid="stMarkdownContainer"] {
            background-color: #ff990040 !important; /* Orange tint with alpha */
        }
        .stError > div[data-testid="stMarkdownContainer"] {
            background-color: #ff4d4d40 !important; /* Red tint with alpha */
        }
         .stSuccess > div[data-testid="stMarkdownContainer"] {
            background-color: #4CAF5040 !important; /* Green tint with alpha */
        }

        /* Style for the gauge containers to give them padding */
        .gauge-container {
            padding: 15px;
            background-color: #112b3c;
            border-radius: 10px;
            border: 1px solid #1f77b4;
            box-shadow: 2px 2px 5px rgba(0,0,0,0.3);
            height: 100%; /* Make columns equal height */
        }

    </style>
""", unsafe_allow_html=True)

# === Sidebar content ===
with st.sidebar:
    try:
        # Add some vertical space
        st.markdown("<br>", unsafe_allow_html=True)
        st.image("amw.png", width=180)
        st.caption("Wydział Nawigacji i Uzbrojenia")
        st.markdown("---") # Separator
    except FileNotFoundError:
        st.warning("Logo (amw.png) not found.")
    except Exception as e:
         st.warning(f"Error loading logo (amw.png): {e}")


    st.subheader("⏱️ Clock Panel")

    def get_atomic_datetime():
        """Fetches UTC time from an NTP server."""
        try:
            client = ntplib.NTPClient()
            # Increase timeout slightly for better robustness on flaky networks
            response = client.request('pool.ntp.org', version=3, timeout=3)
            return datetime.utcfromtimestamp(response.tx_time) # Use utcfromtimestamp
        except Exception as e:
            # st.warning(f"NTP error: {e}") # Optional: Show NTP error details
            return None

    atomic_time = get_atomic_datetime()
    system_time = datetime.utcnow()

    if atomic_time:
        st.success(f"Atomic Time (UTC): {atomic_time.strftime('%H:%M:%S')}") # Added seconds
    else:
        st.warning("Atomic time not available")

    st.info(f"System Time (UTC): {system_time.strftime('%H:%M:%S')}") # Added seconds

    if atomic_time:
        # Use absolute difference
        delta = abs((atomic_time - system_time).total_seconds())
        if delta > 1.0: # Threshold for warning, adjust as needed
            st.markdown(f"<span style='color:red; font-weight:bold;'>⛔ Clock mismatch: {delta:.3f} sec</span>", unsafe_allow_html=True)
        else:
            st.markdown(f"<span style='color:lightgreen; font-weight:bold;'>✅ Clock synced: {delta:.3f} sec</span>", unsafe_allow_html=True)
    else:
         # Handle case where atomic_time is None when calculating delta
         st.markdown("<span style='color:gray;'>Clock sync status N/A</span>", unsafe_allow_html=True)


    # Moved detail link below clock status
    st.markdown("[🔗 More details on system status](http://172.28.60.178:8501/)", unsafe_allow_html=True)

    st.markdown("---")
    try:
        st.image("ibm.png", width=100)
    except FileNotFoundError:
        st.warning("IBM logo (ibm.png) not found.")
    except Exception as e:
         st.warning(f"Error loading logo (ibm.png): {e}")
    st.caption("© 2025 IBM Maritime Systems")


st.markdown("---") # Separator

# === Load GPS NMEA data ===
df = None
file_path = "gps-nmea.csv"
if not os.path.exists(file_path):
    st.error(f"Error: Data file '{file_path}' not found. Please run the NMEA logger.")
else:
    try:
        # Read CSV, assuming header is on the first row (row index 0)
        df = pd.read_csv(file_path, header=0)
        st.success(f"Successfully loaded data from '{file_path}'. Rows: {len(df)}")

        # Ensure expected columns exist
        if 'timestamp' not in df.columns or 'raw_nmea' not in df.columns:
             st.error(f"Error: CSV file '{file_path}' does not contain expected columns ('timestamp', 'raw_nmea').")
             df = None # Invalidate df if columns are wrong

    except pd.errors.EmptyDataError:
        st.warning(f"Warning: Data file '{file_path}' is empty.")
        df = None
    except Exception as e:
        st.error(f"Error loading or processing data file '{file_path}': {e}")
        df = None

# Proceed only if DataFrame is loaded successfully and not empty
if df is not None and not df.empty:

    # Ensure timestamp is datetime
    df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
    df = df.dropna(subset=['timestamp']) # Drop rows with invalid timestamps

    # Use 'raw_nmea' directly or create 'nmea' alias
    df['nmea'] = df['raw_nmea']

    # --- Parse GNGGA ---
    gngga_df = df[df['nmea'].str.startswith("$GNGGA", na=False)].copy()
    if not gngga_df.empty:
        gngga_df['fields'] = gngga_df['nmea'].str.split(',')

        # Robust parsing for GNGGA fields
        def parse_gga(row):
            fields = row['fields']
            data = {'Latitude': None, 'Latitude Dir': '', 'Longitude': None, 'Longitude Dir': '', 'Fix Quality': None, 'Satellites Used': None}
            try:
                # Latitude
                if len(fields) > 2 and fields[2]:
                    lat_str = fields[2]
                    if len(lat_str) >= 4: # DDMM.MMMMM or DDDMM.MMMMM
                         degrees = float(lat_str[:2]) if len(lat_str) >= 4 else 0
                         minutes = float(lat_str[2:]) if len(lat_str) > 2 else 0 # Handle short strings like "34"
                         data['Latitude'] = degrees + minutes / 60.0
                if len(fields) > 3:
                     data['Latitude Dir'] = fields[3] or ''

                # Longitude
                if len(fields) > 4 and fields[4]:
                    lon_str = fields[4]
                    if len(lon_str) >= 5: # DDMM.MMMMM or DDDMM.MMMMM
                         degrees = float(lon_str[:3]) if len(lon_str) >= 5 else 0
                         minutes = float(lon_str[3:]) if len(lon_str) > 3 else 0 # Handle short strings like "18"
                         data['Longitude'] = degrees + minutes / 60.0
                if len(fields) > 5:
                     data['Longitude Dir'] = fields[5] or ''

                # Fix Quality
                # Fix quality is at index 6
                if len(fields) > 6 and fields[6].strip(): # Check if field exists and is not just whitespace
                    try:
                         data['Fix Quality'] = int(fields[6])
                    except ValueError:
                         data['Fix Quality'] = 0 # Treat non-numeric as invalid/no fix

                # Satellites Used
                # Satellites used is at index 7
                if len(fields) > 7 and fields[7].strip(): # Check if field exists and is not just whitespace
                    try:
                         data['Satellites Used'] = int(fields[7])
                    except ValueError:
                        data['Satellites Used'] = 0 # Treat non-numeric as invalid/zero

            except (ValueError, IndexError) as e:
                # st.warning(f"Error parsing GNGGA row: {row['nmea']} - {e}") # Optional: log malformed rows
                pass # Skip parsing this row if malformed

            return pd.Series(data)

        gngga_parsed = gngga_df.apply(parse_gga, axis=1)
        gngga_df = pd.concat([gngga_df.reset_index(drop=True), gngga_parsed], axis=1) # Reset index for concatenation
        # Keep rows with at least one valid essential field for later analysis,
        # but drop rows where Lat/Lon are both missing for map display.
        gngga_df = gngga_df.dropna(subset=['Latitude', 'Longitude'], how='all').reset_index(drop=True)


    # Extract latest GPS fix
    latest_gga = None
    if not gngga_df.empty:
        latest_gga = gngga_df.iloc[-1]

    st.subheader("🧭 Navigation Panel")
    nav_cols = st.columns(3)

    latitude_display = "N/A"
    longitude_display = "N/A"
    timestamp_display = "N/A"

    if latest_gga is not None:
        # Format lat/lon strings, handle potential None if parsing failed partially
        latitude_display = f"{latest_gga['Latitude']:.5f}° {latest_gga['Latitude Dir']}" if pd.notnull(latest_gga['Latitude']) else "N/A"
        longitude_display = f"{latest_gga['Longitude']:.5f}° {latest_gga['Longitude Dir']}" if pd.notnull(latest_gga['Longitude']) else "N/A"
        timestamp_display = latest_gga['timestamp'].strftime("%Y-%m-%d %H:%M:%S") if pd.notnull(latest_gga['timestamp']) else "N/A"

    nav_cols[0].metric("Latitude", latitude_display)
    nav_cols[1].metric("Longitude", longitude_display)
    nav_cols[2].metric("Timestamp (UTC)", timestamp_display)

    # --- Filter GNGSA rows for DOP values ---
    gngsa_df = df[df['nmea'].str.startswith("$GNGSA", na=False)].copy()
    latest_hdop = None
    latest_vdop = None
    latest_pdop = None

    if not gngsa_df.empty:
        gngsa_df['fields'] = gngsa_df['nmea'].str.split(',')

        # Robust parsing for GNGSA DOPs
        def parse_gsa_dop(row):
            fields = row['fields']
            data = {'PDOP': None, 'HDOP': None, 'VDOP': None}
            try:
                # Ensure fields exist and are convertible to float, or None if empty/whitespace
                data['PDOP'] = float(fields[15]) if len(fields) > 15 and fields[15].strip() else None
                data['HDOP'] = float(fields[16]) if len(fields) > 16 and fields[16].strip() else None
                data['VDOP'] = float(fields[17]) if len(fields) > 17 and fields[17].strip() else None
            except (ValueError, IndexError) as e:
                 # st.warning(f"Error parsing GNGSA row: {row['nmea']} - {e}") # Optional: log malformed rows
                 pass # Skip parsing this row if malformed
            return pd.Series(data)

        gngsa_parsed = gngsa_df.apply(parse_gsa_dop, axis=1)
        gngsa_df = pd.concat([gngsa_df.reset_index(drop=True), gngsa_parsed], axis=1) # Reset index for concatenation
        gngsa_df = gngsa_df.dropna(subset=['PDOP', 'HDOP', 'VDOP'], how='all').reset_index(drop=True) # Keep rows with at least one valid DOP

    # Get latest DOPs (check if gngsa_df is not empty after dropping NaNs)
    if not gngsa_df.empty:
        latest_hdop = gngsa_df['HDOP'].iloc[-1] if 'HDOP' in gngsa_df.columns and pd.notnull(gngsa_df['HDOP'].iloc[-1]) else None
        latest_vdop = gngsa_df['VDOP'].iloc[-1] if 'VDOP' in gngsa_df.columns and pd.notnull(gngsa_df['VDOP'].iloc[-1]) else None
        latest_pdop = gngsa_df['PDOP'].iloc[-1] if 'PDOP' in gngsa_df.columns and pd.notnull(gngsa_df['PDOP'].iloc[-1]) else None

    # Get latest fix quality and satellites used (check if gngga_df is not empty)
    latest_fix = None
    latest_sats = None
    if not gngga_df.empty:
        # Check if the columns exist and the last value is not null
        latest_fix = gngga_df['Fix Quality'].iloc[-1] if 'Fix Quality' in gngga_df.columns and pd.notnull(gngga_df['Fix Quality'].iloc[-1]) else None
        latest_sats = gngga_df['Satellites Used'].iloc[-1] if 'Satellites Used' in gngga_df.columns and pd.notnull(gngga_df['Satellites Used'].iloc[-1]) else None


    # === Jamming Detection === (Moved logic here after variable definitions)
    st.subheader("🛑 Signal Health Assessment")
    possible_jamming = False
    warning_reasons = []

    # Criteria checks (only if latest values are available)
    # Use thresholds from info text: HDOP > 2 (warning), PDOP > 5 (warning)
    # Let's set a clear Red threshold as well, e.g., HDOP > 5, PDOP > 10
    if latest_hdop is not None and latest_hdop > 2:
        possible_jamming = True
        warning_reasons.append(f"High HDOP ({latest_hdop:.2f})")
    if latest_pdop is not None and latest_pdop > 5: # Added PDOP check as per info text
        possible_jamming = True
        warning_reasons.append(f"High PDOP ({latest_pdop:.2f})")
    if latest_sats is not None and latest_sats < 4:
        possible_jamming = True
        warning_reasons.append(f"Low Satellite Count ({latest_sats})")
    if latest_fix is not None and latest_fix == 0:
        possible_jamming = True
        warning_reasons.append("No GPS Fix (Fix Quality = 0)")

    # SNR Check (based on valid fields count as before)
    gngsv_df = df[df['nmea'].str.startswith("$GNGSV", na=False)].copy()
    snr_mean_valid_count = None
    if not gngsv_df.empty:
         gngsv_df['fields'] = gngsv_df['nmea'].str.split(',')
         # Count how many satellites in the GSV sentence have a valid SNR field (>0)
         gngsv_df['Valid_SNR_Count_in_Sentence'] = gngsv_df['fields'].apply(
             lambda x: sum(1 for i in range(7, len(x), 4) if len(x) > i and x[i].strip() and x[i].strip() != '0')
         )

         if not gngsv_df['Valid_SNR_Count_in_Sentence'].dropna().empty:
             # Calculate the average count *per GSV sentence*. This is a proxy.
             snr_mean_valid_count = gngsv_df['Valid_SNR_Count_in_Sentence'].mean()
             # Setting a threshold for this average count, e.g., below 2 or 3
             if snr_mean_valid_count is not None and snr_mean_valid_count < 3: # Lowered threshold slightly for this proxy metric
                 possible_jamming = True
                 warning_reasons.append(f"Low average valid SNR fields per sentence ({snr_mean_valid_count:.2f})")


    if possible_jamming:
        # Use unique reasons
        unique_reasons = list(set(warning_reasons))
        st.markdown('<div style="background-color:#ff4d4d;padding:20px;text-align:center; border-radius:10px;"><h1>🚨 POSSIBLE JAMMING DETECTED</h1><p>Likely reasons: ' + ", ".join(unique_reasons) + '</p></div>', unsafe_allow_html=True)
    elif latest_hdop is not None and latest_hdop < 2 and \
         latest_pdop is not None and latest_pdop < 5 and \
         latest_sats is not None and latest_sats >= 4 and \
         latest_fix is not None and latest_fix > 0 and \
         (snr_mean_valid_count is None or snr_mean_valid_count >= 3): # Consider SNR if available
        # More strict criteria for "NO JAMMING"
        st.markdown('<div style="background-color:#4CAF50;padding:20px;text-align:center; border-radius:10px;"><h1>✅ SIGNAL HEALTH GOOD</h1></div>', unsafe_allow_html=True)
    else:
        # Use a more cautious intermediate state if conditions aren't met for clear status
         status_reasons = []
         if latest_hdop is not None: status_reasons.append(f"HDOP: {latest_hdop:.2f}")
         if latest_pdop is not None: status_reasons.append(f"PDOP: {latest_pdop:.2f}")
         if latest_sats is not None: status_reasons.append(f"Sats: {latest_sats}")
         if latest_fix is not None: status_reasons.append(f"Fix: {latest_fix}")
         if snr_mean_valid_count is not None: status_reasons.append(f"Avg SNR Count: {snr_mean_valid_count:.2f}")
         if not status_reasons: status_reasons = ["No recent GNSS data available"]

         st.markdown('<div style="background-color:#ff9900;padding:20px;text-align:center; border-radius:10px;"><h1>⚠️ CHECK SIGNAL HEALTH</h1><p>Current status: ' + ", ".join(status_reasons) + '</p></div>', unsafe_allow_html=True)


    # === Function to create a Plotly Gauge ===
    def create_gauge(value, title, good_threshold, caution_threshold, max_value, good_color="lightgreen", caution_color="yellow", bad_color="salmon"):
        """Creates a Plotly gauge figure with color ranges."""
        if value is None:
            display_value = "N/A"
            gauge_value = 0 # Use 0 or another placeholder for the gauge if value is None
        else:
            # Format value based on type (int for sats, float for DOPs)
            if isinstance(value, int):
                 display_value = str(value)
                 gauge_value = value
            else: # Assume float for DOPs
                 display_value = f"{value:.2f}"
                 gauge_value = value

        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=gauge_value if value is not None else None, # Pass None if value is None so number isn't shown
            domain={'x': [0, 1], 'y': [0, 1]},
            title={'text': title, 'font': {'size': 20}},
            number={'suffix': "", 'font': {'size': 36}}, # Adjust number size
            gauge={
                'axis': {'range': [None, max_value], 'tickvals': [0, good_threshold, caution_threshold, max_value], 'showticklabels': True}, # Add ticks at thresholds
                'bgcolor': "#0d2a3b", # Gauge background color
                'borderwidth': 2,
                'bordercolor': "gray",
                'steps': [
                    {'range': [0, good_threshold], 'color': good_color},
                    {'range': [good_threshold, caution_threshold], 'color': caution_color},
                    {'range': [caution_threshold, max_value], 'color': bad_color} # Red for above caution
                ],
                'threshold': { # Optional: Could add a threshold line if needed
                    'line': {'color': "red", 'width': 4},
                    'thickness': 0.75,
                    'value': max_value # Or some critical value
                }
            }
        ))

        # Customize layout for dark theme and smaller size within columns
        fig.update_layout(
            # margin = dict(l=20, r=20, t=40, b=20), # Adjust margins
            template='plotly_dark',
            height=250, # Control height
            font=dict(color="white"), # Text color
            paper_bgcolor="#112b3c", # Background color matching metric boxes
            plot_bgcolor="#112b3c" # Plot area background
        )

        return fig, display_value

    # === Replace st.metric with Gauges ===
    st.subheader("📡 Satellite & Fix Status")
    sat_cols = st.columns(3)

    # --- HDOP Gauge ---
    # Thresholds based on Info: HDOP > 2 is warning, let's make > 5 bad
    hdop_good = 2.0
    hdop_caution = 5.0
    hdop_max = 15.0 # A reasonable upper limit for the gauge scale
    hdop_fig, hdop_value_str = create_gauge(latest_hdop, "HDOP", hdop_good, hdop_caution, hdop_max)
    sat_cols[0].markdown(f'<div class="gauge-container">{go.to_html(hdop_fig, include_plotlyjs="cdn", full_html=False)}</div>', unsafe_allow_html=True)
    # Optional: Add text below the gauge if value was N/A
    # if latest_hdop is None: sat_cols[0].write("N/A")


    # --- Satellites Used Gauge ---
    # Thresholds based on Info: below 4 is critical (bad)
    sats_good = 4.0 # Need at least 4 for 3D fix (green starts at 4)
    sats_caution = 8.0 # Maybe caution if count is low but not critical (e.g., 4-7)
    sats_max = 20.0 # Assume max satellites shown is around 20 (can adjust)
    # Reverse the colors logic for satellites: low is bad, high is good
    sats_fig, sats_value_str = create_gauge(latest_sats, "Satellites Used", sats_good, sats_caution, sats_max,
                                            good_color="salmon", caution_color="yellow", bad_color="lightgreen") # Colors reversed
    # We need custom steps for Satellites to handle 'good' being > threshold
    # Steps: [0, sats_good) -> Red (bad), [sats_good, sats_caution) -> Yellow (caution), [sats_caution, sats_max] -> Green (good)
    if latest_sats is None:
         sats_gauge_value = None
    else:
         sats_gauge_value = latest_sats

    sats_fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=sats_gauge_value,
        domain={'x': [0, 1], 'y': [0, 1]},
        title={'text': "Satellites Used", 'font': {'size': 20}},
        number={'suffix': "", 'font': {'size': 36}},
        gauge={
            'axis': {'range': [0, sats_max], 'tickvals': [0, sats_good, sats_caution, sats_max], 'showticklabels': True},
            'bgcolor': "#0d2a3b",
            'borderwidth': 2,
            'bordercolor': "gray",
            'steps': [
                {'range': [0, sats_good], 'color': "salmon"}, # Red for < 4
                {'range': [sats_good, sats_caution], 'color': "yellow"}, # Yellow for 4 to 7
                {'range': [sats_caution, sats_max], 'color': "lightgreen"} # Green for >= 8
            ],
            'threshold': { # Optional: Add line at 4 (critical threshold)
                'line': {'color': "red", 'width': 4},
                'thickness': 0.75,
                'value': sats_good
            }
        }
    ))
    sats_fig.update_layout(template='plotly_dark', height=250, font=dict(color="white"), paper_bgcolor="#112b3c", plot_bgcolor="#112b3c")

    sat_cols[1].markdown(f'<div class="gauge-container">{go.to_html(sats_fig, include_plotlyjs="cdn", full_html=False)}</div>', unsafe_allow_html=True)
    # Optional: Add text below the gauge if value was N/A
    # if latest_sats is None: sat_cols[1].write("N/A")

    # --- Fix Quality Gauge ---
    # Thresholds based on Info: 0 is bad, > 0 is good
    # Fix quality values: 0=No Fix, 1=GPS Fix, 2=DGPS Fix, etc. Max commonly 2 or 5.
    fix_good_threshold = 1.0 # >= 1 is a fix
    fix_max = 5.0 # Scale up to 5 to show range of different fix types
    # We need steps for specific ranges: [0, 1) is Red (Fix 0), [1, 5] is Green (Fix 1, 2, etc)
    if latest_fix is None:
        fix_gauge_value = None
    else:
         fix_gauge_value = latest_fix

    fix_fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=fix_gauge_value,
        domain={'x': [0, 1], 'y': [0, 1]},
        title={'text': "Fix Quality", 'font': {'size': 20}},
        number={'suffix': "", 'font': {'size': 36}},
        gauge={
            'axis': {'range': [0, fix_max], 'tickvals': [0, 1, 2, 5], 'showticklabels': True},
            'bgcolor': "#0d2a3b",
            'borderwidth': 2,
            'bordercolor': "gray",
            'steps': [
                {'range': [0, fix_good_threshold], 'color': "salmon"}, # Red for Fix 0 (range is [0, 1))
                {'range': [fix_good_threshold, fix_max], 'color': "lightgreen"} # Green for Fix >= 1 (range is [1, 5])
            ],
             'threshold': { # Add line at 1 (the fix threshold)
                 'line': {'color': "red", 'width': 4},
                 'thickness': 0.75,
                 'value': fix_good_threshold
             }
        }
    ))
    fix_fig.update_layout(template='plotly_dark', height=250, font=dict(color="white"), paper_bgcolor="#112b3c", plot_bgcolor="#112b3c")

    sat_cols[2].markdown(f'<div class="gauge-container">{go.to_html(fix_fig, include_plotlyjs="cdn", full_html=False)}</div>', unsafe_allow_html=True)
    # Optional: Add text below the gauge if value was N/A
    # if latest_fix is None: sat_cols[2].write("N/A")


    # === DOP Consistency Check ===
    st.subheader("🔍 DOP Consistency Check")
    if not gngsa_df.empty:
        # Only perform check if all three DOPs are present in a row
        gngsa_check_df = gngsa_df.dropna(subset=['PDOP', 'HDOP', 'VDOP']).copy()

        if not gngsa_check_df.empty:
            gngsa_check_df['PDOP_calc'] = np.sqrt(gngsa_check_df['HDOP']**2 + gngsa_check_df['VDOP']**2)
            gngsa_check_df['PDOP_diff'] = np.abs(gngsa_check_df['PDOP'] - gngsa_check_df['PDOP_calc'])
            # Define a threshold for inconsistency
            consistency_threshold = 0.3 # Increased threshold slightly for floating point tolerance and real-world data

            incoherent_df = gngsa_check_df[gngsa_check_df['PDOP_diff'] > consistency_threshold]
            num_incoherent = len(incoherent_df)

            if num_incoherent > 0:
                st.warning(f"Incoherent PDOP values detected: {num_incoherent} data points where |PDOP - sqrt(HDOP^2 + VDOP^2)| > {consistency_threshold:.2f}")
                # Display only relevant columns
                st.dataframe(incoherent_df[['timestamp', 'PDOP', 'HDOP', 'VDOP', 'PDOP_calc', 'PDOP_diff']])
            else:
                st.success("All recorded PDOP values are consistent with HDOP and VDOP (within tolerance).")
        else:
             st.info("Not enough complete GNGSA data points (with all PDOP, HDOP, VDOP) to perform consistency check.")
    else:
        st.info("No GNGSA data available to perform DOP consistency check.")


    # === DOP Chart ===
    st.subheader("📊 DOP Values Over Time")
    if not gngsa_df.empty:
        dop_fig = go.Figure()
        # Add traces only if the columns exist and have data
        if 'PDOP' in gngsa_df.columns and not gngsa_df['PDOP'].dropna().empty:
             dop_fig.add_trace(go.Scatter(x=gngsa_df['timestamp'], y=gngsa_df['PDOP'], mode='lines', name='PDOP'))
        if 'HDOP' in gngsa_df.columns and not gngsa_df['HDOP'].dropna().empty:
             dop_fig.add_trace(go.Scatter(x=gngsa_df['timestamp'], y=gngsa_df['HDOP'], mode='lines', name='HDOP'))
        if 'VDOP' in gngsa_df.columns and not gngsa_df['VDOP'].dropna().empty:
             dop_fig.add_trace(go.Scatter(x=gngsa_df['timestamp'], y=gngsa_df['VDOP'], mode='lines', name='VDOP'))

        if len(dop_fig.data) > 0: # Only show chart if any trace was added
             dop_fig.update_layout(xaxis_title='Time (UTC)', yaxis_title='DOP Value', template='plotly_dark', hovermode='x unified')
             st.plotly_chart(dop_fig, use_container_width=True)
        else:
             st.warning("No valid DOP data points found for charting.")
    else:
        st.info("No GNGSA data available for charting.")

    # === Satellite Chart ===
    st.subheader("📊 Satellites Used Over Time")
    # Check if gngga_df is not empty and has the required column
    if not gngga_df.empty and 'Satellites Used' in gngga_df.columns and not gngga_df['Satellites Used'].dropna().empty:
        sat_chart = px.line(gngga_df, x='timestamp', y='Satellites Used', markers=True, labels={'Satellites Used': 'Satellites'}, template='plotly_dark')
        sat_chart.update_layout(xaxis_title='Time (UTC)', yaxis_title='Satellites Used', hovermode='x unified')
        st.plotly_chart(sat_chart, use_container_width=True)
    else:
        st.info("No valid GNGGA data points (Satellites Used) found for charting.")

    # === Fix Quality Chart ===
    st.subheader("📊 Fix Quality Over Time")
    # Check if gngga_df is not empty and has the required column
    if not gngga_df.empty and 'Fix Quality' in gngga_df.columns and not gngga_df['Fix Quality'].dropna().empty:
        fix_chart = px.line(gngga_df, x='timestamp', y='Fix Quality', markers=True, labels={'Fix Quality': 'Fix Quality'}, template='plotly_dark')
        fix_chart.update_layout(xaxis_title='Time (UTC)', yaxis_title='Fix Quality', hovermode='x unified')
        st.plotly_chart(fix_chart, use_container_width=True)
    else:
        st.info("No valid GNGGA data points (Fix Quality) found for charting.")


    # === SNR Analysis ===
    st.subheader("📶 SNR and Signal Integrity")
    # Note: The current SNR parsing counts valid SNR *fields* per GSV sentence fragment.
    # It does NOT count the total number of satellites with SNR or the average SNR value.
    # Interpreting this as "Number of SNR Values Present" per sentence is the most accurate
    # description of what the current code does.
    if not gngsv_df.empty and 'Valid_SNR_Count_in_Sentence' in gngsv_df.columns and not gngsv_df['Valid_SNR_Count_in_Sentence'].dropna().empty:
        snr_fig = px.line(gngsv_df, x='timestamp', y='Valid_SNR_Count_in_Sentence', markers=True, labels={'Valid_SNR_Count_in_Sentence': 'Valid SNR Fields / GSV Sentence'}, template='plotly_dark')
        snr_fig.update_layout(xaxis_title='Time (UTC)', yaxis_title='Valid SNR Fields per GSV Sentence (Proxy)', hovermode='x unified')
        st.plotly_chart(snr_fig, use_container_width=True)
        st.caption("Note: This chart shows the average count of non-zero SNR values found within each GNGSV sentence over time, serving as a proxy for signal availability.")
    else:
        st.info("No valid GNGSV data points found for charting (missing or malformed SNR fields).")


    # === Map Panel ===
    st.subheader("🗺️ Tactical Map (GPSJam)")
    if latest_gga is not None and pd.notnull(latest_gga['Latitude']) and pd.notnull(latest_gga['Longitude']) and pd.notnull(latest_gga['timestamp']):
        try:
            lat = float(latest_gga['Latitude'])
            lon = float(latest_gga['Longitude'])
            # Format timestamp to 'YYYY-MM-DD'
            date_part = latest_gga['timestamp'].strftime("%Y-%m-%d")

            # Construct the map URL
            map_url = f"https://gpsjam.org/?lat={lat}&lon={lon}&z=10&date={date_part}" # Increased zoom slightly

            # Embed the map in an iframe
            st.markdown(f'<iframe src="{map_url}" height="500" style="width:100%; border:none;"></iframe>', unsafe_allow_html=True)
            # st.components.v1.iframe is sometimes better depending on environment
            # components.iframe(map_url, height=500, scrolling=True) # Use this alternative if markdown iframe has issues

            st.caption(f"Location: {latitude_display}, {longitude_display} on {date_part}")

        except Exception as e:
            st.warning(f"Could not display GPSJam map: {e}")
            st.caption("Map requires valid Latitude, Longitude, and Timestamp from the latest data.")
    else:
        st.info("Latest GPS fix data not available for map display.")


    # === Signal Quality Metrics === (Moved down to consolidate metrics)
    # Removed these metrics as they are now gauges at the top
    # st.subheader("📈 Ocena jakości sygnału GNSS") # GNSS Signal Quality Assessment
    # quality_cols = st.columns(3)
    # quality_cols[0].metric("PDOP", f"{latest_pdop:.2f}" if latest_pdop is not None else "N/A")
    # quality_cols[1].metric("HDOP", f"{latest_hdop:.2f}" if latest_hdop is not None else "N/A")
    # quality_cols[2].metric("VDOP", f"{latest_vdop:.2f}" if latest_vdop is not None else "N/A")


    # === Informational Panel ===
    st.markdown("""
---
### ℹ️ Jak wykrywane są zakłócenia GNSS?

Wskaźniki w aplikacji oparte są na analizie kluczowych danych z odbiornika GNSS:
- **PDOP / HDOP / VDOP** – wysokie wartości (np. PDOP > 5, HDOP > 2) mogą wskazywać na złą geometrię satelitów, co często towarzyszy zakłóceniom. Wskaźniki te na górze strony mają kolor zielony przy wartościach dobrych (HDOP <= 2), żółty przy podwyższonych (HDOP > 2 do 5) i czerwony przy wysokich (HDOP > 5). Podobne skale zastosowano dla Satelitów i Jakości Pozycji.
- **Fix Quality** (Jakość pozycji) – brak ustalenia pozycji (wartość 0 w $GNGGA) jest silnym sygnałem problemu. Wskaźnik jakości na górze jest czerwony przy wartości 0 i zielony przy wartości >= 1.
- **Liczba satelitów** – gwałtowny spadek liczby używanych satelitów (poniżej 4 uniemożliwia ustalenie pozycji 3D). Wskaźnik liczby satelitów na górze jest czerwony gdy poniżej 4, żółty od 4 do 7, i zielony powyżej 7.
- **SNR (Signal-to-Noise Ratio)** – w przypadku $GNGSV, brak danych o SNR lub niski średni poziom SNR (np. poniżej 30-35 dB, choć w tej aplikacji analizowany jest tylko *liczba* satelitów z podanym SNR w danym zdaniu) może świadczyć o zagłuszaniu. Niski średni poziom liczby *valid* SNR w zdaniu GSV (<3) również może być sygnałem problemu.

Jeśli kilka z tych wskaźników jednocześnie sygnalizuje problem, aplikacja wyświetla ostrzeżenie o możliwym **zakłóceniu sygnału GNSS**.

*Pamiętaj, że jest to uproszczona analiza. Rzeczywista diagnoza zakłóceń wymaga bardziej zaawansowanych technik.*
""")

else:
    # This block runs if the CSV wasn't loaded or was empty
    st.warning("No data loaded for analysis. Please ensure 'gps-nmea.csv' exists and contains valid data.")
    st.info("Run the NMEA logger or check the file path and content.")

# === Rerun logger button ===
st.subheader("⚙️ NMEA Logger Control")
# WARNING: This blocks the Streamlit UI for the duration of the script (10 mins).
# For production, consider running the logger as a separate background process or service.
if st.button("▶️ Start NMEA Logger (10 min)"):
    with st.spinner("Running NMEA logger script..."):
        try:
            # Assuming nmea_logger.py is in the same directory
            # Capture output/errors for debugging if needed
            process = subprocess.run(["python", "nmea_logger.py"], capture_output=True, text=True, check=True)
            st.success("NMEA logging completed.")
            if process.stdout:
                st.code(process.stdout) # Show script output
            if process.stderr:
                 st.error("Logger Script Errors:\n" + process.stderr)
        except FileNotFoundError:
            st.error("Error: nmea_logger.py not found. Make sure it's in the correct directory.")
        except subprocess.CalledProcessError as e:
             st.error(f"Error running logger script: {e}\nStdout:\n{e.stdout}\nStderr:\n{e.stderr}")
        except Exception as e:
            st.error(f"An unexpected error occurred while running the logger: {e}")
    st.info("Reloading page to view updated data...")
    st.rerun() # Force a reload to pick up the new CSV data
```

**Summary of Changes:**

1.  **`create_gauge` function:** Added a function `create_gauge` that takes the value, title, color thresholds (`good_threshold`, `caution_threshold`), max value for the gauge, and custom colors. It returns a Plotly `go.Figure` object configured as a gauge. It handles `None` values by setting the indicator's `value` to `None` so no number appears.
2.  **Replaced Metrics:** Found the `st.subheader("📡 Satellite & Fix Status")` section and the `sat_cols = st.columns(3)` line.
3.  **Generated Gauges:**
    *   For HDOP, called `create_gauge` with thresholds `good=2.0`, `caution=5.0`, `max=15.0`.
    *   For Satellites Used, modified the gauge steps logic directly within the main code block (instead of using the generic function) to reverse the color logic (low sats are bad) and set thresholds at 4 (critical minimum for 3D) and 8 (more comfortable number). Max set to 20.
    *   For Fix Quality, modified the gauge steps logic directly to show Red only for Fix 0 and Green for Fix >= 1. Max set to 5 to show potential range.
4.  **Displayed Gauges:** Used `sat_cols[i].markdown(f'<div class="gauge-container">{go.to_html(fig, include_plotlyjs="cdn", full_html=False)}</div>', unsafe_allow_html=True)` to embed the Plotly figure HTML directly within a styled container (`<div class="gauge-container">`). This provides better control over padding and background compared to just `st.plotly_chart` within a column. `go.to_html` is used to get the HTML representation of the figure. `include_plotlyjs="cdn", full_html=False` ensures it loads Plotly JS from a CDN and doesn't include a full HTML document wrapper.
5.  **CSS Styling:** Added a `.gauge-container` CSS class to the `<style>` block to give the gauge area a similar look and feel to the original `st.metric` boxes (background, border, padding).
6.  **Info Text Update:** Modified the informational text at the bottom to describe how the colors on the *gauges* reflect the thresholds.
7.  **Removed Redundant Metrics:** The `st.subheader("📈 Ocena jakości sygnału GNSS")` section with metrics for PDOP, HDOP, VDOP was removed because HDOP is now a gauge at the top, and PDOP/VDOP can be seen on the chart.

Now, when you run the script, you should see three gauges at the top (HDOP, Satellites Used, Fix Quality) instead of the simple text metrics, with colors indicating their status relative to potential jamming indicators.