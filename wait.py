import socket
import time

for _ in range(30):
    try:
        with socket.create_connection(('127.0.0.1',3001),timeout=1):
            break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit('MCP listener unavailable')
