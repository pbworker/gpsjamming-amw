from websocket import create_connection
import json

API_KEY = "7123f59e2c6cfd1ef136e4a5055bf78eb3217f29"
ws_url = "wss://stream.aisstream.io/v0/stream"

try:
    ws = create_connection(ws_url)
    subscription = {
        "APIKey": API_KEY,
        "BoundingBoxes": [[[-90, -180], [90, 180]]]  # array of bounding boxes
    }
    ws.send(json.dumps(subscription))
    print("[INFO] Subscribed successfully. Waiting for AIS data...")

    for _ in range(5):
        msg = ws.recv()
        print("[DATA]", msg[:300], "...\n")

    ws.close()
except Exception as e:
    print("[ERROR]", e)
