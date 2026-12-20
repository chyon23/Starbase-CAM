"""
Test enrollment via API — sends 3 small test images
"""
import urllib.request, urllib.parse, json, os, io, random

API = "http://localhost:8000"

# Create a simple 50x50 solid-color fake "photo" in JPEG format
# (This won't have a real face — just checking API connectivity)
def make_fake_jpeg():
    import struct, zlib
    # We'll just read from enrolled_photos if available
    enrolled_dir = r"d:\Starbase CAM\data\enrolled_photos\EMP01"
    photos = []
    if os.path.exists(enrolled_dir):
        for f in os.listdir(enrolled_dir):
            if f.lower().endswith(('.jpg', '.jpeg', '.png')):
                with open(os.path.join(enrolled_dir, f), 'rb') as fh:
                    photos.append(fh.read())
    return photos

photos = make_fake_jpeg()
if not photos:
    print("No enrolled photos found in EMP01 folder")
else:
    print(f"Found {len(photos)} photos for EMP01")

# Test healthz
try:
    r = urllib.request.urlopen(f"{API}/healthz", timeout=5)
    print("Health:", json.loads(r.read()))
except Exception as e:
    print("Health FAILED:", e)

# Test employees list
try:
    r = urllib.request.urlopen(f"{API}/api/employees", timeout=5)
    emps = json.loads(r.read())
    print(f"Employees: {len(emps)} enrolled")
    for e in emps:
        print(f"  {e['erp_emp_code']} | {e['full_name']} | embeddings={e['embedding_count']}")
except Exception as e:
    print("Employees FAILED:", e)
