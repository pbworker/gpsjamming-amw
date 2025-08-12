import socket
import time
from datetime import datetime

# Configuration
SERVER_IP = "172.28.249.100"
SERVER_PORT = 8080
OUTPUT_FILE = "gps.csv"
LOG_INTERVAL = 3600  # seconds

def log_nmea_data():
    start_time = time.time()

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            print(f"Connecting to NMEA server at {SERVER_IP}:{SERVER_PORT}...")
            sock.connect((SERVER_IP, SERVER_PORT))
            print("Connected.")

            with open(OUTPUT_FILE, 'a') as file:
                while time.time() - start_time < LOG_INTERVAL:
                    try:
                        data = sock.recv(1024).decode('ascii', errors='ignore')
                        if data:
                            lines = data.strip().split('\n')
                            for line in lines:
                                timestamp = datetime.utcnow().isoformat()
                                file.write(f"{timestamp},{line.strip()}\n")
                                print(f"{timestamp} - {line.strip()}")
                    except socket.timeout:
                        continue
                    except Exception as e:
                        print(f"Error receiving data: {e}")
                        break

    except Exception as e:
        print(f"Could not connect to server: {e}")

if __name__ == "__main__":
    log_nmea_data()