import socket
import time
import csv
from datetime import datetime

# === CONFIGURATION ===
SERVER_IP = "172.28.249.100"
SERVER_PORT = 8080
OUTPUT_FILE = "gps.csv"
LOG_INTERVAL = 3600  # seconds

def convert_to_decimal(coord, direction):
    try:
        deg = int(coord[:2]) if direction in ['N', 'S'] else int(coord[:3])
        minutes = float(coord[2:]) if direction in ['N', 'S'] else float(coord[3:])
        decimal = deg + minutes / 60.0
        return -decimal if direction in ['S', 'W'] else decimal
    except Exception as e:
        print(f"[ERROR] Coordinate conversion failed: {e}")
        return None

def parse_gngga(line):
    parts = line.split(',')
    if len(parts) < 15:
        return None
    try:
        utc_time = datetime.utcnow().replace(microsecond=0).isoformat()
        lat = convert_to_decimal(parts[2], parts[3])
        lon = convert_to_decimal(parts[4], parts[5])
        fix_quality = parts[6]
        satellites = int(parts[7])
        hdop = float(parts[8]) if parts[8] else None
        altitude = float(parts[9]) if parts[9] else None

        return {
            "timestamp": utc_time,
            "latitude": lat,
            "longitude": lon,
            "altitude": altitude,
            "hdop": hdop,
            "satellites": satellites,
            "fix_quality": fix_quality
        }
    except Exception as e:
        print(f"[ERROR] Failed to parse GNGGA: {e}")
        return None

def read_nmea_lines():
    try:
        with socket.create_connection((SERVER_IP, SERVER_PORT), timeout=5) as sock:
            data = sock.recv(2048).decode(errors="ignore")
            return data.splitlines()
    except Exception as e:
        print(f"[ERROR] Failed to connect to NMEA server: {e}")
        return []

def main():
    print(" NMEA logger started. Overwriting gps.csv with latest data every 10 seconds.")

    while True:
        lines = read_nmea_lines()
        for line in lines:
            if line.startswith("$GNGGA"):
                print(f"[RAW] {line}")
                data = parse_gngga(line)
                if data:
                    # Jamming classification
                    if data["satellites"] > 12 and data["hdop"] is not None and data["hdop"] < 0.5:
                        jamming = "jamming"
                    elif data["satellites"] > 12 or (data["hdop"] is not None and data["hdop"] < 0.5):
                        jamming = "possible jamming"
                    else:
                        jamming = "no jamming"

                    # Overwrite gps.csv each time
                    with open(OUTPUT_FILE, "w", newline="") as f:
                        writer = csv.writer(f)
                        writer.writerow([
                            "timestamp", "latitude", "longitude", "altitude",
                            "hdop", "satellites", "fix_quality", "jamming_status"
                        ])
                        writer.writerow([
                            data["timestamp"],
                            data["latitude"],
                            data["longitude"],
                            data["altitude"],
                            data["hdop"],
                            data["satellites"],
                            data["fix_quality"],
                            jamming
                        ])

                    print(f"[UPDATED] {data['timestamp']} lat={data['latitude']}, lon={data['longitude']}, sats={data['satellites']}, jamming={jamming}")
                    break  # only one line per interval
        time.sleep(LOG_INTERVAL)

if __name__ == "__main__":
    main()
