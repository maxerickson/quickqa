import requests

OVERPASS = "https://overpass-api.de/api/interpreter"
HEADERS = {
    "User-Agent": "mi-osm-qa/0.1 (maxerickson@gmail.com)",
    "Accept": "application/json",
}

CHECKS = {
    "unnamed": '["highway"="residential"][!"name"]["noname"!="yes"]',
    "no_surface": '["highway"="residential"][!"surface"]',
}

def query(filters):
    q = f"""
    [out:json][timeout:300];
    area["ISO3166-2"="US-MI"][admin_level=4]->.mi;
    way(area.mi){filters}->.w;
    convert item ::id=id(), length=length();
    out;
    """
    r = requests.post(OVERPASS, data={"data": q}, headers=HEADERS, timeout=330)
    r.raise_for_status()
    return r.json()["elements"]

for name, filters in CHECKS.items():
    ways = query(filters)
    ways.sort(key=lambda e: float(e["tags"]["length"]), reverse=True)
    print(f"\n=== Longest highway=residential: {name} ===")
    for e in ways[:25]:
        wid = e["id"]
        miles = float(e["tags"]["length"]) / 1609.344
        print(f"{miles:6.2f} mi  https://www.openstreetmap.org/way/{wid}"
              f"  (edit: https://www.openstreetmap.org/edit?way={wid})")