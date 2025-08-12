import os
import io
import time
import numpy as np
import pandas as pd
import folium
from folium.plugins import HeatMap
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from PIL import Image
import requests
from typing import List, Dict, Tuple, Optional
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# === CONFIGURATION ===
class Config:
    # Project directory path
    PROJECT_DIR: str = os.path.dirname(os.path.abspath(__file__))
    
    # Coordinates and settings
    LAT: float = 54.5168
    LON: float = 18.5419
    DIST_KM: int = 100     # Increased search radius for aircraft data to match jamming radius
    HEATMAP_RADIUS_KM: float = 50.0  # 50km radius for jamming area
    MAX_RADIUS_KM: float = 370.4    # Maximum allowed radius
    
    # File paths with absolute paths
    MAP_HTML: str = os.path.join(PROJECT_DIR, "jammer_map.html")
    MAP_PNG: str = os.path.join(PROJECT_DIR, "jammer_map.png")
    WORLD_FILE: str = os.path.join(PROJECT_DIR, "jammer_map.wld")
    
    # Map settings
    ZOOM_START: int = 7
    
    # Image dimensions for imgkap compatibility
    IMGKAP_WIDTH: int = 1120   # Required width for imgkap
    IMGKAP_HEIGHT: int = 965   # Required height for imgkap
    
    # Browser window dimensions - slightly larger to ensure proper rendering
    WIDTH_PX: int = IMGKAP_WIDTH + 16    # Add padding for scrollbars/borders
    HEIGHT_PX: int = IMGKAP_HEIGHT + 14  # Add padding for header/borders

    # Data source URLs
    ADSB_FI_URL: str = f"https://opendata.adsb.fi/api/v2/lat/54.5168/lon/18.5419/dist/30"
    LOCAL_ADSB_URL: str = "http://192.168.76.179:8080/data/aircraft.json"

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the great circle distance between two points on the earth."""
    R = 6371.0  # Earth's radius in kilometers
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlambda = np.radians(lon2 - lon1)
    a = np.sin(dphi/2.0)**2 + np.cos(phi1)*np.cos(phi2)*np.sin(dlambda/2.0)**2
    return 2 * R * np.arcsin(np.sqrt(a))

def fetch_from_source(url: str) -> List[Dict]:
    """Fetch aircraft data from a single source."""
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if "aircraft" not in data or not data["aircraft"]:
            logging.info(f"No aircraft found from {url}")
            return []
            
        return data["aircraft"]
        
    except Exception as e:
        logging.warning(f"Error fetching data from {url}: {str(e)}")
        return []

def fetch_aircraft_data() -> Tuple[List[Dict], List[Dict], List[Dict]]:
    """Fetch and process aircraft data from all sources."""
    try:
        # Fetch from both sources
        aircraft_adsb_fi = fetch_from_source(Config.ADSB_FI_URL)
        aircraft_local = fetch_from_source(Config.LOCAL_ADSB_URL)
        
        # Combine and deduplicate based on hex (ICAO) identifier
        seen_hex = set()
        combined_aircraft = []
        
        for aircraft in aircraft_adsb_fi + aircraft_local:
            if "hex" in aircraft and aircraft["hex"] not in seen_hex:
                seen_hex.add(aircraft["hex"])
                combined_aircraft.append(aircraft)
        
        logging.info(f"Found {len(aircraft_adsb_fi)} aircraft from ADSB.fi")
        logging.info(f"Found {len(aircraft_local)} aircraft from local source")
        logging.info(f"Combined unique aircraft: {len(combined_aircraft)}")
        
        if not combined_aircraft:
            logging.info("No aircraft found from any source.")
            return [], [], []

        df = pd.DataFrame(combined_aircraft)
        required = ["hex", "flight", "lat", "lon", "nic", "nac_p"]
        df = df[[f for f in required if f in df.columns]].dropna(subset=["lat", "lon", "nic", "nac_p"])

        # Initialize categories for different types of anomalies
        jamming_evidence = []  # Strong evidence of GPS jamming
        spoofing_evidence = []  # Evidence of GPS spoofing
        signal_degradation = []  # Possible signal interference
        
        for _, row in df.iterrows():
            # Calculate signal quality score (0-100)
            nic_score = (row["nic"] / 11) * 50  # NIC ranges 0-11
            nac_score = (row["nac_p"] / 11) * 50  # NAC ranges 0-11
            signal_quality = nic_score + nac_score
            
            # Extract additional fields if available
            altitude = row.get("alt_baro", 0)  # Barometric altitude
            ground_speed = row.get("gs", 0)    # Ground speed
            vertical_rate = row.get("baro_rate", 0)  # Vertical rate
            position_lat = row.get("lat", 0)   # Latitude
            position_lon = row.get("lon", 0)   # Longitude
            
            # Define anomaly patterns
            is_stationary = ground_speed is not None and ground_speed < 50  # Under 50 knots
            has_valid_alt = altitude is not None and 0 <= altitude <= 60000  # Normal altitude range
            has_valid_speed = ground_speed is not None and 0 <= ground_speed <= 600  # Normal speed range
            has_valid_vertical = vertical_rate is not None and abs(vertical_rate) <= 5000  # Normal vertical rate
            
            # 1. Strong Jamming Evidence:
            if (row["nic"] == 0 and row["nac_p"] == 0) or signal_quality < 20:
                if not all([has_valid_alt, has_valid_speed, has_valid_vertical]):
                    # Classic jamming pattern: zero integrity + invalid flight parameters
                    row['anomaly_type'] = 'jamming'
                    row['confidence'] = 0.9 if signal_quality < 10 else 0.7
                    jamming_evidence.append(row)
                    continue
            
            # 2. Spoofing Evidence:
            elif row["nic"] >= 8 and row["nac_p"] >= 8:
                if not all([has_valid_alt, has_valid_speed, has_valid_vertical]):
                    # High integrity but invalid parameters suggests spoofing
                    row['anomaly_type'] = 'spoofing'
                    row['confidence'] = 0.8
                    spoofing_evidence.append(row)
                    continue
                elif is_stationary and signal_quality > 90:
                    # Unusually high signal quality for stationary target
                    row['anomaly_type'] = 'spoofing'
                    row['confidence'] = 0.6
                    spoofing_evidence.append(row)
                    continue
            
            # 3. Signal Degradation:
            elif (row["nic"] < 5 or row["nac_p"] < 5) and signal_quality < 50:
                # Poor signal quality but not complete loss
                row['anomaly_type'] = 'degradation'
                row['confidence'] = 0.5
                signal_degradation.append(row)
        
        return jamming_evidence, spoofing_evidence, signal_degradation
                
        return confirmed_jamming, anomalies, suspect_nac
        
    except Exception as e:
        logging.error(f"Error fetching aircraft data: {str(e)}")
        raise

def create_heatmap(jamming_evidence: List[Dict], spoofing_evidence: List[Dict], signal_degradation: List[Dict]) -> folium.Map:
    """Create a heatmap showing different types of GPS anomalies with confidence levels."""
    # Create a map with OpenStreetMap tiles
    m = folium.Map(
        location=[Config.LAT, Config.LON],
        zoom_start=Config.ZOOM_START,
        tiles='OpenStreetMap',
        control_scale=True,
        attr='© OpenStreetMap contributors'
    )

    # Add markers for jamming evidence
    for row in jamming_evidence:
        marker_size = 4 + (row['confidence'] * 4)  # Size varies with confidence
        folium.CircleMarker(
            location=[row["lat"], row["lon"]],
            radius=marker_size,
            color="red",
            weight=2,
            fill=True,
            fill_color="red",
            fill_opacity=0.3,
            popup=f"""
            <b>GPS Jamming Detected</b><br>
            Flight: {row.get('flight', 'Unknown')}<br>
            Confidence: {row['confidence']*100:.0f}%<br>
            NIC: {row['nic']}<br>
            NAC: {row['nac_p']}<br>
            Altitude: {row.get('alt_baro', 'N/A')}<br>
            Ground Speed: {row.get('gs', 'N/A')}
            """
        ).add_to(m)

    # Add markers for spoofing evidence
    for row in spoofing_evidence:
        marker_size = 4 + (row['confidence'] * 4)
        folium.CircleMarker(
            location=[row["lat"], row["lon"]],
            radius=marker_size,
            color="purple",  # Purple for spoofing
            weight=2,
            fill=True,
            fill_color="purple",
            fill_opacity=0.3,
            popup=f"""
            <b>GPS Spoofing Suspected</b><br>
            Flight: {row.get('flight', 'Unknown')}<br>
            Confidence: {row['confidence']*100:.0f}%<br>
            NIC: {row['nic']}<br>
            NAC: {row['nac_p']}<br>
            Altitude: {row.get('alt_baro', 'N/A')}<br>
            Ground Speed: {row.get('gs', 'N/A')}
            """
        ).add_to(m)

    # Add markers for signal degradation
    for row in signal_degradation:
        marker_size = 4 + (row['confidence'] * 4)
        folium.CircleMarker(
            location=[row["lat"], row["lon"]],
            radius=marker_size,
            color="orange",  # Orange for degradation
            weight=2,
            fill=True,
            fill_color="orange",
            fill_opacity=0.3,
            popup=f"""
            <b>Signal Degradation</b><br>
            Flight: {row.get('flight', 'Unknown')}<br>
            Confidence: {row['confidence']*100:.0f}%<br>
            NIC: {row['nic']}<br>
            NAC: {row['nac_p']}<br>
            Altitude: {row.get('alt_baro', 'N/A')}<br>
            Ground Speed: {row.get('gs', 'N/A')}
            """
        ).add_to(m)

    # Create separate heatmaps for different types of aircraft
    def create_grid_for_coords(coords):
        if not coords:
            return []
            
        coords_array = np.array(coords)
        # Convert km to degrees (approximately)
        deg_per_km = 1/111  # 1 degree ≈ 111 km
        
        # Create lower-resolution grid
        grid_points = 50  # Reduced resolution
        
        # Calculate grid extent
        lat_min, lat_max = coords_array[:, 0].min(), coords_array[:, 0].max()
        lon_min, lon_max = coords_array[:, 1].min(), coords_array[:, 1].max()
        
        # Add buffer
        buffer_deg = Config.HEATMAP_RADIUS_KM * deg_per_km
        lat_vals = np.linspace(lat_min - buffer_deg, lat_max + buffer_deg, grid_points)
        lon_vals = np.linspace(lon_min - buffer_deg, lon_max + buffer_deg, grid_points)
        grid_lat, grid_lon = np.meshgrid(lat_vals, lon_vals)
        grid_coords = np.vstack([grid_lat.ravel(), grid_lon.ravel()])

        # Calculate jamming areas
        kde_vals = np.zeros(grid_coords.shape[1])
        for coord in coords_array:
            dists = haversine(coord[0], coord[1], grid_coords[0], grid_coords[1])
            mask = dists <= Config.HEATMAP_RADIUS_KM
            kde_vals[mask] += 1.0
            
        # Create point data for heatmap
        heat_data = []
        for i in range(len(grid_coords[0])):
            if kde_vals[i] > 0:
                heat_data.append([
                    float(grid_coords[0][i]),
                    float(grid_coords[1][i]),
                    1.0
                ])
        return heat_data

    # Get coordinates for each type
    jamming_coords = [[row["lat"], row["lon"]] for row in jamming_evidence]
    spoofing_coords = [[row["lat"], row["lon"]] for row in spoofing_evidence]
    degradation_coords = [[row["lat"], row["lon"]] for row in signal_degradation]

    # Create heatmap for confirmed jamming
    if jamming_coords:
        heat_data = create_grid_for_coords(jamming_coords)
        if heat_data:
            HeatMap(
                heat_data,
                min_opacity=0.08,
                max_opacity=0.12,  # Higher max opacity for confirmed jamming
                radius=50,
                blur=20,
                gradient={
                    0.0: 'rgba(0,0,0,0)',
                    0.2: 'rgba(255,0,0,0.03)',
                    0.4: 'rgba(255,0,0,0.06)',
                    0.6: 'rgba(255,0,0,0.09)',
                    0.8: 'rgba(255,0,0,0.11)',
                    1.0: 'rgba(255,0,0,0.12)'
                }
            ).add_to(m)

    # Create heatmap for spoofing
    if spoofing_coords:
        heat_data = create_grid_for_coords(spoofing_coords)
        if heat_data:
            HeatMap(
                heat_data,
                min_opacity=0.06,
                max_opacity=0.10,
                radius=45,
                blur=15,
                gradient={
                    0.0: 'rgba(0,0,0,0)',
                    0.2: 'rgba(128,0,128,0.02)',  # Purple for spoofing
                    0.4: 'rgba(128,0,128,0.04)',
                    0.6: 'rgba(128,0,128,0.06)',
                    0.8: 'rgba(128,0,128,0.08)',
                    1.0: 'rgba(128,0,128,0.10)'
                }
            ).add_to(m)

    # Create heatmap for signal degradation
    if degradation_coords:
        heat_data = create_grid_for_coords(degradation_coords)
        if heat_data:
            HeatMap(
                heat_data,
                min_opacity=0.04,
                max_opacity=0.08,  # Lower opacity for degradation
                radius=40,
                blur=15,
                gradient={
                    0.0: 'rgba(0,0,0,0)',
                    0.2: 'rgba(255,165,0,0.02)',
                    0.4: 'rgba(255,165,0,0.04)',
                    0.6: 'rgba(255,165,0,0.06)',
                    0.8: 'rgba(255,165,0,0.07)',
                    1.0: 'rgba(255,165,0,0.08)'
                }
            ).add_to(m)

        HeatMap(
            heat_data,
            min_opacity=0.08,    # Very low opacity for better map visibility
            max_opacity=0.08,    # Same as min for uniform appearance
            radius=45,          # Keep radius for uniform coverage
            blur=15,           # Keep blur for smooth appearance
            gradient={
                0.0: 'rgba(0,0,0,0)',               # Transparent for no activity
                0.3: 'rgba(255,165,0,0.08)',        # Light orange for potential jamming
                0.5: 'rgba(255,165,0,0.08)',        # Light orange
                0.7: 'rgba(255,0,0,0.12)',          # Light red for confirmed jamming
                0.8: 'rgba(255,0,0,0.15)',          # Stronger red
                1.0: 'rgba(255,0,0,0.2)'            # Maximum intensity red
            }
        ).add_to(m)

    return m

def save_map_as_png(m: folium.Map) -> None:
    """Save the map as PNG using Selenium with exact dimensions required by imgkap."""
    try:
        # Inject custom CSS to ensure map fills the viewport exactly
        custom_css = """
        <style>
        body { margin: 0; padding: 0; }
        #map { width: 100% !important; height: 100% !important; }
        .leaflet-control-attribution { display: none; }
        </style>
        """
        
        # Save map to HTML with custom CSS
        m.get_root().header.add_child(folium.Element(custom_css))
        m.save(Config.MAP_HTML)
        logging.info(f"Map saved: {Config.MAP_HTML}")
        
        # Set up Chrome options for headless rendering
        chrome_options = Options()
        chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument(f'--window-size={Config.WIDTH_PX},{Config.HEIGHT_PX}')
        
        # Create and configure the browser
        browser = webdriver.Chrome(options=chrome_options)
        
        try:
            # Load the map
            map_url = 'file:///' + os.path.abspath(Config.MAP_HTML)
            browser.get(map_url)
            time.sleep(5)  # Wait for map to fully load
            
            # Take the screenshot
            png_data = browser.get_screenshot_as_png()
            
            # Process the image
            with Image.open(io.BytesIO(png_data)) as img:
                # Crop to exact dimensions needed by imgkap
                img = img.crop((0, 0, Config.IMGKAP_WIDTH, Config.IMGKAP_HEIGHT))
                img.save(Config.MAP_PNG)
                
            logging.info(f"Screenshot saved: {Config.MAP_PNG} with dimensions {Config.IMGKAP_WIDTH}x{Config.IMGKAP_HEIGHT}")
            
        finally:
            browser.quit()
            
    except Exception as e:
        logging.error(f"Error saving map as PNG: {str(e)}")
        raise

def create_world_file() -> None:
    """Create a world file (.wld) for the PNG image."""
    try:
        # Calculate parameters for world file
        lat_diff = 6  # Total latitude span (±3 degrees from center)
        lon_diff = 12  # Total longitude span (±6 degrees from center)
        
        # Calculate pixel sizes
        pixel_height = -lat_diff / Config.IMGKAP_HEIGHT  # Negative because origin is top-left
        pixel_width = lon_diff / Config.IMGKAP_WIDTH
        
        # Calculate image corners (origin is top-left)
        top_lat = Config.LAT + 3
        left_lon = Config.LON - 6
        
        # World file format (6 lines):
        # 1. pixel size in x direction (longitude)
        # 2. rotation about y axis (usually 0)
        # 3. rotation about x axis (usually 0)
        # 4. pixel size in y direction (latitude), negative
        # 5. x-coordinate of center of upper left pixel (longitude)
        # 6. y-coordinate of center of upper left pixel (latitude)
        world_file_content = f"{pixel_width}\n0\n0\n{pixel_height}\n{left_lon}\n{top_lat}"
        
        with open(Config.WORLD_FILE, 'w') as f:
            f.write(world_file_content)
            
        logging.info(f"World file written: {Config.WORLD_FILE}")
        
    except Exception as e:
        logging.error(f"Error creating world file: {str(e)}")
        raise

def create_kap_file() -> None:
    """Create a KAP file from the PNG using imgkap."""
    try:
        # Remember current directory
        original_dir = os.getcwd()
        
        # Change to the directory containing the PNG file
        os.chdir(os.path.dirname(Config.MAP_PNG))
        
        # Define the coordinates for the map corners
        top_lat = Config.LAT + 3      # 57.5168
        bottom_lat = Config.LAT - 3    # 51.5168
        left_lon = Config.LON - 6      # 12.5419
        right_lon = Config.LON + 6     # 24.5419

        # Construct the imgkap command
        cmd = (f'.\\imgkap.exe "{os.path.basename(Config.MAP_PNG)}" '
               f'{top_lat} {left_lon} {bottom_lat} {right_lon} '
               f'-f -t "GPS Jamming Heatmap" "{os.path.basename(Config.MAP_PNG).replace(".png", ".kap")}"')
        
        logging.info(f"Running command: {cmd}")
        
        # Execute imgkap command
        process = os.system(cmd)
        
        if process == 0:
            logging.info("KAP file created successfully")
        else:
            logging.error(f"Error creating KAP file, imgkap returned: {process}")
            
        # Change back to original directory
        os.chdir(original_dir)
            
    except Exception as e:
        logging.error(f"Error creating KAP file: {str(e)}")
        # Make sure we change back to original directory even if there's an error
        if 'original_dir' in locals():
            os.chdir(original_dir)
        raise

def main():
    """Main execution function."""
    try:
        # Fetch and process data
        jamming_evidence, spoofing_evidence, signal_degradation = fetch_aircraft_data()
        total_aircraft = len(jamming_evidence) + len(spoofing_evidence) + len(signal_degradation)
        
        if total_aircraft == 0:
            logging.info("No anomalies detected.")
            return

        # Create and save map
        m = create_heatmap(jamming_evidence, spoofing_evidence, signal_degradation)
        save_map_as_png(m)
        
        # Create world file
        create_world_file()
        
        # Create KAP file
        create_kap_file()

        # Calculate average confidence for each category
        def avg_confidence(aircraft_list):
            if not aircraft_list:
                return 0
            return sum(a['confidence'] for a in aircraft_list) / len(aircraft_list) * 100

        # Print detailed summary
        logging.info("\n=== GPS Anomaly Analysis ===")
        logging.info(f"GPS Jamming Detected: {len(jamming_evidence)} aircraft")
        if jamming_evidence:
            logging.info(f"- Average confidence: {avg_confidence(jamming_evidence):.1f}%")
        
        logging.info(f"GPS Spoofing Suspected: {len(spoofing_evidence)} aircraft")
        if spoofing_evidence:
            logging.info(f"- Average confidence: {avg_confidence(spoofing_evidence):.1f}%")
        
        logging.info(f"Signal Degradation: {len(signal_degradation)} aircraft")
        if signal_degradation:
            logging.info(f"- Average confidence: {avg_confidence(signal_degradation):.1f}%")
        
        logging.info(f"Total aircraft with anomalies: {total_aircraft}")
        logging.info("=====================\n")

    except Exception as e:
        logging.error(f"Error in main execution: {str(e)}")
        raise

if __name__ == "__main__":
    main()
