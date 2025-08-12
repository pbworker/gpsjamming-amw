import asyncio
import websockets
import json
import ssl

API_KEY = "6d7bcd66ca480b8314a0e87c25b31ecec2e67ec4"  # Replace this
ssl_context = ssl._create_unverified_context()
uri = "wss://stream.aisstream.io/v0/stream"
headers = {"Authorization": API_KEY}

async def test_key():
    try:
        async with websockets.connect(uri, extra_headers=headers, ssl=ssl_context) as ws:
            await ws.send(json.dumps({
                "APIKey": API_KEY,
                "BoundingBoxes": [[[54, 18], [55, 19]]]
            }))
            print("✅ Subscribed. Waiting for data...")
            msg = await asyncio.wait_for(ws.recv(), timeout=5)
            print("✅ Received message:", msg[:300])
    except Exception as e:
        print("❌ Connection or key failed:", e)

asyncio.run(test_key())
