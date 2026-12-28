"""Local Splash transport. The supervisor supplies a per-run key."""
import json
from urllib.request import Request, urlopen

URL = "http://127.0.0.1:18080/"
K = None

def req(path, data=None, timeout=10):
    headers = {"Authorization": "Bearer " + K, "Content-Type": "application/json"}
    body = None if data is None else json.dumps(data).encode()
    return urlopen(Request(URL+path, data=body, headers=headers), timeout=timeout)

def get(path):
    with req(path) as response:
        return json.load(response)

def save(path, data):
    path.write_text(json.dumps(data))
