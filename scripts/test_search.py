import urllib.request, json
url = "http://localhost:8000/api/search/activity?q=person+sitting+in+seating+area&limit=5"
try:
    r = urllib.request.urlopen(url, timeout=30)
    data = json.loads(r.read())
    print("Status:", r.status)
    print("Query:", data.get("query"))
    print("Count:", data.get("count"))
    for x in data.get("results", []):
        print(f"  -> {x['detected_name']} | {x['activity_label']} | {x['zone_name']} | score={x.get('score', 0):.3f}")
    print("CLIP Search: SUCCESS")
except Exception as e:
    print("ERROR:", e)
